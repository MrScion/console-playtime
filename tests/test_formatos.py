"""Pruebas con datos fabricados: no necesitan partidas reales. python -X utf8 -m unittest discover tests"""
import datetime as dt, os, struct, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['TIEMPO_CONSOLAS_CARPETA'] = os.path.join(tempfile.gettempdir(), 'tiempo_consolas_sin_nada')      # nada del equipo donde se ejecuta
from tiempo_consolas import complementos as K, formatos as F, juegos as G, ps3 as P3
from tiempo_consolas.escaner import Escaner, es_ps1
from tiempo_consolas.exportar import exportar
from tiempo_consolas.modelo import Partida, agrupar

# Claves inventadas: solo sirven para las partidas fabricadas aquí
CLAVES = {'ps3': {'sistema': 'aa'*16, 'relleno': {'1': 1, '2': 2, '5': 3, '8': 4}, 'juegos': {'BLES00409': 'bb'*16}}, 'soulcalibur2': {'clave': 0x1357}, 'tekken': {'multiplicador': 3, 'suma': 7},
          'melee': {'permutaciones': [[0, 1, 2, 3, 4, 5, 6, 7], [7, 6, 5, 4, 3, 2, 1, 0]], 'xor': [1, 2, 3]}}

def sfo(**k):
    ks = b''; vs = b''; idx = b''
    for n, v in sorted(k.items()):
        b = v.encode() + b'\0'; idx += struct.pack('<HHIII', len(ks), 0x0204, len(b), len(b), len(vs)); ks += n.encode() + b'\0'; vs += b
    o = 20 + len(idx); return b'\0PSF' + struct.pack('<IIII', 0x101, o, o + len(ks), len(k)) + idx + ks + vs
def psp(raiz, dir_, tit, det, f):
    d = os.path.join(raiz, 'PSP', 'SAVEDATA', dir_); os.makedirs(d); p = os.path.join(d, 'PARAM.SFO')
    with open(p, 'wb') as h: h.write(sfo(CATEGORY='MS', SAVEDATA_DIRECTORY=dir_, TITLE=tit, SAVEDATA_TITLE='Partida', SAVEDATA_DETAIL=det))
    os.utime(p, (f, f))

class Textos(unittest.TestCase):
    def t(self, x, i=''): r = G.tiempo_texto(x, i); return r and r[0]
    def test_tiempos(self):
        for x, i, s in (('Tiempo de juego: 12:34:56', '', 45296), ('Jugado durante 2 horas 1 minuto', '', 7260), ('Jugado durante 16 minutos', '', 960), ('Tiempo de juego: 0.12.34', '', 754),
                        ('Nv. 9\nTiempo: 12:34', 'ULES01441', 45240), ('JUGADOR: X TIEMPO DE JUEGO: 0：12：34', '', 754), ('02 Zona 01:23:45 31% 01/02/2003', '', 5025), ('Resultados / Hora: 123:45', 'BLES01504', 7425),
                        ('FECHA: 01/02/2003 21:43:05 TIEMPO DE JUEGO: 0:12:34', '', 754), ('Play Time 7h 05m', '', 25500)): self.assertEqual(self.t(x, i), s, x)
    def test_no_son_tiempos(self):
        for x in ('Zona - 10/14/2003 16:02:13', 'CONTRARRELOJ / X\n1.23.45', 'Datos de nave fantasma 0.12.34', '1/5/2003 16:44, Zona', '', 'Nivel 20', 'Castillo 18:02'): self.assertIsNone(self.t(x), x)

class Formatos(unittest.TestCase):
    def test_pld(self):
        d = bytearray(806160); struct.pack_into('<QIHHHHI', d, 0xC3510, 0x0004000000030800, 36000, 12, 1, 6880, 9577, 0)
        self.assertEqual(list(F.pld(bytes(d))), [('0004000000030800', 36000, 12, dt.datetime(2026, 3, 22))])
        with self.assertRaises(ValueError): list(F.pld(b'\0'*100))
    def test_playstats(self):
        self.assertEqual(list(F.playstats(struct.pack('>IQIHHHH', 1, 0x000500001F600B00, 7, 2, 9015, 9015, 0) + bytes(20))), [('000500001F600B00', 7, 2, dt.datetime(2024, 9, 6))])
    def test_historial(self):
        r = b'SCES_509.71'.ljust(16, b'\0') + bytes([4, 0, 0, 0]) + struct.pack('<H', 21 << 9 | 5 << 5 | 8)
        self.assertEqual(list(F.historial_ps2(r + b'\xff'*22)), [('SCES-50971', 4, dt.datetime(2021, 5, 8))])
    def test_ps1(self):
        c = bytearray(0x20000); c[:2] = b'MC'; c[128] = 0x51; struct.pack_into('<I', c, 132, 8192); c[138:158] = b'BESLES-01863SFA3'.ljust(20, b'\0'); c[8192:8194] = b'SC'; c[8196:8202] = 'ＳＦＡ'.encode('shift_jis')
        for x in (bytes(c), b'123-456-STD'.ljust(3904, b'\0') + bytes(c), b'\0PMV'.ljust(0x80, b'\0') + bytes(c)): self.assertEqual([p[:2] for p in F.partidas_ps1(F.tarjeta_ps1(x))], [('BESLES-01863SFA3', 'SFA')])
        self.assertIsNone(F.tarjeta_ps1(bytes(0x20000)))
    def test_consola_por_serie(self):
        self.assertTrue(all(map(es_ps1, ('SLES-01863', 'SCES-01420', 'SLUS-00152', 'SCUS-94900', 'SLPS-01222')))); self.assertFalse(any(map(es_ps1, ('SLES-50247', 'SCES-50971', 'SCUS-97199', 'SLUS-20062', 'SLPS-25527'))))

class LectoresCifrados(unittest.TestCase):
    def setUp(self): K.CLAVES.update(CLAVES)
    def tearDown(self): K.CLAVES.clear()
    def test_sin_claves(self):
        K.CLAVES.clear(); e = Escaner([])
        for i, d in (('GAL', b'GALP01'.ljust(0x6040, b'\1')), ('GRS', b'GRSP'.ljust(0x7000, b'\1'))): p = e._tiempo(Partida('GameCube', i), G.GC, i, d); self.assertEqual((p.tiempo, p.nota[:28]), (None, 'Tiempo cifrado: falta keys\\m' if i == 'GAL' else 'Tiempo cifrado: falta keys\\s'))
        self.assertIsNone(e._tiempo(Partida('PS1', 'SCES-00255'), G.PS1, 'SCES-00255', bytes(8192)).tiempo)
    def test_melee(self):
        o = bytearray(0x2000); o[15] = 9; struct.pack_into('>II', o, 0x208, 4, 7200); m = CLAVES['melee']; p = 9
        for i in range(16, len(o)):                       # inversa de bloque_melee
            t = [sum((x >> s & 1) << b for b, s in enumerate(m['permutaciones'][p % 2])) for x in range(256)]; c = t.index(o[i] ^ m['xor'][p % 3] ^ p) if i < 0x400 else 0; o[i] = p = c
        self.assertEqual(G.GC['GAL'](b'GALP'.ljust(0x2040, b'\0') + bytes(o))[::3], (7200, 4))
    def test_tekken(self):
        x = bytearray(0x200); struct.pack_into('<I', x, 9, 5000); c = bytearray(x)
        for i in range(1, 0x200): c[i] = (x[i] + c[i-1]*3 + 7) & 255
        self.assertEqual(G.PS1['SCES-00255'](bytes(0x200) + bytes(c) + bytes(0x1C00))[0], 100)
    def test_aes(self):
        a = P3.AES(bytes(range(16))); x = bytes.fromhex('00112233445566778899aabbccddeeff'); y = bytes.fromhex('69c4e0d86a7b0430d8cdb78070b4c55a')      # FIPS-197
        self.assertEqual((a.cifrar(x), a.descifrar(y)), (y, x))
    def test_ps3_cifrada(self):
        sfid = bytes.fromhex(CLAVES['ps3']['juegos']['BLES00409']); clave = bytes(range(64)); claro = bytearray(0x400); struct.pack_into('>I', claro, 0x1A0, 7321)
        a = P3.AES(P3._xor(P3.AES(bytes.fromhex(CLAVES['ps3']['sistema'])).descifrar(clave[:16]), P3._clave(sfid)))
        cifrado = b''.join(a.cifrar(P3._xor(claro[i:i+16], a.cifrar(struct.pack('>QQ', i//16, 0)))) for i in range(0, len(claro), 16))
        pfd = b'\0\0\0\0PFDB'.ljust(96, b'\0') + struct.pack('>QQQ', 1, 1, 1) + bytes(8) + (bytes(8) + b'SYS-DATA'.ljust(72, b'\0') + clave).ljust(272, b'\0')
        for datos, con_pfd in ((cifrado, True), (bytes(claro), False), (bytes(claro), True)):       # cifrada, copia descifrada y copia descifrada que conserva el PFD
            with tempfile.TemporaryDirectory() as t:
                d = os.path.join(t, 'BLES00409-SAVE-1'); os.makedirs(d)
                for n, b in (('SYS-DATA', datos), ('PARAM.SFO', sfo(CATEGORY='SD', SAVEDATA_DIRECTORY='BLES00409-SAVE-1', TITLE='J', SUB_TITLE='Zona', DETAIL=''))) + ((('PARAM.PFD', pfd),) if con_pfd else ()):
                    with open(os.path.join(d, n), 'wb') as f: f.write(b)
                e = Escaner([t]); self.assertEqual(([p.tiempo for p in e.buscar()], e.errores), ([7321], []))
                if datos is cifrado:
                    K.CLAVES.clear(); p, = Escaner([t]).buscar(); K.CLAVES.update(CLAVES); self.assertIsNone(p.tiempo); self.assertIn('BLES00409 en keys', p.nota)
    def test_vmp_silent_hill(self):
        c = bytearray(0x20000); c[:2] = b'MC'; c[128] = 0x51; struct.pack_into('<I', c, 132, 8192); c[138:158] = b'BESLES-01514SILENT00'; c[8192:8194] = b'SC'
        struct.pack_into('<I', c, 8192 + 0x380 + 0x280 + 0x250, 3600*4096)
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, 'SLES01514'); os.makedirs(d)
            for n, b in (('SCEVMC0.VMP', b'\0PMV'.ljust(0x80, b'\0') + bytes(c)), ('PARAM.SFO', sfo(CATEGORY='MS', SAVEDATA_DIRECTORY='SLES01514', TITLE='J'))):
                with open(os.path.join(d, n), 'wb') as f: f.write(b)
            js = agrupar(Escaner([t]).buscar()); self.assertEqual([(j.consola, j.tiempo) for j in js], [('PS1', 3600)])
    def test_soulcalibur2(self):
        b = bytearray(0x2000); b[0x1738:0x173F] = b'\x27\x07\x41' + struct.pack('>I', 5000); b[0x1FF6:0x1FF8] = b'\x34\x12'; x = ((0x1234 >> 3) | (0x1234 & 7) << 13) ^ CLAVES['soulcalibur2']['clave']
        for i in range(0x1FF6): b[i] ^= x & 255; x = ((x >> 1 | (x & 1) << 15)*5 + 1) & 0xFFFF
        self.assertEqual(G.GC['GRS'](b'GRSP'.ljust(0x4040, b'\0') + bytes(b))[0], 5000); self.assertIsNone(G.GC['GRS'](b'GRSP' + bytes(0x7000)))

class Busqueda(unittest.TestCase):
    def escribe(self, r, b):
        with open(r, 'wb') as f: f.write(b)
    def test_escaneo_y_excel(self):
        with tempfile.TemporaryDirectory() as t:
            a = dt.datetime(2003, 1, 18, 21, 11).timestamp()
            psp(t, 'ULES014410003', 'KINGDOM HEARTS Birth by Sleep', 'Nv. 9\nTiempo: 12:34', a); psp(t, 'ULES014410000', 'KINGDOM HEARTS Birth by Sleep', 'Nv. 5\nTiempo: 10:11', a - 9e5)
            for i in range(6): psp(t, f'ULES0900{i}', f'Juego {"ABCDEF"[i]}', 'Sin datos', a + 9e7 + i)
            for n in ('uno', 'dos'):                       # la misma partida en dos carpetas cuenta una vez
                os.makedirs(os.path.join(t, n)); self.escribe(os.path.join(t, n, 'PLAYTIME.DAT'), b'SLUS-00330  50  1700000000\n')
            self.escribe(os.path.join(t, 'basura.gci'), b'nada'); e = Escaner([t, t]); js = agrupar(e.buscar())
            self.assertEqual(len(e.errores), 1); k = js[0]
            self.assertEqual((k.titulo, k.consola, k.tiempo, k.guardados, k.ultima.year), ('KINGDOM HEARTS Birth by Sleep', 'PSP', 45240, 2, 2003))
            self.assertEqual(sum(j.titulo.startswith('Juego') and j.ultima is None for j in js), 6)   # copia en bloque
            self.assertEqual(sum(j.consola == 'PS1' for j in js), 1)
            js[1].partidas[0].nota = '=1+1'; x = os.path.join(t, 's.xlsx'); exportar(js, x)
            import openpyxl
            w = openpyxl.load_workbook(x); self.assertEqual(w.sheetnames, ['Juegos', 'Resumen', 'Partidas', 'Notas']); self.assertEqual(w['Juegos'].max_row, len(js) + 1)
            self.assertFalse([c for s in ('Juegos', 'Partidas') for r in w[s] for c in r if c.data_type == 'f']); w.close()
    def test_perfiles(self):
        with tempfile.TemporaryDirectory() as t:
            sv = os.path.join(t, 'mlc01', 'usr', 'save'); b = lambda n: 'MiiName='.encode() + n.encode('utf-16-be').hex().encode() + b'0000\n'
            for u, n in (('80000001', 'Ana'), ('80000002', '')):
                for r in (os.path.join(sv, '00050000', '1019e600', 'user', u), os.path.join(sv, 'system', 'act', u)): os.makedirs(r)
                self.escribe(os.path.join(sv, '00050000', '1019e600', 'user', u, 'x.bin'), u.encode())
                if n: self.escribe(os.path.join(sv, 'system', 'act', u, 'account.dat'), b'AccountInstance_00000000\n' + b(n))
            for d, c in (('BLES01465A', '0123456789abcdef'), ('BLES01465B', 'fedcba9876543210'), ('BLES01465C', '')):
                r = os.path.join(t, 'PS3', d); os.makedirs(r); self.escribe(os.path.join(r, 'PARAM.SFO'), sfo(CATEGORY='SD', SAVEDATA_DIRECTORY=d, TITLE='J', SUB_TITLE='s', DETAIL=d, ACCOUNT_ID=c))
            ps = Escaner([t]).buscar()
            self.assertEqual(sorted(p.persona for p in ps if p.consola == 'Wii U'), ['Ana', 'Usuario 2 de Wii U'])
            self.assertEqual(sorted(p.perfil for p in ps if p.consola == 'PS3'), ['', 'PSN|0123456789abcdef', 'PSN|fedcba9876543210'])
    def test_juego_de_varios(self):
        j = agrupar([Partida('Xbox 360', '1', 'U', perfil='a', persona='Luis').con_tiempo(4210, 'Confirmado', ''), Partida('Xbox 360', '1', 'U', perfil='b', persona='Ana').con_tiempo(36610, 'Confirmado', '')])[0]
        self.assertEqual((j.tiempo, j.perfiles), (36610, 'Ana (10:10:10), Luis (1:10:10)'))
    def test_cancelar(self):
        with tempfile.TemporaryDirectory() as t: e = Escaner([t]); e.parar.set(); self.assertEqual(e.buscar(), [])
    def test_guardar_y_cargar(self):
        p = Partida('PSP', 'X', 'Y', ultima=dt.datetime(2020, 1, 2)).con_tiempo(5, 'Confirmado', 'z'); self.assertEqual(Partida.de_dict(p.a_dict()), p)

if __name__ == '__main__': unittest.main()
