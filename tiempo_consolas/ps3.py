"""Lee trozos de partidas de PS3 cifradas por la consola (PARAM.PFD), sin red ni bibliotecas externas.

El cifrado es por bloques independientes de 16 bytes, así que solo se descifran los que hacen falta.
Las claves no van en el programa: salen de claves.json (ver complementos.py). Sin ellas solo se leen copias ya descifradas.
Estructura conocida gracias a Apollo Save Tool, de bucanero: https://github.com/bucanero/apollo-ps3
"""
import os, struct
from .complementos import CLAVES

# --- AES-128, lo justo para bloques sueltos --------------------------------------------------------
def _tablas():
    p = q = 1; s = [0]*256
    while True:
        p ^= (p << 1) ^ (0x11B if p & 0x80 else 0)
        q ^= q << 1; q ^= q << 2; q ^= q << 4; q &= 255
        if q & 0x80: q ^= 9
        x = q ^ (q << 1 | q >> 7) ^ (q << 2 | q >> 6) ^ (q << 3 | q >> 5) ^ (q << 4 | q >> 4)
        s[p] = (x ^ 0x63) & 255
        if p == 1: break
    s[0] = 0x63; inv = [0]*256
    for i, v in enumerate(s): inv[v] = i
    return s, inv
S, INV = _tablas()
def _mul(a, b):
    r = 0
    while b:
        if b & 1: r ^= a
        a = a << 1 ^ (0x11B if a & 0x80 else 0); b >>= 1
    return r
M = {k: [_mul(x, k) for x in range(256)] for k in (2, 3, 9, 11, 13, 14)}

class AES:
    def __init__(self, clave):
        w = [list(clave[i:i+4]) for i in range(0, 16, 4)]; rc = 1
        for i in range(4, 44):
            t = w[i-1]
            if i % 4 == 0: t = [S[x] for x in t[1:] + t[:1]]; t[0] ^= rc; rc = _mul(rc, 2)
            w.append([a ^ b for a, b in zip(w[i-4], t)])
        self.k = [sum(w[i:i+4], []) for i in range(0, 44, 4)]
    def cifrar(self, b):
        s = [x ^ y for x, y in zip(b, self.k[0])]; a, c = M[2], M[3]
        for r in range(1, 11):
            s = [S[s[(i + 4*(i % 4)) % 16]] for i in range(16)]
            if r < 10: s = [a[s[j]] ^ c[s[j-i+(i+1) % 4]] ^ s[j-i+(i+2) % 4] ^ s[j-i+(i+3) % 4] for j in range(16) for i in (j % 4,)]
            s = [x ^ y for x, y in zip(s, self.k[r])]
        return bytes(s)
    def descifrar(self, b):
        s = [x ^ y for x, y in zip(b, self.k[10])]; e, o, d, n = M[14], M[11], M[13], M[9]
        for r in range(9, -1, -1):
            s = [INV[s[(i - 4*(i % 4)) % 16]] ^ k for i, k in enumerate(self.k[r])]
            if r: s = [e[s[j]] ^ o[s[j-i+(i+1) % 4]] ^ d[s[j-i+(i+2) % 4]] ^ n[s[j-i+(i+3) % 4]] for j in range(16) for i in (j % 4,)]
        return bytes(s)
_xor = lambda a, b: bytes(x ^ y for x, y in zip(a, b))

# --- PARAM.PFD -----------------------------------------------------------------------------------
def claves_pfd(d):
    """{FICHERO: clave cifrada de 64 bytes}"""
    if len(d) < 120 or d[:8] != b'\0\0\0\0PFDB': return {}
    cap, res = struct.unpack_from('>QQ', d, 96); r = {}
    for i in range(min(res, 114)):
        e = d[120 + cap*8 + i*272:][:272]
        if len(e) == 272 and (n := e[8:73].split(b'\0')[0]): r[n.decode('latin1').upper()] = e[80:144]
    return r
def _clave(sfid):
    fijos, it = {int(k): v for k, v in CLAVES['ps3']['relleno'].items()}, iter(sfid)
    return bytes(fijos[i] if i in fijos else next(it) for i in range(16))

class Fichero:
    """Fichero de una partida: leer(posición, n) devuelve los bytes ya descifrados (o tal cual, si claro=True)."""
    def __init__(self, ruta, clave_pfd=None, sfid=None):
        self.ruta, self.tam = ruta, os.path.getsize(ruta); self.aes = None
        if clave_pfd and sfid: self.aes = AES(_xor(AES(bytes.fromhex(CLAVES['ps3']['sistema'])).descifrar(clave_pfd[:16]), _clave(sfid)))
    def leer(self, o, n):
        a = o//16*16; b = min(-(-(o + n)//16)*16, -(-self.tam//16)*16)
        with open(self.ruta, 'rb') as f: f.seek(a); d = f.read(max(b - a, 0))
        if self.aes:
            d = d.ljust(-(-len(d)//16)*16, b'\0')
            d = b''.join(_xor(self.aes.descifrar(d[i:i+16]), self.aes.cifrar(struct.pack('>QQ', (a + i)//16, 0))) for i in range(0, len(d), 16))
        return d[o-a:o-a+n]
    def b32(self, o): return struct.unpack('>I', self.leer(o, 4))[0]
    def f32(self, o): return struct.unpack('>f', self.leer(o, 4))[0]
