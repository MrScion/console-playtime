"""Reads parts of PS3 saves encrypted by the console (PARAM.PFD), offline and without external libraries.

Encryption works on independent 16-byte blocks, so only the ones needed are decrypted.
No keys are included: they come from keys\\ps3.json (see userfiles.py). Without them, only already decrypted copies are read.
Structure known thanks to Apollo Save Tool, by bucanero: https://github.com/bucanero/apollo-ps3
"""
import os, struct
from .userfiles import key

# --- AES-128, just enough for single blocks --------------------------------------------------------
def _tables():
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
S, INV = _tables()
def _mul(a, b):
    r = 0
    while b:
        if b & 1: r ^= a
        a = a << 1 ^ (0x11B if a & 0x80 else 0); b >>= 1
    return r
M = {k: [_mul(x, k) for x in range(256)] for k in (2, 3, 9, 11, 13, 14)}

class AES:
    def __init__(self, key):
        w = [list(key[i:i+4]) for i in range(0, 16, 4)]; rc = 1
        for i in range(4, 44):
            t = w[i-1]
            if i % 4 == 0: t = [S[x] for x in t[1:] + t[:1]]; t[0] ^= rc; rc = _mul(rc, 2)
            w.append([a ^ b for a, b in zip(w[i-4], t)])
        self.k = [sum(w[i:i+4], []) for i in range(0, 44, 4)]
    def encrypt(self, b):
        s = [x ^ y for x, y in zip(b, self.k[0])]; a, c = M[2], M[3]
        for r in range(1, 11):
            s = [S[s[(i + 4*(i % 4)) % 16]] for i in range(16)]
            if r < 10: s = [a[s[j]] ^ c[s[j-i+(i+1) % 4]] ^ s[j-i+(i+2) % 4] ^ s[j-i+(i+3) % 4] for j in range(16) for i in (j % 4,)]
            s = [x ^ y for x, y in zip(s, self.k[r])]
        return bytes(s)
    def decrypt(self, b):
        s = [x ^ y for x, y in zip(b, self.k[10])]; e, o, d, n = M[14], M[11], M[13], M[9]
        for r in range(9, -1, -1):
            s = [INV[s[(i - 4*(i % 4)) % 16]] ^ k for i, k in enumerate(self.k[r])]
            if r: s = [e[s[j]] ^ o[s[j-i+(i+1) % 4]] ^ d[s[j-i+(i+2) % 4]] ^ n[s[j-i+(i+3) % 4]] for j in range(16) for i in (j % 4,)]
        return bytes(s)
_xor = lambda a, b: bytes(x ^ y for x, y in zip(a, b))

# --- PARAM.PFD -----------------------------------------------------------------------------------
def pfd_keys(d):
    """{FILE: 64-byte encrypted key}"""
    if len(d) < 120 or d[:8] != b'\0\0\0\0PFDB': return {}
    cap, res = struct.unpack_from('>QQ', d, 96); r = {}
    for i in range(min(res, 114)):
        e = d[120 + cap*8 + i*272:][:272]
        if len(e) == 272 and (n := e[8:73].split(b'\0')[0]): r[n.decode('latin1').upper()] = e[80:144]
    return r
def _expand_key(file_id):
    fixed, it = {int(k): v for k, v in key('ps3')['filler'].items()}, iter(file_id)
    return bytes(fixed[i] if i in fixed else next(it) for i in range(16))

class SaveFile:
    """A file of a save: read(position, n) returns the bytes already decrypted (or as they are, when there is no key)."""
    def __init__(self, path, pfd_key=None, file_id=None):
        self.path, self.size = path, os.path.getsize(path); self.aes = None
        if pfd_key and file_id: self.aes = AES(_xor(AES(bytes.fromhex(key('ps3')['system_key'])).decrypt(pfd_key[:16]), _expand_key(file_id)))
    def read(self, o, n):
        a = o//16*16; b = min(-(-(o + n)//16)*16, -(-self.size//16)*16)
        with open(self.path, 'rb') as f: f.seek(a); d = f.read(max(b - a, 0))
        if self.aes:
            d = d.ljust(-(-len(d)//16)*16, b'\0')
            d = b''.join(_xor(self.aes.decrypt(d[i:i+16]), self.aes.encrypt(struct.pack('>QQ', (a + i)//16, 0))) for i in range(0, len(d), 16))
        return d[o-a:o-a+n]
    def b32(self, o): return struct.unpack('>I', self.read(o, 4))[0]
    def f32(self, o): return struct.unpack('>f', self.read(o, 4))[0]
