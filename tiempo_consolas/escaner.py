"""Recorre carpetas, reconoce partidas de consolas clásicas y devuelve una lista de Partida. No escribe nada."""
import configparser, datetime as dt, hashlib, json, os, re, struct, sys, threading
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from . import formatos as F, juegos as G
from .complementos import FaltaClave, titulos
from .modelo import Partida, limpiar, normal

SALTAR = {'$recycle.bin', 'system volume information', '@eadir', '.@__thumb', '@recycle', '@recently-snapshot', '.git',
          'node_modules', '__pycache__', 'shadercache', 'shaders', 'textures'}
IGNORAR = set('.png .jpg .jpeg .gif .bmp .ico .icn .exe .dll .zip .7z .rar .iso .chd .cso .rvz .wbfs .mp3 .mp4 .wav .pdf .txt '
              '.html .xml .md .py .js .log .dds .ttf .msi .css .csv .xlsx .json .nsp .xci .nca'.split())
APPS360 = set('423607D1 353507D1 423707D1 443807D1 494A07D1 544807D1 5848085B 58480880 584D07D1 464D07D1 304E07D1 463707D1 '
              '333707D1 4D5308CE 4D530A1B FFFE07D1 00000000'.split())
EMU = re.compile(r'dolphin|ppsspp|pcsx2|duckstation|rpcs3|cemu|citra|azahar|lime3ds|xenia|melonds|desmume|retrobat|retroarch|'
                 r'epsxe|flycast|reicast|redream|emudeck|libretro|\bemu(?:s|lador|ladores|lators?)?\b', re.I)
NUCLEOS = [(r'pcsx2|play!', 'PS2'), (r'psx|pcsx|swanstation|duckstation', 'PS1'), (r'ppsspp', 'PSP'), (r'dolphin', 'GameCube'),
    (r'citra', 'Nintendo 3DS'), (r'melonds|desmume', 'Nintendo DS'), (r'bsnes|snes', 'Super Nintendo'),
    (r'nestopia|fceu|mesen|quicknes', 'NES'), (r'gambatte|sameboy|gearboy|tgb', 'Game Boy / Color'),
    (r'mgba|vba|gpsp|meteor', 'Game Boy Advance'), (r'mupen|parallel n64', 'Nintendo 64'), (r' vb$|virtual boy', 'Virtual Boy'),
    (r'genesis|picodrive|blastem|megadrive', 'Mega Drive'), (r'kronos|yabause|saturn', 'Saturn'), (r'flycast|reicast', 'Dreamcast'),
    (r'pce|supergrafx', 'PC Engine'), (r'neopop|race', 'Neo Geo Pocket'), (r'wswan', 'WonderSwan'),
    (r'mame|neo$|fbneo|finalburn', 'Arcade'), (r'dosbox', 'MS-DOS'), (r'scummvm', 'ScummVM'), (r'uae', 'Amiga'),
    (r'vice', 'Commodore 64'), (r'handy|lynx', 'Atari Lynx'), (r'stella|prosystem|virtualjaguar', 'Atari')]
RE_PS = re.compile(r'^B[A-Z]?(S[A-Z]{3})[-_ ]?(\d{5})(.*)$', re.S)
DIA = dt.datetime.fromtimestamp

T = titulos()

def por_id(tabla, i):
    """Título por ID de 4 letras; si no está, el de otra región (mismas 3 primeras letras)."""
    return T[tabla].get(i[:4]) or next((v for k, v in T[tabla].items() if k[:3] == i[:3]), '')
def id_ps(x):
    m = re.match(r'^([A-Z]{4})[-_ ]?(\d{3})\.?(\d{2})', x)
    return f'{m[1]}-{m[2]}{m[3]}' if m else x
def es_ps1(gid):
    n = int(gid[5:10]) if gid[5:10].isdigit() else 0
    return {'SCES': n < 50000, 'SLES': n < 50000, 'SCED': n < 50000, 'SLED': n < 50000, 'SCUS': n < 97000, 'SLUS': n < 20000,
            'SLPS': n < 20000, 'SCPS': n < 11000 or 45000 <= n < 50000, 'SLPM': n >= 80000}.get(gid[:4], False)
def sha(*b): return hashlib.sha1(b'\0'.join(b)).hexdigest()[:20]
def ini(b):
    c = configparser.RawConfigParser(strict=False, delimiters=('=',)); c.optionxform = str
    c.read_string(b.decode('utf-8-sig', 'replace'))
    return lambda s: dict(c.items(s)) if c.has_section(s) else {}


class Escaner:
    def __init__(self, carpetas, aviso=lambda *a: None, hilos=12):
        self.carpetas, self.aviso, self.hilos = [os.path.abspath(c) for c in carpetas], aviso, hilos
        self.parar = threading.Event(); self.errores, self.perfiles, self.vistos = [], {}, set()
        self.n = dict(carpetas=0, ficheros=0, tareas=0, hechas=0)

    # ============================================================================ recorrido
    def buscar(self):
        ps = []
        with ThreadPoolExecutor(self.hilos) as ex:
            pend, tareas = {ex.submit(self._listar, c) for c in self.carpetas}, set()
            while pend or tareas:
                if self.parar.is_set():
                    for f in pend | tareas: f.cancel()
                    break
                listos, _ = wait(pend | tareas, timeout=.3, return_when=FIRST_COMPLETED)
                for f in listos:
                    if f in pend:
                        pend.discard(f); hijas, trabajo = f.result()
                        pend |= {ex.submit(self._listar, h) for h in hijas}
                        nuevas = {ex.submit(self._tarea, *t) for t in trabajo}; tareas |= nuevas; self.n['tareas'] += len(nuevas)
                    else: tareas.discard(f); self.n['hechas'] += 1; ps += f.result()
                self.aviso(dict(self.n), len(ps))
        return self._rematar(ps)

    def _listar(self, ruta):
        """Devuelve (subcarpetas, tareas)."""
        real = os.path.normcase(ruta)
        if self.parar.is_set() or real in self.vistos: return [], []
        self.vistos.add(real); ds, fs = [], {}
        try:
            with os.scandir(ruta) as it:
                for e in it:
                    try:
                        if e.is_dir():
                            if e.name.lower() not in SALTAR and not e.is_junction(): ds.append(e.path)
                        else: s = e.stat(); fs[e.name] = (e.path, s.st_size, s.st_mtime)
                    except OSError: pass
        except OSError as x: self.errores.append((ruta, str(x))); return [], []
        self.n['carpetas'] += 1; self.n['ficheros'] += len(fs)
        nom = os.path.basename(ruta); partes = ruta.replace('\\', '/').lower().split('/'); padre = partes[-2] if len(partes) > 1 else ''
        # carpetas de título: se tratan como una sola partida
        if m := re.match(r'^0005000[0e][-_ ]?([0-9a-f]{8})\b', nom, re.I): return [], [(self.wiiu, ruta, m[1].upper(), nom[m.end():])]
        if re.match(r'^[0-9a-f]{8}$', nom, re.I):
            if padre in ('00050000', '0005000e') and 'save' in partes[-4:]: return [], [(self.wiiu, ruta, nom.upper(), '')]
            if padre == '00040000' and 'title' in partes: return [], [(self.n3ds, ruta, nom[1:6].upper(), '')]
            if padre in ('00010000', '00010001', '00010004') and 'title' in partes: return [], [(self.wii, ruta, nom)]
        if m := re.match(r'^0x([0-9a-f]{5})\b\s*(.*)', nom, re.I): return [], [(self.n3ds, ruta, m[1].upper(), m[2])]
        if m := re.match(r'^00040000([0-9a-f]{8})\b\s*(.*)', nom, re.I): return [], [(self.n3ds, ruta, m[1][1:6].upper(), m[2])]
        baj = {k.lower() for k in fs}
        if 'param.sfo' in baj:                                        # en PSP, las tarjetas de los juegos de PS1 van en .VMP
            return ds, [(self.sfo, ruta, max(v[2] for v in fs.values()))] + [(self.tarjeta128, p, mt) for n, (p, tam, mt) in fs.items() if n.lower().endswith('.vmp') and 0x20000 <= tam <= 0x21000]
        if 'icon.sys' in baj and RE_PS.match(nom): return [], [(self.ps2_carpeta, ruta, fs)]
        t = []; cola = '/'.join(partes[-3:])
        x360 = bool(re.search(r'(?:^|[/\[ ])[0-9a-f]{8}(?:[\] ]|/|$)', cola)); ds_ = '3ds' not in cola and bool(re.search(r'(?<![a-z0-9])n?ds(?![a-z0-9])|melonds|desmume', '/'.join(partes)))
        fijos = {'playtime.dat': self.playtime, 'play_time.bin': self.citra, 'playstats.dat': self.playstats, 'timeplayed.ini': self.dolphin,
                 'ppsspp.ini': self.ppsspp, 'persistent_settings.dat': self.rpcs3, 'pld.dat': self.pld, 'fffe07d1.gpd': self.gpd}
        exts = {'.lrtl': self.retroarch, '.psv': self.psv, '.psu': self.psu, '.gci': self.gci, '.gcs': self.gcs}
        for n, (p, tam, mt) in fs.items():
            b = n.lower(); ext = os.path.splitext(b)[1]
            if b in fijos: t.append((fijos[b], p))
            elif b in ('history', 'history.old'):
                if tam and tam % 22 == 0: t.append((self.historial, p))
            elif ext in exts: t.append((exts[ext], p))
            elif ext in IGNORAR or ext == '.gpd': pass
            elif ext in ('.raw', '.gcp') and 0x80000 <= tam <= 0x1000000 and not tam & (tam - 1): t.append((self.gc_tarjeta, p))
            elif ext == '.dsv' or ext == '.sav' and ds_ and 512 <= tam <= 0x2000000: t.append((self.nds, p, mt))
            elif 0x20000 <= tam <= 0x21000: t.append((self.tarjeta128, p, mt))
            elif tam >= 0x800000 and ext in ('.ps2', '.bin', '.vmc', '.mc2', '.vm2', '.vme', '.mcd', '.mc'): t.append((self.ps2_tarjeta, p))
            elif tam >= 0xB000 and (not ext or x360): t.append((self.stfs, p, tam))
        return ds, t

    def _tarea(self, fn, *a):
        if self.parar.is_set(): return []
        try: r = list(fn(*a) or [])
        except Exception as x: self.errores.append((a[0], f'{type(x).__name__}: {x}')); return []
        for p in r:
            p.ruta = p.ruta or a[0]
            if EMU.search(p.ruta): p.origen = 'Emulador'
            p.titulo, p.nombre = limpiar(p.titulo) or p.id, limpiar(p.nombre)
            p.soporte = p.soporte or os.path.basename(os.path.dirname(p.ruta))
        return r

    @staticmethod
    def _b(p, n=-1):
        with open(p, 'rb') as f: return f.read(n)
    @staticmethod
    def _leer_texto(*r):
        try:
            with open(os.path.join(*r), encoding='utf8', errors='replace') as f: return limpiar(f.read(65536).replace('\n', '\x01') if r[-1] != 'account.dat' else f.read(65536).replace('\n', '|'))
        except OSError: return ''
    def _usuario_wiiu(self, ruta, uid):
        """(identificador, nombre) de un usuario de Wii U; el nombre es el de su Mii, si está la carpeta de cuentas."""
        m = re.match(r'(.*[\\/]usr[\\/]save)[\\/]', ruta); n = ''
        if m and (k := re.search(r'\|MiiName=([0-9a-fA-F]+)', '|' + self._leer_texto(m[1], 'system', 'act', uid, 'account.dat'))):
            try: n = limpiar(bytes.fromhex(k[1]).decode('utf-16-be', 'replace').split('\0')[0])
            except ValueError: pass
        return 'Wii U|' + uid, n or f'Usuario {int(uid, 16) & 0xff} de Wii U'
    @staticmethod
    def _tiempo(p, tabla, gid, dato):
        """Aplica el lector propio del juego, si lo hay. Un dato imprevisto deja la partida sin tiempo."""
        try: r = tabla[gid](dato) if gid in tabla else None
        except FaltaClave as x: p.anotar(str(x)); r = None
        except (KeyError, StopIteration, struct.error, IndexError, ValueError): r = None
        if r and 0 < r[0] < 36e6:
            p.con_tiempo(*r[:3])
            if len(r) > 3: p.veces = r[3]
        return p

    # ============================================================================ PlayStation 1 y 2
    def _ps1(self, nom, tit, bloque, soporte, borrada=False, ruta=''):
        m = RE_PS.match(nom); i = f'{m[1]}-{m[2]}' if m else ''
        p = Partida('PS1', i, T['ps'].get(i) or tit or nom, tit, soporte=soporte, huella=sha(nom.encode(), bloque), ruta=ruta)
        if borrada: p.anotar('Partida borrada, pero sigue en la tarjeta')
        return self._tiempo(p, G.PS1, i, bloque)

    def _hist(self, i, n, f, soporte, ruta):
        return Partida('PS1' if es_ps1(i) else 'PS2', i, T['ps'].get(i) or i, 'Historial de la consola', veces=n, registro=True, soporte=soporte, ruta=ruta,
                       ultima=f if f and f > F.E2000 else None, huella=sha(b'hist', i.encode(), str((n, f)).encode()),
                       nota='63 arranques es el máximo que anota la PS2' if n >= 63 else '')

    def _ps2(self, nom, fecha, fs, soporte, ruta):
        if 'DATA-SYSTEM' in nom:
            v = {}
            for k in ('history.old', 'history'):
                for i, n, f in F.historial_ps2(fs.get(k, b'')): v[i] = max(v.get(i, (0, F.E2000)), (n, f or F.E2000))
            return [self._hist(i, n, f, soporte, ruta) for i, (n, f) in v.items()]
        m = RE_PS.match(nom); i = f'{m[1]}-{m[2]}' if m else ''
        if not m or es_ps1(i): return []
        ic = fs.get('icon.sys', b''); tit = F.sjis(ic[192:260]) if ic[:4] == b'PS2D' else ''
        d = [v for k, v in sorted(fs.items()) if k != 'icon.sys']
        p = Partida('PS2', i, T['ps'].get(i) or tit or nom, tit or nom, ultima=fecha, soporte=soporte, huella=sha(nom.encode(), *d), ruta=ruta)
        return [self._tiempo(p, G.PS2, i, fs)]

    def historial(self, p):
        return self._ps2('BEDATA-SYSTEM', None, {'history': self._b(p)}, os.path.basename(os.path.dirname(os.path.dirname(p))), p)
    def ps2_carpeta(self, ruta, fs):
        d = {n: self._b(p) for n, (p, t, _) in fs.items() if t < 4e6 and not n.lower().endswith(('.ico', '.icn')) and 'onflicted copy' not in n}
        return self._ps2(os.path.basename(ruta), DIA(max(v[2] for v in fs.values())), d, os.path.basename(os.path.dirname(ruta)), ruta)
    def ps2_tarjeta(self, p):
        if self._b(p, 28) != F.TarjetaPS2.MAGIA: return []
        d = self._b(p); s = os.path.splitext(os.path.basename(p))[0]
        try: cs = F.abrir_ps2(d)
        except ValueError as x: self.errores.append((p, f'Tarjeta dañada ({x}): se busca solo el historial')); cs = []
        r = [q for c in cs for q in self._ps2(*c, s, p)]
        if not any(q.registro for q in r): r += [self._hist(*x, s, p) for x in F.tallar_historial(d)]
        return r
    def psu(self, p):
        n, f, fs = F.abrir_psu(self._b(p)); return self._ps2(n, f, fs, 'Partida suelta (.psu)', p)
    def psv(self, p):
        c, n, f, d = F.abrir_psv(self._b(p)); s = 'Tarjeta virtual de PS3 (.PSV)'
        return self._ps2(n, f, d, s, p) if c == 'PS2' else [self._ps1(n, F.sjis(d[4:68]), d, s, ruta=p)]
    def tarjeta128(self, p, mt):
        d = self._b(p); img = F.tarjeta_ps1(d); s = 'Memory Stick de PSP (.VMP)' if p.lower().endswith('.vmp') else os.path.splitext(os.path.basename(p))[0]
        if img:
            r = [self._ps1(n, t, b, s, x, p) for n, t, b, x in F.partidas_ps1(img)]
            if EMU.search(p) and len({q.id for q in r}) == 1:      # tarjeta de un solo juego: la fecha del fichero es la suya
                for q in r: q.ultima = DIA(mt)
            return r
        if d[255*512:255*512+16] == b'\x55'*16:
            return [Partida('Dreamcast', '', t or n, n, ultima=f, soporte=s, huella=sha(n.encode(), str(f).encode())) for n, f, t in F.vmu(d)]
    def playtime(self, p):
        ps2 = 'pcsx2' in p.lower(); r = []
        for l in self._b(p).decode('utf8', 'replace').splitlines():
            x = l.split()
            if len(x) >= 3 and x[1].isdigit() and x[2].isdigit():
                i = id_ps(x[0]); r.append(Partida('PS2' if ps2 else 'PS1', i, T['ps'].get(i) or i, 'Registro del emulador', ultima=DIA(int(x[2])) if int(x[2]) else None,
                    origen='Emulador', registro=True, soporte='PCSX2' if ps2 else 'DuckStation').con_tiempo(int(x[1]), G.C, 'Registro del emulador'))
        return r

    # ============================================================================ PS3 y PSP
    def sfo(self, ruta, mt):
        d = self._b(next(os.path.join(ruta, x) for x in os.listdir(ruta) if x.lower() == 'param.sfo')); o = F.leer_sfo(d)
        nom, cat = o.get('SAVEDATA_DIRECTORY') or os.path.basename(ruta), o.get('CATEGORY')
        if cat not in ('SD', 'MS') or not re.match(r'[A-Z]{4}\d{5}', nom) or nom[:4] in ('PPCD', 'NPIA', 'CUSA', 'PPSA'): return []
        ps3 = cat == 'SD'; i = f'{nom[:4]}-{nom[4:9]}'; tx = [o.get(k) for k in (('SUB_TITLE', 'DETAIL', 'TITLE') if ps3 else ('SAVEDATA_TITLE', 'SAVEDATA_DETAIL'))]
        c = 'PS3' if ps3 else 'PS1' if nom[0] == 'S' else 'PSP'; propio = limpiar(o.get('TITLE'))
        tit = (T['ps'] if c == 'PS1' else T['sfo']).get(i) or propio or i
        if i in ('BLES-01504', 'BLES-01195'): tit = propio            # recopilatorios: cada juego lleva su título
        p = Partida(c, i, tit, ' / '.join(x for x in map(limpiar, tx[:2]) if x)[:300], ultima=DIA(mt), huella=sha(nom.encode(), d),
                    soporte='Disco duro de PS3' if ps3 else 'Memory Stick de PSP')
        if ps3:                                                       # cuenta de PSN o, si no la hay, usuario local de la consola
            m = re.match(r'(.*[\\/]home[\\/](\d{8}))[\\/]', ruta); cta = limpiar(o.get('ACCOUNT_ID')); loc = self._leer_texto(m[1], 'localusername') if m else ''
            if cta.strip('0'): p.perfil, p.persona = 'PSN|' + cta, loc or 'PSN ' + cta
            elif m: p.perfil, p.persona = f'PS3|{m[2]}', loc or f'Usuario {int(m[2])} de PS3'
        r = c != 'PS1' and G.tiempo_texto('\n'.join(x for x in tx if x), nom)
        if r: p.con_tiempo(*r, 'Escrito por el juego en la partida')
        elif ps3:
            try: p.con_tiempo(*(G.tiempo_ps3(ruta, nom[:9]) or (0, '', '')))
            except FaltaClave as x: p.anotar(str(x))
        return [p]
    def _reg(self, c, i, tab, sop, seg, u, met):
        return Partida(c, i, T[tab].get(i, ''), 'Registro del emulador', ultima=u, origen='Emulador', soporte=sop, registro=True).con_tiempo(seg, G.C, met)
    def ppsspp(self, p):
        r = []
        for k, v in ini(self._b(p))('PlayTime').items():
            s, _, u = v.partition(','); u = int(u or 0); u = u/1e9 if u > 1e12 else u
            r.append(self._reg('PSP', f'{k[:4]}-{k[4:9]}', 'sfo', 'PPSSPP', int(s), DIA(u) if u else None, 'Registro de PPSSPP'))
        return r
    def rpcs3(self, p):
        g = ini(self._b(p)); t, u = g('Playtime'), g('LastPlayed')
        return [self._reg('PS3', f'{k[:4]}-{k[4:]}', 'sfo', 'RPCS3', int(t.get(k) or 0)//1000, dt.datetime.fromisoformat(u[k]) if u.get(k) else None, 'Registro de RPCS3')
                for k in {**t, **u} if re.match(r'[A-Z]{4}\d{5}$', k)]

    # ============================================================================ Xbox 360
    def stfs(self, p, tam):
        d = self._b(p, 0x1800)
        if d[:4] not in F.STFS: return []
        h = F.cabecera_stfs(d); base = os.path.basename(p).upper()
        for n, x in re.findall(r'([^/\\]+?) \[([0-9A-F]{16})\]', p): self.perfiles[x] = n     # carpetas «Nombre [ID]»
        if h['tipo'] == '00010000':                                   # perfil: lleva dentro la lista de juegos jugados
            per = base if re.match(r'^[0-9A-F]{16}$', base) else h['perfil']; n = next(iter(h['nombres']), '')
            if n: self.perfiles.setdefault(per, n)
            return self.gpd(p, F.abrir_stfs(self._b(p)).get('FFFE07D1.gpd', b''), per)
        if h['tipo'] != '00000001' or h['id'] in APPS360: return []
        sep = lambda x: re.sub(r'(?<=[^\d:.\s])(?=\d+:\d\d:\d\d)', ' ', x)      # «NIVEL12:34:56»
        ts = [(x, G.tiempo_texto(sep(x), h['id'])) for x in h['nombres']]; nom, r = next((z for z in ts if z[1]), ts[0] if ts else ('', None))
        q = Partida('Xbox 360', h['id'], h['titulo'], nom, soporte='Partida de Xbox 360', huella=sha(d), perfil='Xbox 360|' + h['perfil'])
        if h['id'] in G.X360 and tam < 5e7: self._tiempo(q, G.X360, h['id'], F.abrir_stfs(self._b(p)))
        if r and not q.tiempo: q.con_tiempo(*r, 'Escrito por el juego en el título de la partida')
        return [q]
    def gpd(self, p, d=None, per=''):
        per = per or os.path.basename(os.path.dirname(p)).upper(); d = self._b(p) if d is None else d
        return [Partida('Xbox 360', i, n, 'Registro del perfil', ultima=f, soporte='Perfil de Xbox 360', perfil='Xbox 360|' + per, registro=True, huella=sha(per.encode(), i.encode(), str(f).encode()))
                for i, n, f in F.juegos_gpd(d) if i not in APPS360]

    # ============================================================================ Nintendo
    def _gci(self, d, p, soporte):
        i, nom, f, tit, com = F.leer_gci(d)
        if not re.match(r'^[A-Z0-9]{6}$', i): raise ValueError('cabecera GCI no válida')
        q = Partida('GameCube', i[:4], por_id('gc', i) or tit or nom, ' · '.join(x for x in (tit, com, nom) if x), ultima=f, huella=sha(d), ruta=p, soporte=soporte)
        return self._tiempo(q, G.GC, i[:3], d)
    def gci(self, p): return [self._gci(self._b(p), p, 'Partida suelta (.gci)')]
    def gcs(self, p): return [self._gci(self._b(p)[0x110:], p, 'Partida suelta (.gcs)')]
    def gc_tarjeta(self, p): return [self._gci(g, p, os.path.splitext(os.path.basename(p))[0]) for g in F.abrir_raw_gc(self._b(p))]
    @staticmethod
    def _arbol(ruta):
        r = []
        for b, ds, fs in os.walk(ruta):
            ds[:] = [d for d in ds if d.lower() not in SALTAR]
            for n in fs:
                q = os.path.join(b, n)
                try: s = os.stat(q); r.append((q, s.st_size, s.st_mtime))
                except OSError: pass
        return r
    @staticmethod
    def _huella(ruta, fs): return sha(*(f'{os.path.relpath(p, ruta).lower()}{t}{int(m)//2}'.encode() for p, t, m in sorted(fs)))
    def wiiu(self, ruta, i, nom):
        fs = [x for x in self._arbol(ruta) if '/meta/' not in x[0].replace('\\', '/').lower()]
        if not fs or i == '10105700': return []                        # YouTube
        tit = T['wiiu'].get(i, '')
        if not tit:
            try:
                with open(os.path.join(ruta, 'meta', 'meta.xml'), encoding='utf8') as f: tit = re.search(r'<longname_(?:es|en)[^>]*>([^<]+)<', f.read())[1]
            except (OSError, TypeError): tit = nom.strip(' -_')
        de = lambda x: (m := re.search(r'[\\/](8000[0-9a-f]{4})[\\/]', x[0][len(ruta):], re.I)) and m[1].lower()
        us = sorted({de(x) for x in fs} - {None}); r = []
        for u in us or [None]:                                         # una partida por usuario; lo común cuenta para todos
            g = [x for x in fs if de(x) in (u, None)]; per, nom_u = self._usuario_wiiu(ruta, u) if u else ('', '')
            def leer(n): return max((self._b(p) for p, _, _ in g if os.path.basename(p) == n), key=len, default=None)
            q = Partida('Wii U', '00050000' + i, tit, ultima=DIA(max(x[2] for x in g)), huella=self._huella(ruta, g), soporte='Copia de partidas de Wii U', ruta=ruta, perfil=per, persona=nom_u)
            r.append(self._tiempo(q, G.WIIU, i, leer))
        return r
    def playstats(self, p):
        s = 'Cemu' if EMU.search(p) else 'Registro de la Wii U'; m = re.search(r'[\\/](8000[0-9a-f]{4})[\\/]', p, re.I); per, nom = self._usuario_wiiu(p, m[1].lower()) if m else ('', '')
        return [Partida('Wii U', i, T['wiiu'].get(i[8:], ''), 'Registro de actividad', veces=a or None, ultima=u, registro=True, soporte=s, perfil=per, persona=nom, nota='' if m else 'Menos de un minuto')
                .con_tiempo(m*60, G.C, 'Registro de actividad, en minutos') for i, m, a, u in F.playstats(self._b(p)) if i.startswith('00050000')]
    def n3ds(self, ruta, i, nom):
        fs = [x for x in self._arbol(ruta) if not re.search(r'[/\\]content[/\\]|\.(?:tmd|app)$|metadata$', x[0], re.I)]
        if not fs: return []
        base = dict(consola='Nintendo 3DS', id=i, titulo=T['n3ds'].get(i) or nom, ruta=ruta, soporte='Copia de partidas de 3DS', ultima=DIA(max(x[2] for x in fs))); r = []
        if i in G.N3DS:
            rx, fn = G.N3DS[i]
            for p, t, _ in fs:
                if (k := rx.search(p)) and t > 0x20: b = self._b(p); r.append(Partida(**base, nombre=f'Perfil {k[1]}', huella=sha(b)).con_tiempo(*fn(b)))
        return r or [Partida(**base, huella=self._huella(ruta, fs))]
    def pld(self, p):
        return [Partida('Nintendo 3DS', i[-7:-2], T['n3ds'].get(i[-7:-2], ''), 'Registro de actividad', veces=a or None, ultima=u, registro=True, soporte='Registro de la 3DS')
                .con_tiempo(s, G.C, 'Registro de actividad de la consola') for i, s, a, u in F.pld(self._b(p)) if i.startswith('00040000')]
    def citra(self, p):
        d = self._b(p); v = [(f'{i:016X}', s) for i, s in struct.iter_unpack('<QQ', d[:len(d)//16*16])]
        return [self._reg('Nintendo 3DS', i[-7:-2], 'n3ds', 'Citra / Azahar', s, None, 'Registro del emulador') for i, s in v if i.startswith('00040000')]
    def wii(self, ruta, h):
        i = bytes.fromhex(h).decode('latin1'); fs = [x for x in self._arbol(ruta) if '/data/' in x[0].replace('\\', '/')]
        if not fs or not i.isalnum(): return []
        try: b = self._b(os.path.join(ruta, 'data', 'banner.bin'), 0xA0)
        except OSError: b = b''
        tit, sub = (F.u16be(b[0x20:0x60]), F.u16be(b[0x60:0xA0])) if b[:4] == b'WIBN' else ('', '')
        return [Partida('Wii', i, por_id('wii', i) or tit, f'{tit} {sub}', ultima=DIA(max(x[2] for x in fs)), huella=self._huella(ruta, fs), soporte='Memoria de Wii', ruta=ruta)]
    def dolphin(self, p):
        r = []
        for i, v in re.findall(r'^(\w{4,6})\s*=\s*(0x[0-9a-fA-F]+|\d+)', self._b(p).decode('utf8', 'replace'), re.M):
            q = self._reg('GameCube' if i[0] in 'GDP' else 'Wii', i[:4], 'gc', 'Dolphin', int(v, 0)//1000, None, 'Registro de Dolphin')
            q.titulo = por_id('gc' if q.consola == 'GameCube' else 'wii', i); r.append(q)
        return r
    def nds(self, p, mt):
        d = self._b(p); d = d[:-122] if b'|-DESMUME SAVE-|' in d[-32:] else d
        if not d.strip(b'\xff').strip(b'\0'): return []
        n = re.sub(r'^\d{4}\s*-\s*|\s*[\(\[][^\)\]]*[\)\]]', '', os.path.splitext(os.path.basename(p))[0]).replace('_', ' ')
        return [Partida('Nintendo DS', '', n, os.path.basename(p), ultima=DIA(mt), huella=sha(d), soporte='Partida suelta (.sav)')]

    # ============================================================================ RetroArch
    def retroarch(self, p):
        j = json.loads(self._b(p)); h, m, s = map(int, j.get('runtime', '0:0:0').split(':')); nuc = os.path.basename(os.path.dirname(p))
        c = next((c for rx, c in NUCLEOS if re.search(rx, nuc, re.I)), 'Otras (RetroArch)')
        try: u = dt.datetime.fromisoformat(j['last_played'])
        except (KeyError, ValueError): u = None
        n = re.sub(r'\s*\((?!Dis[ck])[^)]*\)|\s*\[[^]]*\]', '', os.path.splitext(os.path.basename(p))[0])
        return [Partida(c, '', n, 'Registro del emulador', ultima=u, origen='Emulador', soporte=f'RetroArch ({nuc})', registro=True).con_tiempo(h*3600 + m*60 + s, G.C, 'Registro de RetroArch')]

    # ============================================================================ remate: copias, títulos y fechas
    def _rematar(self, ps):
        u = {}
        for p in ps:
            k = (p.consola, p.id, p.huella) if p.huella else (p.consola, p.id, p.soporte, p.titulo, p.perfil); a = u.get(k)
            if a is None: u[k] = p; continue
            if not p.huella:                                           # mismo registro en dos sitios: vale el mayor
                a.con_tiempo(p.tiempo, p.fiabilidad, p.metodo); a.ultima = max(filter(None, (a.ultima, p.ultima)), default=None)
            else:                                                      # partida idéntica: se queda la de consola y la fecha más antigua
                f = min(filter(None, (a.ultima, p.ultima)), default=None)
                if a.origen == 'Emulador' and p.origen == 'Consola': p.copias, a.copias = a.copias, []; u[k], a, p = p, p, a
                a.ultima = f
            if p.ruta != a.ruta: a.copias.append(p.ruta)
        ps = list(u.values()); tit = defaultdict(dict)
        for p in ps:
            if p.id and p.titulo and p.titulo != p.id: tit[p.consola].setdefault(p.id, p.titulo)
        varios = defaultdict(set)                                      # en estas consolas cada ranura puede llevar su propio texto: un solo título por ID
        for p in ps:
            if p.consola in ('PS1', 'PS2', 'GameCube') and p.id and p.titulo not in ('', p.id): varios[p.consola, p.id].add(p.titulo)
        for (c, i), v in varios.items(): tit[c][i] = min(v, key=lambda x: (bool(RE_PS.match(x)), len(x), x))
        for p in ps:
            if not p.titulo or p.titulo == p.id: p.titulo = tit[p.consola].get(p.id) or T['ps'].get(p.id) or p.id or 'Sin título'
            elif p.id and p.consola in ('Xbox 360', 'PS1', 'PS2', 'GameCube'): p.titulo = tit[p.consola][p.id]
            if p.consola == 'Xbox 360': x = p.perfil[9:]; p.persona = self.perfiles.get(x) or 'Xbox ' + x
        limite = dt.datetime.now() + dt.timedelta(days=1); g = defaultdict(list)
        for p in ps:
            if p.ultima and not dt.datetime(1995, 1, 1) < p.ultima < limite: p.ultima = None
            if p.ultima and not p.registro: g[p.consola].append(p)
        for v in g.values():                                           # muchos juegos guardados en pocos minutos: es una copia
            v.sort(key=lambda p: p.ultima); i = 0
            for j in range(len(v)):
                while v[j].ultima - v[i].ultima > dt.timedelta(minutes=10): i += 1
                if len({normal(p.titulo) for p in v[i:j+1]}) >= 5:
                    for p in v[i:j+1]:
                        p.fecha_fiable = False
            dias = defaultdict(list)                                    # si casi todo el día es copia, el resto de ese día también
            for p in v: dias[p.ultima.date()].append(p)
            for w in dias.values():
                if sum(not p.fecha_fiable for p in w) >= max(5, len(w)*.6):
                    for p in w: p.fecha_fiable = False
            for p in v:
                if not p.fecha_fiable: p.anotar('Fecha de una copia en bloque, no de juego')
        return ps
