"""Dónde guarda cada juego su tiempo.

Para añadir uno: una función (datos → (segundos, fiabilidad, método)) y su línea en la tabla de la consola.
"""
import os, re, struct, zlib
from .complementos import CLAVES, FaltaClave, clave
from .formatos import bloque_melee
from .ps3 import Fichero, claves_pfd
C, M, P, D = 'Confirmado', 'Muy probable', 'Probable', 'Dudoso'
u32 = lambda d, o: struct.unpack_from('<I', d, o)[0]
b32 = lambda d, o: struct.unpack_from('>I', d, o)[0]

# --- texto libre (PS3, PSP, títulos de Xbox 360) -------------------------------------------------
_FECHA = r'\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}'
_RELOJ = r'\d{1,2}:\d{2}(?::\d{2})?(?:\s*[ap]\.?m\.?)?'
_ETIQ = r'(?:tiempo|jugado|time|played|temps|jou[ée]|zeit|tempo|giocato|jogado|horas?|プレイ)'
_VUELTA = re.compile(r'fantasma|ghost|vuelta|\blap\b|contrarreloj|time ?trial|r[ée]cord|best time|mejor tiempo', re.I)
# juegos en los que se ha comprobado que el texto son horas:minutos
_HM = {'BLES00373', 'BLES01889', 'BLES01555', 'ULES01441', 'UCES01225', 'BCES00065', 'BCES00757', 'BCES01175', '565507FA'}

def tiempo_texto(t, gid=''):
    """(segundos, fiabilidad) del tiempo escrito en un texto, o None. Descarta fechas, relojes y tiempos de vuelta."""
    if not t or _VUELTA.search(t): return None
    gid = gid[:9]; t = t.replace('：', ':')
    t = re.sub(rf'{_FECHA}[\s,;-]*{_RELOJ}|{_RELOJ}[\s,;-]+{_FECHA}(?!\d)(?<!\d\d:\d\d:\d\d)' if not re.search(r'\d:\d\d:\d\d\s', t) else rf'{_FECHA}[\s,;-]+{_RELOJ}', ' ', t, flags=re.I)
    if gid == 'BLES01504' and (m := re.search(r'Hora:\s*(\d+):([0-5]\d)(?!:)', t)): return int(m[1])*60 + int(m[2]), C   # Silent Hill 2 HD
    hms = lambda m: int(m[1])*3600 + int(m[2])*60 + int(m[3])
    if m := re.search(r"(\d+):([0-5]\d)'([0-5]\d)", t): return hms(m), C
    if m := re.search(rf'{_ETIQ}\D{{0,40}}?(\d{{1,4}})[:.]([0-5]\d)[:.]([0-5]\d)(?!\d)', t, re.I | re.S): return hms(m), C
    if m := re.search(r'(?<![\d:.])(\d{1,4}):([0-5]\d):([0-5]\d)(?![\d:])', t): return hms(m), C if gid else M
    h = r'(\d{1,4})\s*(?:horas?|hours?|hrs?|heures?|stunden|std|ore|ora|h)\b\.?'; mi = r'(\d{1,2})\s*(?:minut\w*|min|m)\b'
    if m := re.search(rf'{h}(?:\s*(?:y|and|et|und|e|,)?\s*{mi})?', t, re.I): return int(m[1])*3600 + int(m[2] or 0)*60, C
    if re.search(_ETIQ, t, re.I) and (m := re.search(mi, t, re.I)): return int(m[1])*60, C
    if m := re.search(rf'{_ETIQ}[^\d\n]{{0,25}}(\d{{1,4}}):([0-5]\d)(?![:\d])', t, re.I): return int(m[1])*3600 + int(m[2])*60, C if gid in _HM else P
    if gid in _HM and (m := re.search(r'(?<![\d:])(\d{1,4}):([0-5]\d)(?![\d:])', t)): return int(m[1])*3600 + int(m[2])*60, C
    return None

# --- PS1: ID → bloque de la partida --------------------------------------------------------------
def _silent_hill(b):
    v = [(u32(b, o + 0x250) + ((b[o + 0x25C] >> 1 & 3) << 32))/4096 for o in range(0x380, len(b) - 0x27F, 0x280)]
    return max(v, default=0), C, 'Coma fija 20.12 en cada ranura (+0x250)'
def _tekken(o):
    def f(b):
        t = clave('tekken'); m, n = t['multiplicador'], t['suma']; c = b[0x200:0x400]; x = bytes((c[i] - (c[i-1]*m + n if i else 0)) & 255 for i in range(len(c)))
        return u32(x, o)/50, M, 'Fotogramas a 50 Hz en el bloque ofuscado de 0x200'
    return f
PS1 = {
    'SLES-01514': _silent_hill, 'SLUS-00707': _silent_hill, 'SLPM-86192': _silent_hill,
    'SCES-00255': _tekken(9), 'SCES-01237': _tekken(0x11),
    'SLES-03336': lambda b: (u32(b, 0x384)/25, P, 'Fotogramas en 0x384, suponiendo 25 por segundo'),
    'SCES-01420': lambda b: (u32(b, 0x128)/50, D, 'Contador en 0x128, suponiendo 50 Hz'),
}

# --- PS2: ID → {fichero: bytes} ------------------------------------------------------------------
def _ppal(fs): return next(v for k, v in fs.items() if re.match(r'B[A-Z]S[CL]', k))
def _hms(d, o):
    h, m, s = struct.unpack_from('<3I', d, o)
    return h*3600 + m*60 + s if m < 60 and s < 60 and h < 1000 else 0
def _jak(fs):
    v = [struct.unpack_from('<Q', d, 0x490)[0]/300 for k, d in fs.items() if k.startswith('bank') and d[0x49e:0x4a0] == b'\x67\0']
    return max(v, default=0), P, 'Etiqueta 103 de bank*.bin, en 1/300 s'
def _gow2(f):
    d = _ppal(f); return max(u32(d, o) for o in range(8, 0xA0, 16)), M, 'Segundos de cada ranura en el índice'
def _ratchet(f):
    return max((u32(d, 0x3C)/50 for k, d in f.items() if re.match(r'save\d', k)), default=0), D, 'Contador 3 de save*.bin, suponiendo 50 Hz'
PS2 = {
    'SCES-54206': _gow2, 'SCES-50916': _ratchet,
    'SCES-53326': lambda f: (u32(_ppal(f), 0x28)/50, D, 'Contador en 0x28, suponiendo 50 Hz') if _ppal(f)[:6] == b'MCSTAT' else None,
    'SCES-50971': lambda f: (u32(f['system.bin'], 0x10)/50, C, 'Fotogramas a 50 Hz en system.bin 0x10'),
    'SCES-50494': lambda f: (u32(_ppal(f), 0x10), C, 'Segundos en 0x10'),
    'SLES-53825': lambda f: (_hms(_ppal(f), 0), P, 'Horas, minutos y segundos en la cabecera'),
    'SLES-52868': lambda f: (u32(_ppal(f), 0x418)/50, P, 'Fotogramas en 0x418, suponiendo 50 Hz'),
    'SLES-50247': lambda f: (u32(_ppal(f), 0x98)/50, P, 'Fotogramas en 0x98, suponiendo 50 Hz'),
    'SCES-50361': _jak,
    'SLES-50821': lambda f: (max(_hms(d, 0x1C) for k, d in f.items() if 'zero' in k), P, 'Horas, minutos y segundos en 0x1C'),
    'SLES-52384': lambda f: (_hms(_ppal(f), 0x3C), D, 'Horas, minutos y segundos en 0x3C'),
    'SLES-55147': lambda f: (struct.unpack_from('<f', _ppal(f), 0x2C)[0], D, 'Decimal en 0x2C, suponiendo segundos'),
}

# --- GameCube: 3 primeras letras del ID → .gci completo (con su cabecera de 0x40) -------------------
def _melee(d):
    m = bloque_melee(d)
    return b32(m, 0x20C), C, 'Segundos con el juego encendido, menús incluidos', b32(m, 0x208)
def _sc2(d):
    """Soulcalibur II europeo: bloque ofuscado con una clave de 16 bits; el tiempo va tras la tabla de personajes."""
    if d[3:4] != b'P': return None
    k0 = clave('soulcalibur2')['clave']; b = bytearray(d[0x4040:0x6040]); k = b[0x1FF6] | b[0x1FF7] << 8; x = ((k >> 3) | (k & 7) << 13) ^ k0
    for i in range(0x1FF6): b[i] ^= x & 255; x = ((x >> 1 | (x & 1) << 15)*5 + 1) & 0xFFFF
    return (b32(b, 0x173B), C, 'Segundos en el bloque ofuscado (0x173B)') if b[0x1738:0x173B] == b'\x27\x07\x41' else None
def _cvx(d): return max(b32(d, o)/60 for o in range(0x2864, min(len(d) - 4, 0x2864 + 0x838*10), 0x838)), P, 'Contador de cada ranura (0x2864), suponiendo 60 por segundo'
GC = {
    'GL8': lambda d: (b32(d, 0x209C), M, 'Segundos en 0x205C'),
    'GBZ': lambda d: (b32(d, 0x16B4)/60, C, 'Fotogramas a 60 Hz en 0x1674') if d[3:4] == b'P' else None,
    'GCD': _cvx, 'GRS': _sc2,
    'GAL': _melee,
    'GSN': lambda d: (b32(d, 0x28A8)/60, C, 'Fotogramas a 60 Hz en 0x2868'),
    'GPV': lambda d: (b32(d, 0x12058)*60, P, 'Minutos en 0x12018'),
    'G4B': lambda d: (b32(d, 0x2088), M, 'Segundos en 0x2048') if b'data' in d[8:40] else None,
}

# --- Xbox 360: ID → {fichero: bytes} -------------------------------------------------------------
def _chrome(fs):
    """Dead Island y Call of Juarez: milisegundos (u64) justo antes de la fecha."""
    v = []
    for d in fs.values():
        try: x = zlib.decompressobj(31).decompress(d, 4096)
        except zlib.error: continue
        if m := re.search(rb'\0\0\0\0(....)\x07[\xd9-\xe4]\0[\x01-\x0c]\0[\x01-\x1f]\0', x, re.S): v.append(int.from_bytes(m[1], 'big')/1000)
    return max(v, default=0), M, 'Milisegundos junto a la fecha de la partida'
def _tr2013(fs): return max((b32(v, 0x12) for k, v in fs.items() if k.startswith('savegame')), default=0), M, 'Segundos en 0x12'
def _banjo(fs): return sum(struct.unpack_from('>11H', fs['savegame.dat'], 0x22A)), M, 'Suma de los segundos por mundo'
def _darkness(fs):
    m = re.search(rb'STATS_GLOBAL_PLAYTIME {3}(.{4})', fs['_profile'], re.S)
    return (u32(m[1], 0)/20, D, 'STATS_GLOBAL_PLAYTIME, suponiendo 20 por segundo') if m else None
def _sc2hd(fs):
    d = fs['APP-DATA.BIN']; return (b32(d, 0x1853), P, 'Segundos en 0x1853, como en la versión de GameCube') if d[0x1850:0x1853] == b'\x28\x07\x41' else None
X360 = {'545407EE': _darkness, '58411411': _sc2hd, '4B4D07DF': _chrome, '584112B0': _chrome, '53510802': _tr2013, '58410954': _banjo}

# --- Wii U: 8 últimas cifras del ID → función que lee un fichero por su nombre (None si falta) -------
def _em2(leer):
    v = []
    for n in ('Save_A.dat', 'Save_B.dat'):
        d = leer(n)
        if d and (i := d.find(b'PlayTime')) > 0: v.append(b32(d, i + 12))
    return max(v, default=0), M, 'Campo PlayTime, en segundos'
def _tphd(leer):
    ds = [d for d in map(leer, ('ZTP00.dat', 'ZTP01.dat', 'ZTP02.dat')) if d and len(d) >= 0x1B0]
    return max((struct.unpack_from('>Q', d, 0x1A8)[0]/62156250 for d in ds), default=0), M, 'Ticks de Wii U en 0x1A8'
def _bayo(leer):
    ds = [d for d in map(leer, ('data00', 'data01', 'data02')) if d and len(d) >= 0x28]
    return max((b32(d, 0x24)/60 for d in ds), default=0), P, 'Fotogramas a 60 Hz en 0x24'
def _bayo2(leer):
    d = leer('save0000.sav')
    return (struct.unpack_from('>f', d, 0x54)[0]/60 if d else 0), D, 'Decimal en 0x54, suponiendo fotogramas a 60'
WIIU = {'1011B000': _em2, '1019E600': _tphd, '1019E500': _tphd, '10157F00': _bayo, '10172700': _bayo2}

# --- 3DS: ID único → (fichero de cada perfil, lector) --------------------------------------------
N3DS = {'00765': (re.compile(r'profile(\d)\.sav$', re.I), lambda d: (u32(d, 0x12), C, 'Segundos en 0x12'))}

# --- PS3: partidas cifradas por la consola. Cada lector recibe un ps3.Fichero ----------------------
def _ranuras(z, o, paso, n): return max(v if (v := z.b32(o + i*paso)) < 0xFFFFFFFF else 0 for i in range(n) if o + i*paso + 4 <= z.tam)
def _tru(z): return z.b32(0x1A0), M, 'Segundos en 0x1A0 de SYS-DATA'
def _gow1(z): return (max(z.f32(8 + 16*i) for i in range(4)), M, 'Segundos (decimal) en MASTER.BIN') if z.leer(4, 4) == b'\xca\xfe\xba\xd1' else None
def _re4(z): return _ranuras(z, 0x3C8, 0xCD10, 22), C, 'Segundos de cada ranura en 0x3C8'
def _okami(z): return _ranuras(z, 0xD8, 0x17280, 30)/60, M, 'Contador de cada ranura en 0xD8, 60 por segundo'
def _cvx3(z): return _ranuras(z, 0x82C, 0x838, 15)/60, P, 'Contador de cada ranura (0x82C), suponiendo 60 por segundo'
def _nauts(z):
    m = re.search(rb'IST_TOTAL_TIME_PLAYED[ =]+(\d{1,8})', z.leer(0, min(z.tam, 0x8000))); return (int(m[1]), M, 'Campo IST_TOTAL_TIME_PLAYED') if m else None
def _ico(z):
    if z.leer(0, 6) == b'MCSTAT': return z.b32(0x28)/60, D, 'Contador en 0x28, suponiendo 60 por segundo'      # Shadow of the Colossus
    return (_ranuras(z, 8, 0x14, 5)/300, P, 'Contador de cada ranura en MASTER.BIN, suponiendo 1/300 s') if z.leer(0, 2) == b'\0\0' else None
# IDs de todas las ediciones → fichero y lector
PS3 = {i: x for ids, *x in (
    ('BLUS30224 NPUB30370 BLES00409 NPEB00366 BLJS10044 BLKS20097 BLJS10087', 'SYS-DATA', _tru),
    ('BCUS98229 BCES00791 BCES00800 BLJM60200 BCAS20102 BCJS37002', 'MASTER.BIN', _gow1),
    ('NPUB30312 NPEB00342 NPJB00084', 'DATA.BIN', _re4),
    ('NPUB30720 NPEB00900 NPJB00195 BLJM60467 BLAS50523', 'OKAMI', _okami),
    ('NPUB30467 NPEB00553 NPJB00135 NPJD00001', 'DATA0.DAT', _cvx3),
    ('NPUB30577 NPEB00670', 'SAVEFILE', _nauts),
    ('BCUS98259 BCUS90190 BCES01097 BCES01115 BCAS20150', 'MASTER.BIN', _ico),
) for i in ids.split()}
def tiempo_ps3(ruta, gid):
    """Tiempo guardado dentro de una partida de PS3: prueba a descifrarla y, si no cuadra, la lee como copia ya descifrada."""
    if gid not in PS3: return None
    nom, fn = PS3[gid]; sfid = CLAVES.get('ps3', {}).get('juegos', {}).get(gid, ''); fs = {x.upper(): os.path.join(ruta, x) for x in os.listdir(ruta)}
    if nom not in fs: return None
    pfd = b''
    if 'PARAM.PFD' in fs:
        with open(fs['PARAM.PFD'], 'rb') as f: pfd = f.read()
    for k in dict.fromkeys((claves_pfd(pfd).get(nom), None)):
        try: r = fn(Fichero(fs[nom], k, bytes.fromhex(sfid)))
        except (struct.error, ValueError, KeyError): r = None
        if r and 0 < r[0] < 3.6e6: return r
    if not sfid and nom in claves_pfd(pfd): raise FaltaClave(f'la clave de {gid} en keys\\ps3.json')
    return None
