"""Readers for the save formats. Everything is read-only: they take bytes and return data."""
import datetime as dt, hashlib, re, struct, unicodedata
from .userfiles import key
E2000 = dt.datetime(2000, 1, 1)
def cstr(b, cod='latin1'): return b.split(b'\0')[0].decode(cod, 'replace')
def sjis(b): return ' '.join(unicodedata.normalize('NFKC', b.split(b'\0')[0].decode('shift_jis', 'replace')).split())
def u16be(b): return b.decode('utf-16-be', 'replace').split('\0')[0]

# --- PS2 -----------------------------------------------------------------------------------------
def ps2_date(x):
    try: return dt.datetime(struct.unpack_from('<H', x, 6)[0], x[5], x[4], x[3], x[2], min(x[1], 59))
    except ValueError: return None

class PS2Card:
    MAGIC = b'Sony PS2 Memory Card Format '
    def __init__(self, d, stride):
        self.d, self.stride = d, stride
        self.plen, self.ppc = struct.unpack_from('<HH', d, 0x28)
        self.alloc, _, self.root = struct.unpack_from('<III', d, 0x34)
        self.cs = self.plen * self.ppc
        if self.cs not in (512, 1024, 2048): raise ValueError('invalid memory card header')
        self.fat = {}
        for i, c in enumerate(struct.unpack_from('<32I', d, 0x50)):
            if c in (0, 0xffffffff): continue
            for j, f in enumerate(self._ints(c)):
                if f in (0, 0xffffffff): continue
                base = (i * (self.cs // 4) + j) * (self.cs // 4)
                for k, v in enumerate(self._ints(f)): self.fat[base + k] = v
    def _cluster(self, n):
        b = b''.join(self.d[(n*self.ppc+i)*self.stride:(n*self.ppc+i)*self.stride+self.plen] for i in range(self.ppc))
        if len(b) != self.cs: raise ValueError(f'cluster {n} outside the dump')
        return b
    def _ints(self, n):
        try: return struct.unpack(f'<{self.cs//4}I', self._cluster(n))
        except ValueError: return ()
    def read(self, c, size):
        out, seen = [], set(); n = 0
        while n < size:
            if c in seen: raise ValueError('circular FAT chain')
            seen.add(c); out.append(self._cluster(c + self.alloc)); n += self.cs
            s = self.fat.get(c)
            if s is None: raise ValueError('incomplete FAT')
            if s == 0xffffffff or not s & 0x80000000: break
            c = s & 0x7fffffff
        return b''.join(out)[:size]
    def _entries(self, c, n):
        b = self.read(c, n * 512)
        for i in range(len(b) // 512):
            e = b[i*512:i*512+512]; mode, _, size = struct.unpack_from('<HHI', e); nm = cstr(e[64:96])
            if mode & 0x8000 and nm not in ('.', '..'): yield mode, size, struct.unpack_from('<I', e, 16)[0], nm, ps2_date(e[24:32])
    def folders(self):
        """(name, date, {file: bytes})"""
        n = struct.unpack_from('<I', self._cluster(self.root + self.alloc), 4)[0]
        for mode, size, c, nm, f in self._entries(self.root, n):
            if not mode & 0x20: continue
            fs = {}
            try:
                for m, t, cc, x, _ in self._entries(c, size):
                    if m & 0x10 and not x.lower().endswith(('.ico', '.icn')):
                        try: fs[x] = self.read(cc, t)
                        except ValueError: pass
            except ValueError: pass
            yield nm.strip(), f, fs

def open_ps2(d):
    err = None
    for stride in (528, 512):
        try:
            r = list(PS2Card(d, stride).folders())
            if r: return r
        except (ValueError, struct.error, IndexError) as e: err = e
    if err: raise ValueError(str(err))
    return []

def ps2_history(b):
    """Records of history / history.old: (id, launches, date)."""
    for o in range(0, len(b) - 21, 22):
        r = b[o:o+22]
        if not re.match(rb'[A-Z]{4}_\d{3}\.\d{2}\0', r): continue
        v, = struct.unpack_from('<H', r, 20)
        try: f = dt.datetime(2000 + (v >> 9), v >> 5 & 15, v & 31)
        except ValueError: f = None
        yield cstr(r[:16]).replace('_', '-').replace('.', ''), r[16], f

def carve_history(d):
    """Damaged card: looks for history pages without going through the file system."""
    for stride in (528, 512):
        v = {}
        for p in range(0, len(d), stride):
            for i, n, f in ps2_history(d[p:p+462]): v[i] = max(v.get(i, (0, None)), (n, f), key=lambda x: (x[0], x[1] or E2000))
        if v: return [(i, *x) for i, x in v.items()]
    return []

def open_psu(d):
    n = struct.unpack_from('<I', d, 4)[0]; nm = cstr(d[64:96]).strip(); f = ps2_date(d[24:32]); o = 512; fs = {}
    for _ in range(n):
        e = d[o:o+512]; o += 512
        if len(e) < 512: break
        m, _, t = struct.unpack_from('<HHI', e)
        if m & 0x10: fs[cstr(e[64:96])] = d[o:o+t]; o += (t + 1023) // 1024 * 1024
    return nm, f, fs

def open_psv(d):
    """('PS1', name, None, block) or ('PS2', name, date, files)"""
    if d[:4] != b'\0VSP': raise ValueError('not a PSV')
    if d[0x3C] == 1: return 'PS1', cstr(d[0x64:0x78]), None, d[0x84:]
    n = struct.unpack_from('<I', d, 0x78)[0] - 2; fs = {}
    for i in range(max(0, min(n, 200))):
        e = d[0xA0+i*60:0xA0+i*60+60]; t, = struct.unpack_from('<I', e, 16); p, = struct.unpack_from('<I', e, 56); fs[cstr(e[24:56]).strip()] = d[p:p+t]
    return 'PS2', cstr(d[0x80:0xA0]).strip(), ps2_date(d[0x70:0x78]), fs

# --- PS1 -----------------------------------------------------------------------------------------
def ps1_card(d):
    """Strips the headers of known containers and returns the 128 KB image, or None."""
    for m, o in ((b'MC', 0), (b'123-456-STD', 3904), (b'\0PMV', 0x80), (b'VgsM', 64)):
        if d[:len(m)] == m and d[o:o+2] == b'MC' and len(d) >= o + 0x20000: return d[o:o+0x20000]
def ps1_saves(img):
    for i in range(1, 16):
        e = img[i*128:i*128+128]
        if e[0] not in (0x51, 0xA1): continue
        b = img[i*8192:]; t = struct.unpack_from('<I', e, 4)[0]
        if b[:2] == b'SC': yield cstr(e[10:30]), sjis(b[4:68]), b[:min(max(t, 8192), 0x1E000)], e[0] == 0xA1

# --- SFO (PS3 and PSP) -----------------------------------------------------------------------------
def read_sfo(d):
    if d[:4] != b'\0PSF': raise ValueError('not a PARAM.SFO')
    k, v, n = struct.unpack_from('<III', d, 8); o = {}
    for i in range(n):
        a, f, l, _, q = struct.unpack_from('<HHIII', d, 20 + 16*i); c = cstr(d[k+a:k+a+64])
        if f in (0x0204, 0x0004): o[c] = d[v+q:v+q+l].split(b'\0')[0].decode('utf8', 'replace')
    return o

# --- Xbox 360 ------------------------------------------------------------------------------------
STFS = (b'CON ', b'LIVE', b'PIRS')
def stfs_header(d):
    var = lambda a: list(dict.fromkeys(cleaned for i in range(18) if (cleaned := u16be(d[a+i*128:a+i*128+128]).strip())))
    return dict(kind=d[0x344:0x348].hex(), id=d[0x360:0x364].hex().upper(), profile=d[0x371:0x379].hex().upper(), names=var(0x411), title=u16be(d[0x1691:0x1711]).strip())
def open_stfs(d):
    hs, = struct.unpack_from('>I', d, 0x340); sh = 0 if ((hs + 0xFFF) & 0xF000) >> 12 == 0xB else 1
    def pos(b):
        a = ((b // 0xAA + 1) << sh if b >= 0xAA else 0) + ((b // 0x70E4 + 1) << sh if b >= 0x70E4 else 0)
        return 0xC000 + (b + a) * 0x1000
    total, = struct.unpack_from('>I', d, 0x395); root = d[0x37B] >> 1 & 1      # active copy of the main table
    def active_copy(b):
        if not sh or total <= 0xAA: return root if sh else 0
        return d[0xC000 + 0xAA*0x1000 + root*0x1000 + b // 0xAA*0x18 + 0x14] >> 6 & 1
    def next_block(b):
        base = pos(b - b % 0xAA) - (0x1000 << sh); h = hashlib.sha1(d[pos(b):pos(b)+0x1000]).digest(); k = active_copy(b)
        es = [d[base+c*0x1000+(b % 0xAA)*0x18:][:0x18] for c in ((k, 1 - k) if sh else (0,))]
        return int.from_bytes(next((e for e in es if e[:20] == h), es[0])[21:24], 'big')
    def read(b, n):
        o = []
        for _ in range(n): o.append(d[pos(b):pos(b)+0x1000]); b = next_block(b)
        return b''.join(o)
    n, = struct.unpack_from('<H', d, 0x37C); t = read(int.from_bytes(d[0x37E:0x381], 'little'), n); fs = {}
    for i in range(0, len(t), 64):
        e = t[i:i+64]; l = e[0x28] & 0x3f if len(e) == 64 else 0
        if l and not e[0x28] & 0x80: fs[e[:l].decode('latin1')] = read(int.from_bytes(e[0x2f:0x32], 'little'), int.from_bytes(e[0x29:0x2c], 'little'))[:struct.unpack_from('>I', e, 0x34)[0]]
    return fs
def filetime(v):
    try: f = dt.datetime(1601, 1, 1) + dt.timedelta(microseconds=v // 10); return f if 2005 <= f.year < 2100 else None
    except OverflowError: return None
def gpd_titles(d):
    """Titles played in FFFE07D1.gpd: (id, name, last played)."""
    if d[:4] != b'XDBF': raise ValueError('not a GPD')
    _, table_, n, lib = struct.unpack_from('>4I', d, 4); base = 0x18 + table_*18 + lib*8
    for i in range(n):
        ns, _, o, t = struct.unpack_from('>HQII', d, 0x18 + i*18); e = d[base+o:base+o+t]
        if ns == 4 and t >= 0x2a: yield e[:4].hex().upper(), u16be(e[0x28:]), filetime(struct.unpack_from('>Q', e, 0x20)[0])

# --- GameCube ------------------------------------------------------------------------------------
def read_gci(d):
    """(id6, name, date, title, comment)"""
    o = struct.unpack_from('>I', d, 0x3C)[0]; c = d[0x40+o:0x40+o+64] if o != 0xffffffff else b''; cod = 'shift_jis' if d[3:4] == b'J' else 'cp1252'
    s = struct.unpack_from('>I', d, 0x28)[0]
    return cstr(d[:6]), cstr(d[8:40]), E2000 + dt.timedelta(seconds=s) if s else None, cstr(c[:32], cod).strip(), cstr(c[32:], cod).strip()
def open_gc_raw(d):
    """Full GameCube memory card → list of .gci"""
    best = max((d[b:b+0x2000] for b in (0x2000, 0x4000)), key=lambda x: struct.unpack_from('>H', x, 0x1FFA)[0]); bat = max((d[b:b+0x2000] for b in (0x6000, 0x8000)), key=lambda x: struct.unpack_from('>H', x, 4)[0])
    for i in range(127):
        e = best[i*64:i*64+64]
        if e[:4] in (b'\xff'*4, b'\0'*4) or not e[:4].isalnum(): continue
        b, n = struct.unpack_from('>HH', e, 0x36); o = [e]
        for _ in range(n):
            if not 5 <= b < len(d) // 0x2000: break
            o.append(d[b*0x2000:b*0x2000+0x2000]); b, = struct.unpack_from('>H', bat, 0xA + (b - 5) * 2)
        yield b''.join(o)
def melee_block(d, b=0x2040):
    """Decodes an 8 KB block of a Melee save (position inside the .gci) with the tables in keys\\melee.json."""
    m = key('melee'); _K = m['xor']; _TABLES = [bytes(sum((x >> s & 1) << b for b, s in enumerate(p)) for x in range(256)) for p in m['permutations']]
    o = bytearray(d[b:b+0x2000]); p = o[15]
    for i in range(16, len(o)): c = o[i]; o[i] = _TABLES[p % len(_TABLES)][c] ^ _K[p % len(_K)] ^ p; p = c
    return bytes(o)

# --- Wii U, 3DS, Dreamcast -----------------------------------------------------------------------
def playstats(d):
    """PlayStats.dat from Wii U or Cemu: (title, minutes, launches, last date)."""
    n, = struct.unpack_from('>I', d)
    for i in range(min(n, 256)):
        t, m, a, _, u = struct.unpack_from('>QIHHH', d, 4 + i*20)
        if t: yield f'{t:016X}', m, a, E2000 + dt.timedelta(days=u) if u else None
def pld(d):
    """pld.dat (3DS Activity Log): (title, seconds, launches, last date, None or the date it was really played after).
    Sessions are stored in the order they happened: if one is dated before an earlier one, the clock had been set back."""
    if len(d) < 0xC3510 + 24*256: raise ValueError('incomplete pld.dat')
    log = [x for x in struct.iter_unpack('<QII', d[16:0xC3510]) if x[0] not in (0, 2**64-1)]; now = (dt.datetime.now() - E2000).total_seconds() + 86400
    latest, after = 0, {}
    if len(log) < 50000:                                               # once full it starts over, and the order is no longer known
        for t, x, _ in log:
            after[t] = latest if x < latest - 86400 or x > now else None
            if x <= now: latest = max(latest, x)
    for i in range(256):
        t, s, a, _, f, u, _ = struct.unpack_from('<QIHHHHI', d, 0xC3510 + i*24)
        if t in (0, 2**64-1): continue
        x = after.get(t)
        if x is None and u and u < f: x = f*86400                      # last played before it was first played
        yield f'{t:016X}', s, a, E2000 + dt.timedelta(days=u) if u else None, None if x is None else E2000 + dt.timedelta(seconds=x)
def jksm_titles(d):
    """JKSM's list of installed titles (JKSV\\titles and JKSV\\nand): {title: name}. Empty if the format is another one."""
    n = struct.unpack_from('<H', d)[0] if len(d) > 3 else 0
    if not n or len(d) != 3 + n*155: return {}
    r = {}
    for i in range(3, len(d), 155):
        nm = d[i:i+128].decode('utf-16-le', 'replace').split('\0')[0].strip()
        if nm.strip('?. '): r[f"{struct.unpack_from('<Q', d, i + 146)[0]:016X}"] = nm
    return r
def vmu(d):
    """Dreamcast memory unit: (name, date, description)."""
    r = d[255*512:]
    if r[:16] != b'\x55'*16: raise ValueError('not a VMU')
    bl, n = struct.unpack_from('<HH', r, 0x4A); bcd = lambda x: (x >> 4)*10 + (x & 15)
    for k in range(min(n, 13)):
        s = d[(bl-k)*512:(bl-k)*512+512]
        for i in range(0, 512, 32):
            e = s[i:i+32]
            if e[:1] not in (b'\x33', b'\xcc'): continue
            t = [bcd(x) for x in e[16:23]]; read_ini, = struct.unpack_from('<H', e, 2); h, = struct.unpack_from('<H', e, 0x1A)
            try: f = dt.datetime(t[0]*100+t[1], *t[2:7])
            except ValueError: f = None
            yield cstr(e[4:16]).strip(), f, sjis(d[(read_ini*512+h*512 if e[0] == 0xcc else read_ini*512)+16:][:32])
