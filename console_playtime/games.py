"""Where each game keeps its time.

To add one: a function (data → (seconds, reliability, method)) and its line in the console's table.
"""
import os, re, struct, zlib
from .userfiles import KEYS, MissingKey, key
from .formats import melee_block
from .ps3 import SaveFile, pfd_keys
C, M, P, D = 'Confirmed', 'Very likely', 'Likely', 'Doubtful'
u32 = lambda d, o: struct.unpack_from('<I', d, o)[0]
b32 = lambda d, o: struct.unpack_from('>I', d, o)[0]

# --- free text (PS3, PSP, Xbox 360 titles), in the languages games write it -------------------------------------------------
_DATE = r'\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}'
_CLOCK = r'\d{1,2}:\d{2}(?::\d{2})?(?:\s*[ap]\.?m\.?)?'
_LABEL = r'(?:tiempo|jugado|time|played|temps|jou[ée]|zeit|tempo|giocato|jogado|horas?|プレイ)'
_LAP = re.compile(r'fantasma|ghost|vuelta|\blap\b|contrarreloj|time ?trial|r[ée]cord|best time|mejor tiempo', re.I)
# games whose text has been checked to be hours:minutes
_HM = {'BLES00373', 'BLES01889', 'BLES01555', 'ULES01441', 'UCES01225', 'BCES00065', 'BCES00757', 'BCES01175', '565507FA'}

def text_time(t, gid=''):
    """(seconds, reliability) of the time written in a text, or None. Leaves out dates, clocks and lap times."""
    if not t or _LAP.search(t): return None
    gid = gid[:9]; t = t.replace('：', ':')
    t = re.sub(rf'{_DATE}[\s,;-]*{_CLOCK}|{_CLOCK}[\s,;-]+{_DATE}(?!\d)(?<!\d\d:\d\d:\d\d)' if not re.search(r'\d:\d\d:\d\d\s', t) else rf'{_DATE}[\s,;-]+{_CLOCK}', ' ', t, flags=re.I)
    if gid == 'BLES01504' and (m := re.search(r'Hora:\s*(\d+):([0-5]\d)(?!:)', t)): return int(m[1])*60 + int(m[2]), C   # Silent Hill 2 HD
    hms = lambda m: int(m[1])*3600 + int(m[2])*60 + int(m[3])
    if m := re.search(r"(\d+):([0-5]\d)'([0-5]\d)", t): return hms(m), C
    if m := re.search(rf'{_LABEL}\D{{0,40}}?(\d{{1,4}})[:.]([0-5]\d)[:.]([0-5]\d)(?!\d)', t, re.I | re.S): return hms(m), C
    if m := re.search(r'(?<![\d:.])(\d{1,4}):([0-5]\d):([0-5]\d)(?![\d:])', t): return hms(m), C if gid else M
    h = r'(\d{1,4})\s*(?:horas?|hours?|hrs?|heures?|stunden|std|ore|ora|h)\b\.?'; mi = r'(\d{1,2})\s*(?:minut\w*|min|m)\b'
    if m := re.search(rf'{h}(?:\s*(?:y|and|et|und|e|,)?\s*{mi})?', t, re.I): return int(m[1])*3600 + int(m[2] or 0)*60, C
    if re.search(_LABEL, t, re.I) and (m := re.search(mi, t, re.I)): return int(m[1])*60, C
    if m := re.search(rf'{_LABEL}[^\d\n]{{0,25}}(\d{{1,4}}):([0-5]\d)(?![:\d])', t, re.I): return int(m[1])*3600 + int(m[2])*60, C if gid in _HM else P
    if gid in _HM and (m := re.search(r'(?<![\d:])(\d{1,4}):([0-5]\d)(?![\d:])', t)): return int(m[1])*3600 + int(m[2])*60, C
    return None

# --- PS1: ID → block of the save --------------------------------------------------------------
def _silent_hill(b):
    v = [(u32(b, o + 0x250) + ((b[o + 0x25C] >> 1 & 3) << 32))/4096 for o in range(0x380, len(b) - 0x27F, 0x280)]
    return max(v, default=0), C, '20.12 fixed point in each slot (+0x250)'
def _tekken(o):
    def f(b):
        t = key('tekken'); m, n = t['multiplier'], t['increment']; c = b[0x200:0x400]; x = bytes((c[i] - (c[i-1]*m + n if i else 0)) & 255 for i in range(len(c)))
        return u32(x, o)/50, M, 'Frames at 50 Hz in the scrambled block at 0x200'
    return f
PS1 = {
    'SLES-01514': _silent_hill, 'SLUS-00707': _silent_hill, 'SLPM-86192': _silent_hill,
    'SCES-00255': _tekken(9), 'SCES-01237': _tekken(0x11),
    'SLES-03336': lambda b: (u32(b, 0x384)/25, P, 'Frames at 0x384, assuming 25 per second'),
    'SCES-01420': lambda b: (u32(b, 0x128)/50, D, 'Counter at 0x128, assuming 50 Hz'),
}

# --- PS2: ID → {file: bytes} ------------------------------------------------------------------
def _main_file(fs): return next(v for k, v in fs.items() if re.match(r'B[A-Z]S[CL]', k))
def _hms(d, o):
    h, m, s = struct.unpack_from('<3I', d, o)
    return h*3600 + m*60 + s if m < 60 and s < 60 and h < 1000 else 0
def _jak(fs):
    v = [struct.unpack_from('<Q', d, 0x490)[0]/300 for k, d in fs.items() if k.startswith('bank') and d[0x49e:0x4a0] == b'\x67\0']
    return max(v, default=0), P, 'Tag 103 of bank*.bin, in 1/300 s'
def _gow2(f):
    d = _main_file(f); return max(u32(d, o) for o in range(8, 0xA0, 16)), M, 'Seconds of each slot in the index'
def _ratchet(f):
    return max((u32(d, 0x3C)/50 for k, d in f.items() if re.match(r'save\d', k)), default=0), D, 'Counter 3 of save*.bin, assuming 50 Hz'
PS2 = {
    'SCES-54206': _gow2, 'SCES-50916': _ratchet,
    'SCES-53326': lambda f: (u32(_main_file(f), 0x28)/50, D, 'Counter at 0x28, assuming 50 Hz') if _main_file(f)[:6] == b'MCSTAT' else None,
    'SCES-50971': lambda f: (u32(f['system.bin'], 0x10)/50, C, 'Frames at 50 Hz in system.bin 0x10'),
    'SCES-50494': lambda f: (u32(_main_file(f), 0x10), C, 'Seconds at 0x10'),
    'SLES-53825': lambda f: (_hms(_main_file(f), 0), P, 'Hours, minutes and seconds in the header'),
    'SLES-52868': lambda f: (u32(_main_file(f), 0x418)/50, P, 'Frames at 0x418, assuming 50 Hz'),
    'SLES-50247': lambda f: (u32(_main_file(f), 0x98)/50, P, 'Frames at 0x98, assuming 50 Hz'),
    'SCES-50361': _jak,
    'SLES-50821': lambda f: (max(_hms(d, 0x1C) for k, d in f.items() if 'zero' in k), P, 'Hours, minutes and seconds at 0x1C'),
    'SLES-52384': lambda f: (_hms(_main_file(f), 0x3C), D, 'Hours, minutes and seconds at 0x3C'),
    'SLES-55147': lambda f: (struct.unpack_from('<f', _main_file(f), 0x2C)[0], D, 'Float at 0x2C, assuming seconds'),
}

# --- GameCube: first 3 letters of the ID → whole .gci (with its 0x40 header) -------------------
def _melee(d):
    m = melee_block(d)
    return b32(m, 0x20C), C, 'Seconds with the game running, menus included', b32(m, 0x208)
def _sc2(d):
    """European Soulcalibur II: block scrambled with a 16-bit key; the time comes after the character table."""
    if d[3:4] != b'P': return None
    k0 = key('soulcalibur2')['key']; b = bytearray(d[0x4040:0x6040]); k = b[0x1FF6] | b[0x1FF7] << 8; x = ((k >> 3) | (k & 7) << 13) ^ k0
    for i in range(0x1FF6): b[i] ^= x & 255; x = ((x >> 1 | (x & 1) << 15)*5 + 1) & 0xFFFF
    return (b32(b, 0x173B), C, 'Seconds in the scrambled block (0x173B)') if b[0x1738:0x173B] == b'\x27\x07\x41' else None
def _cvx(d): return max(b32(d, o)/60 for o in range(0x2864, min(len(d) - 4, 0x2864 + 0x838*10), 0x838)), P, 'Counter of each slot (0x2864), assuming 60 per second'
GC = {
    'GL8': lambda d: (b32(d, 0x209C), M, 'Seconds at 0x205C'),
    'GBZ': lambda d: (b32(d, 0x16B4)/60, C, 'Frames (60 Hz) at 0x1674') if d[3:4] == b'P' else None,
    'GCD': _cvx, 'GRS': _sc2,
    'GAL': _melee,
    'GSN': lambda d: (b32(d, 0x28A8)/60, C, 'Frames (60 Hz) at 0x2868'),
    'GPV': lambda d: (b32(d, 0x12058)*60, P, 'Minutes at 0x12018'),
    'G4B': lambda d: (b32(d, 0x2088), M, 'Seconds at 0x2048') if b'data' in d[8:40] else None,
}

# --- Xbox 360: ID → {file: bytes} -------------------------------------------------------------
def _chrome(fs):
    """Dead Island and Call of Juarez: milliseconds (u64) right before the date."""
    v = []
    for d in fs.values():
        try: x = zlib.decompressobj(31).decompress(d, 4096)
        except zlib.error: continue
        if m := re.search(rb'\0\0\0\0(....)\x07[\xd9-\xe4]\0[\x01-\x0c]\0[\x01-\x1f]\0', x, re.S): v.append(int.from_bytes(m[1], 'big')/1000)
    return max(v, default=0), M, 'Milliseconds next to the date of the save'
def _tr2013(fs): return max((b32(v, 0x12) for k, v in fs.items() if k.startswith('savegame')), default=0), M, 'Seconds at 0x12'
def _banjo(fs): return sum(struct.unpack_from('>11H', fs['savegame.dat'], 0x22A)), M, 'Sum of the seconds per world'
def _darkness(fs):
    m = re.search(rb'STATS_GLOBAL_PLAYTIME {3}(.{4})', fs['_profile'], re.S)
    return (u32(m[1], 0)/20, D, 'STATS_GLOBAL_PLAYTIME, assuming 20 per second') if m else None
def _sc2hd(fs):
    d = fs['APP-DATA.BIN']; return (b32(d, 0x1853), P, 'Seconds at 0x1853, as in the GameCube version') if d[0x1850:0x1853] == b'\x28\x07\x41' else None
X360 = {'545407EE': _darkness, '58411411': _sc2hd, '4B4D07DF': _chrome, '584112B0': _chrome, '53510802': _tr2013, '58410954': _banjo}

# --- Wii U: last 8 digits of the ID → function that reads a file by name (None if missing) -------
def _em2(read):
    v = []
    for n in ('Save_A.dat', 'Save_B.dat'):
        d = read(n)
        if d and (i := d.find(b'PlayTime')) > 0: v.append(b32(d, i + 12))
    return max(v, default=0), M, 'PlayTime field, in seconds'
def _tphd(read):
    ds = [d for d in map(read, ('ZTP00.dat', 'ZTP01.dat', 'ZTP02.dat')) if d and len(d) >= 0x1B0]
    return max((struct.unpack_from('>Q', d, 0x1A8)[0]/62156250 for d in ds), default=0), M, 'Wii U ticks at 0x1A8'
def _bayo(read):
    ds = [d for d in map(read, ('data00', 'data01', 'data02')) if d and len(d) >= 0x28]
    return max((b32(d, 0x24)/60 for d in ds), default=0), P, 'Frames (60 Hz) at 0x24'
def _bayo2(read):
    d = read('save0000.sav')
    return (struct.unpack_from('>f', d, 0x54)[0]/60 if d else 0), D, 'Float at 0x54, assuming frames at 60 Hz'
WIIU = {'1011B000': _em2, '1019E600': _tphd, '1019E500': _tphd, '10157F00': _bayo, '10172700': _bayo2}

# --- 3DS: unique ID → (file of each profile, reader) --------------------------------------------
N3DS = {'00765': (re.compile(r'profile(\d)\.sav$', re.I), lambda d: (u32(d, 0x12), C, 'Seconds at 0x12'))}

# games that come with the console, by unique ID (Japan, USA, Europe, China, Korea, Taiwan)
BUILTIN3DS = {f'002{r}{k}': n for k, n in (('8', 'StreetPass Mii Plaza'), ('D', 'Face Raiders'), ('E', 'AR Games')) for r in '012678'}

# --- PS3: saves encrypted by the console. Each reader gets a ps3.SaveFile ----------------------
def _slots(z, o, stride, n): return max(v if (v := z.b32(o + i*stride)) < 0xFFFFFFFF else 0 for i in range(n) if o + i*stride + 4 <= z.size)
def _tru(z): return z.b32(0x1A0), M, 'Seconds at 0x1A0 of SYS-DATA'
def _gow1(z): return (max(z.f32(8 + 16*i) for i in range(4)), M, 'Seconds (float) in MASTER.BIN') if z.read(4, 4) == b'\xca\xfe\xba\xd1' else None
def _re4(z): return _slots(z, 0x3C8, 0xCD10, 22), C, 'Seconds of each slot at 0x3C8'
def _okami(z): return _slots(z, 0xD8, 0x17280, 30)/60, M, 'Counter of each slot at 0xD8, 60 per second'
def _cvx3(z): return _slots(z, 0x82C, 0x838, 15)/60, P, 'Counter of each slot (0x82C), assuming 60 per second'
def _nauts(z):
    m = re.search(rb'IST_TOTAL_TIME_PLAYED[ =]+(\d{1,8})', z.read(0, min(z.size, 0x8000))); return (int(m[1]), M, 'Field IST_TOTAL_TIME_PLAYED') if m else None
def _ico(z):
    if z.read(0, 6) == b'MCSTAT': return z.b32(0x28)/60, D, 'Counter at 0x28, assuming 60 per second'      # Shadow of the Colossus
    return (_slots(z, 8, 0x14, 5)/300, P, 'Counter of each slot in MASTER.BIN, assuming 1/300 s') if z.read(0, 2) == b'\0\0' else None
# IDs of every edition → file and reader
PS3 = {i: x for ids, *x in (
    ('BLUS30224 NPUB30370 BLES00409 NPEB00366 BLJS10044 BLKS20097 BLJS10087', 'SYS-DATA', _tru),
    ('BCUS98229 BCES00791 BCES00800 BLJM60200 BCAS20102 BCJS37002', 'MASTER.BIN', _gow1),
    ('NPUB30312 NPEB00342 NPJB00084', 'DATA.BIN', _re4),
    ('NPUB30720 NPEB00900 NPJB00195 BLJM60467 BLAS50523', 'OKAMI', _okami),
    ('NPUB30467 NPEB00553 NPJB00135 NPJD00001', 'DATA0.DAT', _cvx3),
    ('NPUB30577 NPEB00670', 'SAVEFILE', _nauts),
    ('BCUS98259 BCUS90190 BCES01097 BCES01115 BCAS20150', 'MASTER.BIN', _ico),
) for i in ids.split()}
def ps3_time(path, gid):
    """Time stored inside a PS3 save: tries to decrypt it and, if that doesn't fit, reads it as an already decrypted copy."""
    if gid not in PS3: return None
    nm, fn = PS3[gid]; file_id = KEYS.get('ps3', {}).get('games', {}).get(gid, ''); fs = {x.upper(): os.path.join(path, x) for x in os.listdir(path)}
    if nm not in fs: return None
    pfd = b''
    if 'PARAM.PFD' in fs:
        with open(fs['PARAM.PFD'], 'rb') as f: pfd = f.read()
    for k in dict.fromkeys((pfd_keys(pfd).get(nm), None)):
        try: r = fn(SaveFile(fs[nm], k, bytes.fromhex(file_id)))
        except (struct.error, ValueError, KeyError): r = None
        if r and 0 < r[0] < 3.6e6: return r
    if not file_id and nm in pfd_keys(pfd): raise MissingKey(f'the key for {gid} in keys\\ps3.json')
    return None
