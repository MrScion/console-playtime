"""Walks folders, recognises saves of classic consoles and returns a list of Save. It never writes anything."""
import configparser, datetime as dt, hashlib, json, os, re, struct, sys, threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from . import formats as F, games as G
from .userfiles import MissingKey, titles
from .model import Save, clean, normalize

SKIPPED = {'$recycle.bin', 'system volume information', '@eadir', '.@__thumb', '@recycle', '@recently-snapshot', '.git',
          'node_modules', '__pycache__', 'shadercache', 'shaders', 'textures'}
IGNORED = set('.png .jpg .jpeg .gif .bmp .ico .icn .exe .dll .zip .7z .rar .iso .chd .cso .rvz .wbfs .mp3 .mp4 .wav .pdf .txt '
              '.html .xml .md .py .js .log .dds .ttf .msi .css .csv .xlsx .json .nsp .xci .nca'.split())
APPS360 = set('423607D1 353507D1 423707D1 443807D1 494A07D1 544807D1 5848085B 58480880 584D07D1 464D07D1 304E07D1 463707D1 '
              '333707D1 4D5308CE 4D530A1B FFFE07D1 00000000'.split())
EMU = re.compile(r'dolphin|ppsspp|pcsx2|duckstation|rpcs3|cemu|citra|azahar|lime3ds|xenia|melonds|desmume|retrobat|retroarch|'
                 r'epsxe|flycast|reicast|redream|emudeck|libretro|\bemu(?:s|lador|ladores|lators?)?\b', re.I)
CORES = [(r'pcsx2|play!', 'PS2'), (r'psx|pcsx|swanstation|duckstation', 'PS1'), (r'ppsspp', 'PSP'), (r'dolphin', 'GameCube'),
    (r'citra', 'Nintendo 3DS'), (r'melonds|desmume', 'Nintendo DS'), (r'bsnes|snes', 'Super Nintendo'),
    (r'nestopia|fceu|mesen|quicknes', 'NES'), (r'gambatte|sameboy|gearboy|tgb', 'Game Boy / Color'),
    (r'mgba|vba|gpsp|meteor', 'Game Boy Advance'), (r'mupen|parallel n64', 'Nintendo 64'), (r' vb$|virtual boy', 'Virtual Boy'),
    (r'genesis|picodrive|blastem|megadrive', 'Mega Drive'), (r'kronos|yabause|saturn', 'Saturn'), (r'flycast|reicast', 'Dreamcast'),
    (r'pce|supergrafx', 'PC Engine'), (r'neopop|race', 'Neo Geo Pocket'), (r'wswan', 'WonderSwan'),
    (r'mame|neo$|fbneo|finalburn', 'Arcade'), (r'dosbox', 'MS-DOS'), (r'scummvm', 'ScummVM'), (r'uae', 'Amiga'),
    (r'vice', 'Commodore 64'), (r'handy|lynx', 'Atari Lynx'), (r'stella|prosystem|virtualjaguar', 'Atari')]
RE_PS = re.compile(r'^B[A-Z]?(S[A-Z]{3})[-_ ]?(\d{5})(.*)$', re.S)
FROM_TS = dt.datetime.fromtimestamp

T = titles()

def title_by_id(table, i):
    """Title by 4-letter ID or, failing that, the one from another region (same first 3 letters)."""
    return T[table].get(i[:4]) or next((v for k, v in T[table].items() if k[:3] == i[:3]), '')
def id_ps(x):
    m = re.match(r'^([A-Z]{4})[-_ ]?(\d{3})\.?(\d{2})', x)
    return f'{m[1]}-{m[2]}{m[3]}' if m else x
def is_ps1(gid):
    n = int(gid[5:10]) if gid[5:10].isdigit() else 0
    return {'SCES': n < 50000, 'SLES': n < 50000, 'SCED': n < 50000, 'SLED': n < 50000, 'SCUS': n < 97000, 'SLUS': n < 20000,
            'SLPS': n < 20000, 'SCPS': n < 11000 or 45000 <= n < 50000, 'SLPM': n >= 80000}.get(gid[:4], False)
def sha(*b): return hashlib.sha1(b'\0'.join(b)).hexdigest()[:20]
def read_ini(b):
    c = configparser.RawConfigParser(strict=False, delimiters=('=',)); c.optionxform = str
    c.read_string(b.decode('utf-8-sig', 'replace'))
    return lambda s: dict(c.items(s)) if c.has_section(s) else {}


class Scanner:
    def __init__(self, folders, on_progress=lambda *a: None, threads=12):
        self.folders, self.on_progress, self.threads = [os.path.abspath(c) for c in folders], on_progress, threads
        self.stop = threading.Event(); self.errors, self.profiles, self.seen = [], {}, set()
        self.n = dict(folders=0, files=0, tasks=0, done=0)

    # ============================================================================ walking
    def scan(self):
        ps = []
        with ThreadPoolExecutor(self.threads) as ex:
            pending, tasks = {ex.submit(self._list, c) for c in self.folders}, set()
            while pending or tasks:
                if self.stop.is_set():
                    for f in pending | tasks: f.cancel()
                    break
                completed, _ = wait(pending | tasks, timeout=.3, return_when=FIRST_COMPLETED)
                for f in completed:
                    if f in pending:
                        pending.discard(f); children, work = f.result()
                        pending |= {ex.submit(self._list, h) for h in children}
                        new_tasks = {ex.submit(self._task, *t) for t in work}; tasks |= new_tasks; self.n['tasks'] += len(new_tasks)
                    else: tasks.discard(f); self.n['done'] += 1; ps += f.result()
                self.on_progress(dict(self.n), len(ps))
        return self._finish(ps)

    def _list(self, path):
        """Returns (subfolders, tasks)."""
        real = os.path.normcase(path)
        if self.stop.is_set() or real in self.seen: return [], []
        self.seen.add(real); ds, fs = [], {}
        try:
            with os.scandir(path) as it:
                for e in it:
                    try:
                        if e.is_dir():
                            if e.name.lower() not in SKIPPED and not e.is_junction(): ds.append(e.path)
                        else: s = e.stat(); fs[e.name] = (e.path, s.st_size, s.st_mtime)
                    except OSError: pass
        except OSError as x: self.errors.append((path, str(x))); return [], []
        self.n['folders'] += 1; self.n['files'] += len(fs)
        nm = os.path.basename(path); parts = path.replace('\\', '/').lower().split('/'); parent_name = parts[-2] if len(parts) > 1 else ''
        # title folders: treated as a single save
        if m := re.match(r'^0005000[0e][-_ ]?([0-9a-f]{8})\b', nm, re.I): return [], [(self.wiiu, path, m[1].upper(), nm[m.end():])]
        if re.match(r'^[0-9a-f]{8}$', nm, re.I):
            if parent_name in ('00050000', '0005000e') and 'save' in parts[-4:]: return [], [(self.wiiu, path, nm.upper(), '')]
            if parent_name == '00040000' and 'title' in parts: return [], [(self.n3ds, path, nm[1:6].upper(), '')]
            if parent_name in ('00010000', '00010001', '00010004') and 'title' in parts: return [], [(self.wii, path, nm)]
        if m := re.match(r'^0x([0-9a-f]{5})\b\s*(.*)', nm, re.I): return [], [(self.n3ds, path, m[1].upper(), m[2])]
        if m := re.match(r'^00040000([0-9a-f]{8})\b\s*(.*)', nm, re.I): return [], [(self.n3ds, path, m[1][1:6].upper(), m[2])]
        lower_names = {k.lower() for k in fs}
        if 'param.sfo' in lower_names:                                        # on PSP, memory cards of PS1 games are .VMP files
            return ds, [(self.sfo, path, max(v[2] for v in fs.values()))] + [(self.card128, p, mt) for n, (p, size, mt) in fs.items() if n.lower().endswith('.vmp') and 0x20000 <= size <= 0x21000]
        if 'icon.sys' in lower_names and RE_PS.match(nm): return [], [(self.ps2_folder, path, fs)]
        t = []; tail = '/'.join(parts[-3:])
        x360 = bool(re.search(r'(?:^|[/\[ ])[0-9a-f]{8}(?:[\] ]|/|$)', tail)); ds_ = '3ds' not in tail and bool(re.search(r'(?<![a-z0-9])n?ds(?![a-z0-9])|melonds|desmume', '/'.join(parts)))
        fixed = {'playtime.dat': self.playtime, 'play_time.bin': self.citra, 'playstats.dat': self.playstats, 'timeplayed.ini': self.dolphin,
                 'ppsspp.ini': self.ppsspp, 'persistent_settings.dat': self.rpcs3, 'pld.dat': self.pld, 'fffe07d1.gpd': self.gpd}
        exts = {'.lrtl': self.retroarch, '.psv': self.psv, '.psu': self.psu, '.gci': self.gci, '.gcs': self.gcs}
        for n, (p, size, mt) in fs.items():
            b = n.lower(); ext = os.path.splitext(b)[1]
            if b in fixed: t.append((fixed[b], p))
            elif b in ('history', 'history.old'):
                if size and size % 22 == 0: t.append((self.history, p))
            elif ext in exts: t.append((exts[ext], p))
            elif ext in IGNORED or ext == '.gpd': pass
            elif ext in ('.raw', '.gcp') and 0x80000 <= size <= 0x1000000 and not size & (size - 1): t.append((self.gc_card, p))
            elif ext == '.dsv' or ext == '.sav' and ds_ and 512 <= size <= 0x2000000: t.append((self.nds, p, mt))
            elif 0x20000 <= size <= 0x21000: t.append((self.card128, p, mt))
            elif size >= 0x800000 and ext in ('.ps2', '.bin', '.vmc', '.mc2', '.vm2', '.vme', '.mcd', '.mc'): t.append((self.ps2_card, p))
            elif size >= 0xB000 and (not ext or x360): t.append((self.stfs, p, size))
        return ds, t

    def _task(self, fn, *a):
        if self.stop.is_set(): return []
        try: r = list(fn(*a) or [])
        except Exception as x: self.errors.append((a[0], f'{type(x).__name__}: {x}')); return []
        for p in r:
            p.path = p.path or a[0]
            if EMU.search(p.path): p.origin = 'Emulator'
            p.title, p.name = clean(p.title) or p.id, clean(p.name)
            p.source = p.source or os.path.basename(os.path.dirname(p.path))
        return r

    @staticmethod
    def _b(p, n=-1):
        with open(p, 'rb') as f: return f.read(n)
    @staticmethod
    def _read_text(*r):
        try:
            with open(os.path.join(*r), encoding='utf8', errors='replace') as f: return clean(f.read(65536).replace('\n', '\x01') if r[-1] != 'account.dat' else f.read(65536).replace('\n', '|'))
        except OSError: return ''
    def _wiiu_user(self, path, uid):
        """(ID, name) of a Wii U user; the name is that of their Mii, if the accounts folder is there."""
        m = re.match(r'(.*[\\/]usr[\\/]save)[\\/]', path); n = ''
        if m and (k := re.search(r'\|MiiName=([0-9a-fA-F]+)', '|' + self._read_text(m[1], 'system', 'act', uid, 'account.dat'))):
            try: n = clean(bytes.fromhex(k[1]).decode('utf-16-be', 'replace').split('\0')[0])
            except ValueError: pass
        return 'Wii U|' + uid, n or f'User {int(uid, 16) & 0xff} (Wii U)'
    @staticmethod
    def _game_time(p, table, gid, data):
        """Runs the game's own reader, if there is one. Unexpected data leaves the save without a time."""
        try: r = table[gid](data) if gid in table else None
        except MissingKey as x: p.add_note(str(x)); r = None
        except (KeyError, StopIteration, struct.error, IndexError, ValueError): r = None
        if r and 0 < r[0] < 36e6:
            p.with_time(*r[:3])
            if len(r) > 3: p.launches = r[3]
        return p

    # ============================================================================ PlayStation 1 and 2
    def _ps1(self, nm, ttl, block, source, deleted=False, path=''):
        m = RE_PS.match(nm); i = f'{m[1]}-{m[2]}' if m else ''
        p = Save('PS1', i, T['ps'].get(i) or ttl or nm, ttl, source=source, fingerprint=sha(nm.encode(), block), path=path)
        if deleted: p.add_note('Deleted save, but still on the card')
        return self._game_time(p, G.PS1, i, block)

    def _hist(self, i, n, f, source, path):
        return Save('PS1' if is_ps1(i) else 'PS2', i, T['ps'].get(i) or i, 'Console history', launches=n, record=True, source=source, path=path,
                       last_played=f if f and f > F.E2000 else None, fingerprint=sha(b'hist', i.encode(), str((n, f)).encode()),
                       note='63 launches is the most a PS2 records' if n >= 63 else '')

    def _ps2(self, nm, date, fs, source, path):
        if 'DATA-SYSTEM' in nm:
            v = {}
            for k in ('history.old', 'history'):
                for i, n, f in F.ps2_history(fs.get(k, b'')): v[i] = max(v.get(i, (0, F.E2000)), (n, f or F.E2000))
            return [self._hist(i, n, f, source, path) for i, (n, f) in v.items()]
        m = RE_PS.match(nm); i = f'{m[1]}-{m[2]}' if m else ''
        if not m or is_ps1(i): return []
        ic = fs.get('icon.sys', b''); ttl = F.sjis(ic[192:260]) if ic[:4] == b'PS2D' else ''
        d = [v for k, v in sorted(fs.items()) if k != 'icon.sys']
        p = Save('PS2', i, T['ps'].get(i) or ttl or nm, ttl or nm, last_played=date, source=source, fingerprint=sha(nm.encode(), *d), path=path)
        return [self._game_time(p, G.PS2, i, fs)]

    def history(self, p):
        return self._ps2('BEDATA-SYSTEM', None, {'history': self._b(p)}, os.path.basename(os.path.dirname(os.path.dirname(p))), p)
    def ps2_folder(self, path, fs):
        d = {n: self._b(p) for n, (p, t, _) in fs.items() if t < 4e6 and not n.lower().endswith(('.ico', '.icn')) and 'onflicted copy' not in n}
        return self._ps2(os.path.basename(path), FROM_TS(max(v[2] for v in fs.values())), d, os.path.basename(os.path.dirname(path)), path)
    def ps2_card(self, p):
        if self._b(p, 28) != F.PS2Card.MAGIC: return []
        d = self._b(p); s = os.path.splitext(os.path.basename(p))[0]
        try: cs = F.open_ps2(d)
        except ValueError as x: self.errors.append((p, f'Damaged card ({x}): only its history is searched')); cs = []
        r = [q for c in cs for q in self._ps2(*c, s, p)]
        if not any(q.record for q in r): r += [self._hist(*x, s, p) for x in F.carve_history(d)]
        return r
    def psu(self, p):
        n, f, fs = F.open_psu(self._b(p)); return self._ps2(n, f, fs, 'Single save (.psu)', p)
    def psv(self, p):
        c, n, f, d = F.open_psv(self._b(p)); s = 'PS3 virtual memory card (.PSV)'
        return self._ps2(n, f, d, s, p) if c == 'PS2' else [self._ps1(n, F.sjis(d[4:68]), d, s, path=p)]
    def card128(self, p, mt):
        d = self._b(p); img = F.ps1_card(d); s = 'PSP Memory Stick (.VMP)' if p.lower().endswith('.vmp') else os.path.splitext(os.path.basename(p))[0]
        if img:
            r = [self._ps1(n, t, b, s, x, p) for n, t, b, x in F.ps1_saves(img)]
            if EMU.search(p) and len({q.id for q in r}) == 1:      # card with a single game: the file date is its own
                for q in r: q.last_played = FROM_TS(mt)
            return r
        if d[255*512:255*512+16] == b'\x55'*16:
            return [Save('Dreamcast', '', t or n, n, last_played=f, source=s, fingerprint=sha(n.encode(), str(f).encode())) for n, f, t in F.vmu(d)]
    def playtime(self, p):
        ps2 = 'pcsx2' in p.lower(); r = []
        for l in self._b(p).decode('utf8', 'replace').splitlines():
            x = l.split()
            if len(x) >= 3 and x[1].isdigit() and x[2].isdigit():
                i = id_ps(x[0]); r.append(Save('PS2' if ps2 else 'PS1', i, T['ps'].get(i) or i, 'Emulator record', last_played=FROM_TS(int(x[2])) if int(x[2]) else None,
                    origin='Emulator', record=True, source='PCSX2' if ps2 else 'DuckStation').with_time(int(x[1]), G.C, 'Emulator record'))
        return r

    # ============================================================================ PS3 and PSP
    def sfo(self, path, mt):
        d = self._b(next(os.path.join(path, x) for x in os.listdir(path) if x.lower() == 'param.sfo')); o = F.read_sfo(d)
        nm, cat = o.get('SAVEDATA_DIRECTORY') or os.path.basename(path), o.get('CATEGORY')
        if cat not in ('SD', 'MS') or not re.match(r'[A-Z]{4}\d{5}', nm) or nm[:4] in ('PPCD', 'NPIA', 'CUSA', 'PPSA'): return []
        ps3 = cat == 'SD'; i = f'{nm[:4]}-{nm[4:9]}'; tx = [o.get(k) for k in (('SUB_TITLE', 'DETAIL', 'TITLE') if ps3 else ('SAVEDATA_TITLE', 'SAVEDATA_DETAIL'))]
        c = 'PS3' if ps3 else 'PS1' if nm[0] == 'S' else 'PSP'; own = clean(o.get('TITLE'))
        ttl = (T['ps'] if c == 'PS1' else T['sfo']).get(i) or own or i
        if i in ('BLES-01504', 'BLES-01195'): ttl = own            # collections: each game has its own title
        p = Save(c, i, ttl, ' / '.join(x for x in map(clean, tx[:2]) if x)[:300], last_played=FROM_TS(mt), fingerprint=sha(nm.encode(), d),
                    source='PS3 hard drive' if ps3 else 'PSP Memory Stick')
        if ps3:                                                       # PSN account or, failing that, the console's local user
            m = re.match(r'(.*[\\/]home[\\/](\d{8}))[\\/]', path); account = clean(o.get('ACCOUNT_ID')); local = self._read_text(m[1], 'localusername') if m else ''
            if account.strip('0'): p.profile, p.person = 'PSN|' + account, local or 'PSN ' + account
            elif m: p.profile, p.person = f'PS3|{m[2]}', local or f'User {int(m[2])} (PS3)'
        r = c != 'PS1' and G.text_time('\n'.join(x for x in tx if x), nm)
        if r: p.with_time(*r, 'Written by the game in the save')
        elif ps3:
            try: p.with_time(*(G.ps3_time(path, nm[:9]) or (0, '', '')))
            except MissingKey as x: p.add_note(str(x))
        return [p]
    def _emu_record(self, c, i, table_, src, secs, u, method_):
        return Save(c, i, T[table_].get(i, ''), 'Emulator record', last_played=u, origin='Emulator', source=src, record=True).with_time(secs, G.C, method_)
    def ppsspp(self, p):
        r = []
        for k, v in read_ini(self._b(p))('PlayTime').items():
            s, _, u = v.partition(','); u = int(u or 0); u = u/1e9 if u > 1e12 else u
            r.append(self._emu_record('PSP', f'{k[:4]}-{k[4:9]}', 'sfo', 'PPSSPP', int(s), FROM_TS(u) if u else None, 'PPSSPP record'))
        return r
    def rpcs3(self, p):
        g = read_ini(self._b(p)); t, u = g('Playtime'), g('LastPlayed')
        return [self._emu_record('PS3', f'{k[:4]}-{k[4:]}', 'sfo', 'RPCS3', int(t.get(k) or 0)//1000, dt.datetime.fromisoformat(u[k]) if u.get(k) else None, 'RPCS3 record')
                for k in {**t, **u} if re.match(r'[A-Z]{4}\d{5}$', k)]

    # ============================================================================ Xbox 360
    def stfs(self, p, size):
        d = self._b(p, 0x1800)
        if d[:4] not in F.STFS: return []
        h = F.stfs_header(d); base = os.path.basename(p).upper()
        for n, x in re.findall(r'([^/\\]+?) \[([0-9A-F]{16})\]', p): self.profiles[x] = n     # "Name [ID]" folders
        if h['kind'] == '00010000':                                   # profile: contains the list of games played
            prof = base if re.match(r'^[0-9A-F]{16}$', base) else h['profile']; n = next(iter(h['names']), '')
            if n: self.profiles.setdefault(prof, n)
            return self.gpd(p, F.open_stfs(self._b(p)).get('FFFE07D1.gpd', b''), prof)
        if h['kind'] != '00000001' or h['id'] in APPS360: return []
        sep = lambda x: re.sub(r'(?<=[^\d:.\s])(?=\d+:\d\d:\d\d)', ' ', x)      # "LEVEL12:34:56"
        ts = [(x, G.text_time(sep(x), h['id'])) for x in h['names']]; nm, r = next((z for z in ts if z[1]), ts[0] if ts else ('', None))
        q = Save('Xbox 360', h['id'], h['title'], nm, source='Xbox 360 save', fingerprint=sha(d), profile='Xbox 360|' + h['profile'])
        if h['id'] in G.X360 and size < 5e7: self._game_time(q, G.X360, h['id'], F.open_stfs(self._b(p)))
        if r and not q.seconds: q.with_time(*r, 'Written by the game in the save\'s title')
        return [q]
    def gpd(self, p, d=None, prof=''):
        prof = prof or os.path.basename(os.path.dirname(p)).upper(); d = self._b(p) if d is None else d
        return [Save('Xbox 360', i, n, 'Profile record', last_played=f, source='Xbox 360 profile', profile='Xbox 360|' + prof, record=True, fingerprint=sha(prof.encode(), i.encode(), str(f).encode()))
                for i, n, f in F.gpd_titles(d) if i not in APPS360]

    # ============================================================================ Nintendo
    def _gci(self, d, p, source):
        i, nm, f, ttl, com = F.read_gci(d)
        if not re.match(r'^[A-Z0-9]{6}$', i): raise ValueError('invalid GCI header')
        q = Save('GameCube', i[:4], title_by_id('gc', i) or ttl or nm, ' · '.join(x for x in (ttl, com, nm) if x), last_played=f, fingerprint=sha(d), path=p, source=source)
        return self._game_time(q, G.GC, i[:3], d)
    def gci(self, p): return [self._gci(self._b(p), p, 'Single save (.gci)')]
    def gcs(self, p): return [self._gci(self._b(p)[0x110:], p, 'Single save (.gcs)')]
    def gc_card(self, p): return [self._gci(g, p, os.path.splitext(os.path.basename(p))[0]) for g in F.open_gc_raw(self._b(p))]
    @staticmethod
    def _tree(path):
        r = []
        for b, ds, fs in os.walk(path):
            ds[:] = [d for d in ds if d.lower() not in SKIPPED]
            for n in fs:
                q = os.path.join(b, n)
                try: s = os.stat(q); r.append((q, s.st_size, s.st_mtime))
                except OSError: pass
        return r
    @staticmethod
    def _tree_hash(path, fs): return sha(*(f'{os.path.relpath(p, path).lower()}{t}{int(m)//2}'.encode() for p, t, m in sorted(fs)))
    def wiiu(self, path, i, nm):
        fs = [x for x in self._tree(path) if '/meta/' not in x[0].replace('\\', '/').lower()]
        if not fs or i == '10105700': return []                        # YouTube
        ttl = T['wiiu'].get(i, '')
        if not ttl:
            try:
                with open(os.path.join(path, 'meta', 'meta.xml'), encoding='utf8') as f: ttl = re.search(r'<longname_(?:en|es)[^>]*>([^<]+)<', f.read())[1]
            except (OSError, TypeError): ttl = nm.strip(' -_')
        de = lambda x: (m := re.search(r'[\\/](8000[0-9a-f]{4})[\\/]', x[0][len(path):], re.I)) and m[1].lower()
        us = sorted({de(x) for x in fs} - {None}); r = []
        for u in us or [None]:                                         # one save per user; shared files count for everyone
            g = [x for x in fs if de(x) in (u, None)]; prof, user_name = self._wiiu_user(path, u) if u else ('', '')
            def read(n): return max((self._b(p) for p, _, _ in g if os.path.basename(p) == n), key=len, default=None)
            q = Save('Wii U', '00050000' + i, ttl, last_played=FROM_TS(max(x[2] for x in g)), fingerprint=self._tree_hash(path, g), source='Wii U save backup', path=path, profile=prof, person=user_name)
            r.append(self._game_time(q, G.WIIU, i, read))
        return r
    def playstats(self, p):
        s = 'Cemu' if EMU.search(p) else 'Wii U record'; m = re.search(r'[\\/](8000[0-9a-f]{4})[\\/]', p, re.I); prof, nm = self._wiiu_user(p, m[1].lower()) if m else ('', '')
        return [Save('Wii U', i, T['wiiu'].get(i[8:], ''), 'Activity log', launches=a or None, last_played=u, record=True, source=s, profile=prof, person=nm, note='' if m else 'Less than a minute')
                .with_time(m*60, G.C, 'Activity log, in minutes') for i, m, a, u in F.playstats(self._b(p)) if i.startswith('00050000')]
    def n3ds(self, path, i, nm):
        fs = [x for x in self._tree(path) if not re.search(r'[/\\]content[/\\]|\.(?:tmd|app)$|metadata$', x[0], re.I)]
        if not fs: return []
        base = dict(console='Nintendo 3DS', id=i, title=T['n3ds'].get(i) or nm, path=path, source='3DS save backup', last_played=FROM_TS(max(x[2] for x in fs))); r = []
        if i in G.N3DS:
            rx, fn = G.N3DS[i]
            for p, t, _ in fs:
                if (k := rx.search(p)) and t > 0x20: b = self._b(p); r.append(Save(**base, name=f'Profile {k[1]}', fingerprint=sha(b)).with_time(*fn(b)))
        return r or [Save(**base, fingerprint=self._tree_hash(path, fs))]
    def _jksm_titles(self, p):
        """Names JKSM saved on the same SD card, a few folders above its backup of the activity log."""
        r = {}
        for _ in range(5):
            p = os.path.dirname(p)
            for n in ('titles', 'nand'):
                f = os.path.join(p, n)
                if os.path.isfile(f) and os.path.getsize(f) < 0x100000: r.update(F.jksm_titles(self._b(f)))
            if r: break
        return r
    def pld(self, p):
        nm = self._jksm_titles(p); r = []
        for i, s, a, u, after in F.pld(self._b(p)):
            k = i[-7:-2]; con, note = 'Nintendo 3DS', ''; ttl = T['n3ds'].get(k) or nm.get(i, '')
            if i.startswith('00040002'): full = ttl or nm.get('00040000' + i[8:14] + '00'); k, ttl = k + '-demo', f'{full or k} (demo)'
            elif i.startswith('00040010') and k in G.BUILTIN3DS: ttl = G.BUILTIN3DS[k]
            elif i[:8] in ('00048000', '00048004'):                    # DS cartridges and DSiWare: the ID is the 4-letter code
                con, k = 'Nintendo DS', bytes.fromhex(i[8:]).decode('latin1'); ttl = title_by_id('nds', k) or nm.get(i, '')
                if i[:8] == '00048000': note = 'As the cartridge identifies itself: DS flash cards use the code of another game'
            elif not i.startswith('00040000'): continue                # system applications
            q = Save(con, k, ttl, 'Activity log', launches=a or None, last_played=u, record=True, source='3DS record', note=note).with_time(s, G.C, 'Console activity log')
            if after: q.date_reliable = False; q.add_note(f'The console clock was wrong: last played after {after:%Y-%m-%d}')
            r.append(q)
        return r
    def citra(self, p):
        d = self._b(p); v = [(f'{i:016X}', s) for i, s in struct.iter_unpack('<QQ', d[:len(d)//16*16])]
        return [self._emu_record('Nintendo 3DS', i[-7:-2], 'n3ds', 'Citra / Azahar', s, None, 'Emulator record') for i, s in v if i.startswith('00040000')]
    def wii(self, path, h):
        i = bytes.fromhex(h).decode('latin1'); fs = [x for x in self._tree(path) if '/data/' in x[0].replace('\\', '/')]
        if not fs or not i.isalnum(): return []
        try: b = self._b(os.path.join(path, 'data', 'banner.bin'), 0xA0)
        except OSError: b = b''
        ttl, sub = (F.u16be(b[0x20:0x60]), F.u16be(b[0x60:0xA0])) if b[:4] == b'WIBN' else ('', '')
        return [Save('Wii', i, title_by_id('wii', i) or ttl, f'{ttl} {sub}', last_played=FROM_TS(max(x[2] for x in fs)), fingerprint=self._tree_hash(path, fs), source='Wii memory', path=path)]
    def dolphin(self, p):
        r = []
        for i, v in re.findall(r'^(\w{4,6})\s*=\s*(0x[0-9a-fA-F]+|\d+)', self._b(p).decode('utf8', 'replace'), re.M):
            q = self._emu_record('GameCube' if i[0] in 'GDP' else 'Wii', i[:4], 'gc', 'Dolphin', int(v, 0)//1000, None, 'Dolphin record')
            q.title = title_by_id('gc' if q.console == 'GameCube' else 'wii', i); r.append(q)
        return r
    def nds(self, p, mt):
        d = self._b(p); d = d[:-122] if b'|-DESMUME SAVE-|' in d[-32:] else d
        if not d.strip(b'\xff').strip(b'\0'): return []
        n = re.sub(r'^\d{4}\s*-\s*|\s*[\(\[][^\)\]]*[\)\]]', '', os.path.splitext(os.path.basename(p))[0]).replace('_', ' ')
        return [Save('Nintendo DS', '', n, os.path.basename(p), last_played=FROM_TS(mt), fingerprint=sha(d), source='Single save (.sav)')]

    # ============================================================================ RetroArch
    def retroarch(self, p):
        j = json.loads(self._b(p)); h, m, s = map(int, j.get('runtime', '0:0:0').split(':')); core = os.path.basename(os.path.dirname(p))
        c = next((c for rx, c in CORES if re.search(rx, core, re.I)), 'Other (RetroArch)')
        try: u = dt.datetime.fromisoformat(j['last_played'])
        except (KeyError, ValueError): u = None
        n = re.sub(r'\s*\((?!Dis[ck])[^)]*\)|\s*\[[^]]*\]', '', os.path.splitext(os.path.basename(p))[0])
        return [Save(c, '', n, 'Emulator record', last_played=u, origin='Emulator', source=f'RetroArch ({core})', record=True).with_time(h*3600 + m*60 + s, G.C, 'RetroArch record')]

    # ============================================================================ finishing: copies, titles and dates
    def _finish(self, ps):
        u = {}
        for p in ps:
            k = (p.console, p.id, p.fingerprint) if p.fingerprint else (p.console, p.id, p.source, p.title, p.profile); a = u.get(k)
            if a is None: u[k] = p; continue
            if not p.fingerprint:                                           # same record in two places: the longest wins
                a.with_time(p.seconds, p.reliability, p.method); a.last_played = max(filter(None, (a.last_played, p.last_played)), default=None)
            else:                                                      # identical save: keep the console one and the oldest date
                f = min(filter(None, (a.last_played, p.last_played)), default=None)
                if a.origin == 'Emulator' and p.origin == 'Console': p.copies, a.copies = a.copies, []; u[k], a, p = p, p, a
                a.last_played = f
            if p.path != a.path: a.copies.append(p.path)
        ps = list(u.values()); ttl = defaultdict(dict)
        for p in ps:
            if p.id and p.title and p.title != p.id: ttl[p.console].setdefault(p.id, p.title)
        several = defaultdict(set)                                      # on these consoles each slot may have its own text: a single title per ID
        for p in ps:
            if p.console in ('PS1', 'PS2', 'GameCube') and p.id and p.title not in ('', p.id): several[p.console, p.id].add(p.title)
        for (c, i), v in several.items(): ttl[c][i] = min(v, key=lambda x: (bool(RE_PS.match(x)), len(x), x))
        for p in ps:
            if not p.title or p.title == p.id: p.title = ttl[p.console].get(p.id) or T['ps'].get(p.id) or p.id or 'Untitled'
            elif p.id and p.console in ('Xbox 360', 'PS1', 'PS2', 'GameCube'): p.title = ttl[p.console][p.id]
            if p.console == 'Xbox 360': x = p.profile[9:]; p.person = self.profiles.get(x) or 'Xbox ' + x
        limit = dt.datetime.now() + dt.timedelta(days=1); g = defaultdict(list)
        for p in ps:
            if p.last_played and not dt.datetime(1995, 1, 1) < p.last_played < limit: p.last_played = None
            if p.last_played and not p.record: g[p.console].append(p)
        for v in g.values():                                           # many games saved within minutes: it is a copy
            v.sort(key=lambda p: p.last_played); i = 0
            for j in range(len(v)):
                while v[j].last_played - v[i].last_played > dt.timedelta(minutes=10): i += 1
                if len({normalize(p.title) for p in v[i:j+1]}) >= 5:
                    for p in v[i:j+1]:
                        p.date_reliable = False
            days = defaultdict(list)                                    # if nearly the whole day is a copy, so is the rest of it
            for p in v: days[p.last_played.date()].append(p)
            for w in days.values():
                if sum(not p.date_reliable for p in w) >= max(5, len(w)*.6):
                    for p in w: p.date_reliable = False
            for p in v:
                if not p.date_reliable: p.add_note('Date of a bulk copy, not of play')
        return ps
