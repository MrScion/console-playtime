"""Tests with made-up data: no real saves needed. python -X utf8 -m unittest discover tests"""
import datetime as dt, os, struct, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ['CONSOLE_PLAYTIME_DIR'] = os.path.join(tempfile.gettempdir(), 'console_playtime_empty')      # nothing from the computer they run on
from console_playtime import userfiles as K, formats as F, games as G, ps3 as P3
from console_playtime.scanner import Scanner, is_ps1
from console_playtime.export import export
from console_playtime.model import Save, group

# Made-up keys: only valid for the saves built here
KEYS = {'ps3': {'system_key': 'aa'*16, 'filler': {'1': 1, '2': 2, '5': 3, '8': 4}, 'games': {'BLES00409': 'bb'*16}}, 'soulcalibur2': {'key': 0x1357}, 'tekken': {'multiplier': 3, 'increment': 7},
          'melee': {'permutations': [[0, 1, 2, 3, 4, 5, 6, 7], [7, 6, 5, 4, 3, 2, 1, 0]], 'xor': [1, 2, 3]}}

def sfo(**k):
    ks = b''; vs = b''; idx = b''
    for n, v in sorted(k.items()):
        b = v.encode() + b'\0'; idx += struct.pack('<HHIII', len(ks), 0x0204, len(b), len(b), len(vs)); ks += n.encode() + b'\0'; vs += b
    o = 20 + len(idx); return b'\0PSF' + struct.pack('<IIII', 0x101, o, o + len(ks), len(k)) + idx + ks + vs
def psp(root, dir_, ttl, det, f):
    d = os.path.join(root, 'PSP', 'SAVEDATA', dir_); os.makedirs(d); p = os.path.join(d, 'PARAM.SFO')
    with open(p, 'wb') as h: h.write(sfo(CATEGORY='MS', SAVEDATA_DIRECTORY=dir_, TITLE=ttl, SAVEDATA_TITLE='Save', SAVEDATA_DETAIL=det))
    os.utime(p, (f, f))

class TextTimes(unittest.TestCase):
    def t(self, x, i=''): r = G.text_time(x, i); return r and r[0]
    def test_times(self):
        for x, i, s in (('Tiempo de juego: 12:34:56', '', 45296), ('Jugado durante 2 horas 1 minuto', '', 7260), ('Jugado durante 16 minutos', '', 960), ('Tiempo de juego: 0.12.34', '', 754),
                        ('Nv. 9\nTiempo: 12:34', 'ULES01441', 45240), ('JUGADOR: X TIEMPO DE JUEGO: 0：12：34', '', 754), ('02 Zona 01:23:45 31% 01/02/2003', '', 5025), ('Resultados / Hora: 123:45', 'BLES01504', 7425),
                        ('FECHA: 01/02/2003 21:43:05 TIEMPO DE JUEGO: 0:12:34', '', 754), ('Play Time 7h 05m', '', 25500)): self.assertEqual(self.t(x, i), s, x)
    def test_not_times(self):
        for x in ('Zona - 10/14/2003 16:02:13', 'CONTRARRELOJ / X\n1.23.45', 'Datos de nave fantasma 0.12.34', '1/5/2003 16:44, Zona', '', 'Nivel 20', 'Castillo 18:02'): self.assertIsNone(self.t(x), x)

class Formats(unittest.TestCase):
    def test_pld(self):
        d = bytearray(806160); struct.pack_into('<QIHHHHI', d, 0xC3510, 0x0004000000030800, 36000, 12, 1, 6880, 9577, 0)
        self.assertEqual(list(F.pld(bytes(d))), [('0004000000030800', 36000, 12, dt.datetime(2026, 3, 22), None)])
        with self.assertRaises(ValueError): list(F.pld(b'\0'*100))
    def test_playstats(self):
        self.assertEqual(list(F.playstats(struct.pack('>IQIHHHH', 1, 0x000500001F600B00, 7, 2, 9015, 9015, 0) + bytes(20))), [('000500001F600B00', 7, 2, dt.datetime(2024, 9, 6))])
    def test_history(self):
        r = b'SCES_509.71'.ljust(16, b'\0') + bytes([4, 0, 0, 0]) + struct.pack('<H', 21 << 9 | 5 << 5 | 8)
        self.assertEqual(list(F.ps2_history(r + b'\xff'*22)), [('SCES-50971', 4, dt.datetime(2021, 5, 8))])
    def test_ps1(self):
        c = bytearray(0x20000); c[:2] = b'MC'; c[128] = 0x51; struct.pack_into('<I', c, 132, 8192); c[138:158] = b'BESLES-01863SFA3'.ljust(20, b'\0'); c[8192:8194] = b'SC'; c[8196:8202] = 'ＳＦＡ'.encode('shift_jis')
        for x in (bytes(c), b'123-456-STD'.ljust(3904, b'\0') + bytes(c), b'\0PMV'.ljust(0x80, b'\0') + bytes(c)): self.assertEqual([p[:2] for p in F.ps1_saves(F.ps1_card(x))], [('BESLES-01863SFA3', 'SFA')])
        self.assertIsNone(F.ps1_card(bytes(0x20000)))
    def test_console_by_serial(self):
        self.assertTrue(all(map(is_ps1, ('SLES-01863', 'SCES-01420', 'SLUS-00152', 'SCUS-94900', 'SLPS-01222')))); self.assertFalse(any(map(is_ps1, ('SLES-50247', 'SCES-50971', 'SCUS-97199', 'SLUS-20062', 'SLPS-25527'))))

class EncryptedReaders(unittest.TestCase):
    def setUp(self): K.KEYS.update(KEYS)
    def tearDown(self): K.KEYS.clear()
    def test_without_keys(self):
        K.KEYS.clear(); e = Scanner([])
        for i, d in (('GAL', b'GALP01'.ljust(0x6040, b'\1')), ('GRS', b'GRSP'.ljust(0x7000, b'\1'))): p = e._game_time(Save('GameCube', i), G.GC, i, d); self.assertEqual((p.seconds, p.note[:30]), (None, 'Encrypted time: missing keys\\m' if i == 'GAL' else 'Encrypted time: missing keys\\s'))
        self.assertIsNone(e._game_time(Save('PS1', 'SCES-00255'), G.PS1, 'SCES-00255', bytes(8192)).seconds)
    def test_melee(self):
        o = bytearray(0x2000); o[15] = 9; struct.pack_into('>II', o, 0x208, 4, 7200); m = KEYS['melee']; p = 9
        for i in range(16, len(o)):                       # inverse of melee_block
            t = [sum((x >> s & 1) << b for b, s in enumerate(m['permutations'][p % 2])) for x in range(256)]; c = t.index(o[i] ^ m['xor'][p % 3] ^ p) if i < 0x400 else 0; o[i] = p = c
        self.assertEqual(G.GC['GAL'](b'GALP'.ljust(0x2040, b'\0') + bytes(o))[::3], (7200, 4))
    def test_tekken(self):
        x = bytearray(0x200); struct.pack_into('<I', x, 9, 5000); c = bytearray(x)
        for i in range(1, 0x200): c[i] = (x[i] + c[i-1]*3 + 7) & 255
        self.assertEqual(G.PS1['SCES-00255'](bytes(0x200) + bytes(c) + bytes(0x1C00))[0], 100)
    def test_aes(self):
        a = P3.AES(bytes(range(16))); x = bytes.fromhex('00112233445566778899aabbccddeeff'); y = bytes.fromhex('69c4e0d86a7b0430d8cdb78070b4c55a')      # FIPS-197
        self.assertEqual((a.encrypt(x), a.decrypt(y)), (y, x))
    def test_ps3_encrypted(self):
        file_id = bytes.fromhex(KEYS['ps3']['games']['BLES00409']); key = bytes(range(64)); plain = bytearray(0x400); struct.pack_into('>I', plain, 0x1A0, 7321)
        a = P3.AES(P3._xor(P3.AES(bytes.fromhex(KEYS['ps3']['system_key'])).decrypt(key[:16]), P3._expand_key(file_id)))
        encrypted = b''.join(a.encrypt(P3._xor(plain[i:i+16], a.encrypt(struct.pack('>QQ', i//16, 0)))) for i in range(0, len(plain), 16))
        pfd = b'\0\0\0\0PFDB'.ljust(96, b'\0') + struct.pack('>QQQ', 1, 1, 1) + bytes(8) + (bytes(8) + b'SYS-DATA'.ljust(72, b'\0') + key).ljust(272, b'\0')
        for content, with_pfd in ((encrypted, True), (bytes(plain), False), (bytes(plain), True)):       # encrypted, decrypted copy, and decrypted copy that keeps its PFD
            with tempfile.TemporaryDirectory() as t:
                d = os.path.join(t, 'BLES00409-SAVE-1'); os.makedirs(d)
                for n, b in (('SYS-DATA', content), ('PARAM.SFO', sfo(CATEGORY='SD', SAVEDATA_DIRECTORY='BLES00409-SAVE-1', TITLE='J', SUB_TITLE='Zona', DETAIL=''))) + ((('PARAM.PFD', pfd),) if with_pfd else ()):
                    with open(os.path.join(d, n), 'wb') as f: f.write(b)
                e = Scanner([t]); self.assertEqual(([p.seconds for p in e.scan()], e.errors), ([7321], []))
                if content is encrypted:
                    K.KEYS.clear(); p, = Scanner([t]).scan(); K.KEYS.update(KEYS); self.assertIsNone(p.seconds); self.assertIn('BLES00409 in keys', p.note)
    def test_vmp_silent_hill(self):
        c = bytearray(0x20000); c[:2] = b'MC'; c[128] = 0x51; struct.pack_into('<I', c, 132, 8192); c[138:158] = b'BESLES-01514SILENT00'; c[8192:8194] = b'SC'
        struct.pack_into('<I', c, 8192 + 0x380 + 0x280 + 0x250, 3600*4096)
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, 'SLES01514'); os.makedirs(d)
            for n, b in (('SCEVMC0.VMP', b'\0PMV'.ljust(0x80, b'\0') + bytes(c)), ('PARAM.SFO', sfo(CATEGORY='MS', SAVEDATA_DIRECTORY='SLES01514', TITLE='J'))):
                with open(os.path.join(d, n), 'wb') as f: f.write(b)
            js = group(Scanner([t]).scan()); self.assertEqual([(j.console, j.seconds) for j in js], [('PS1', 3600)])
    def test_soulcalibur2(self):
        b = bytearray(0x2000); b[0x1738:0x173F] = b'\x27\x07\x41' + struct.pack('>I', 5000); b[0x1FF6:0x1FF8] = b'\x34\x12'; x = ((0x1234 >> 3) | (0x1234 & 7) << 13) ^ KEYS['soulcalibur2']['key']
        for i in range(0x1FF6): b[i] ^= x & 255; x = ((x >> 1 | (x & 1) << 15)*5 + 1) & 0xFFFF
        self.assertEqual(G.GC['GRS'](b'GRSP'.ljust(0x4040, b'\0') + bytes(b))[0], 5000); self.assertIsNone(G.GC['GRS'](b'GRSP' + bytes(0x7000)))

class Scanning(unittest.TestCase):
    def write(self, r, b):
        with open(r, 'wb') as f: f.write(b)
    def test_scan_and_excel(self):
        with tempfile.TemporaryDirectory() as t:
            a = dt.datetime(2003, 1, 18, 21, 11).timestamp()
            psp(t, 'ULES014410003', 'KINGDOM HEARTS Birth by Sleep', 'Nv. 9\nTiempo: 12:34', a); psp(t, 'ULES014410000', 'KINGDOM HEARTS Birth by Sleep', 'Nv. 5\nTiempo: 10:11', a - 9e5)
            for i in range(6): psp(t, f'ULES0900{i}', f'Game {"ABCDEF"[i]}', 'No data', a + 9e7 + i)
            for n in ('one', 'two'):                       # the same record in two folders counts once
                os.makedirs(os.path.join(t, n)); self.write(os.path.join(t, n, 'PLAYTIME.DAT'), b'SLUS-00330  50  1700000000\n')
            self.write(os.path.join(t, 'junk.gci'), b'junk'); e = Scanner([t, t]); js = group(e.scan())
            self.assertEqual(len(e.errors), 1); k = js[0]
            self.assertEqual((k.title, k.console, k.seconds, k.save_count, k.last_played.year), ('KINGDOM HEARTS Birth by Sleep', 'PSP', 45240, 2, 2003))
            self.assertEqual(sum(j.title.startswith('Game') and j.last_played is None for j in js), 6)   # bulk copy
            self.assertEqual(sum(j.console == 'PS1' for j in js), 1)
            js[1].saves[0].note = '=1+1'; x = os.path.join(t, 's.xlsx'); export(js, x)
            import openpyxl
            w = openpyxl.load_workbook(x); self.assertEqual(w.sheetnames, ['Games', 'Summary', 'Saves', 'Notes']); self.assertEqual(w['Games'].max_row, len(js) + 1)
            self.assertFalse([c for s in ('Games', 'Saves') for r in w[s] for c in r if c.data_type == 'f']); w.close()
    def test_3ds_activity_log(self):
        D = lambda *x: (dt.datetime(*x) - F.E2000).days; T3 = lambda h, l: h << 32 | l; g, clock, demo, ds, plaza, system, old = T3(0x40000, 0x99900100), T3(0x40000, 0x99900200), T3(0x40002, 0x99900101), T3(0x48000, 0x51515150), T3(0x40010, 0x22800), T3(0x40010, 0x22000), T3(0x40000, 0x99900300)
        d = bytearray(806160); day = lambda *x: D(*x)*86400
        for i, (t, x) in enumerate(((g, day(2015, 1, 1)), (clock, day(2015, 5, 1)), (demo, day(2015, 5, 2)), (clock, day(2011, 1, 1)), (ds, day(2015, 6, 1)))): struct.pack_into('<QII', d, 16 + i*16, t, x, 60)
        for i, (t, f, u) in enumerate(((g, (2015, 1, 1), (2015, 1, 1)), (clock, (2015, 5, 1), (2011, 1, 1)), (demo, (2015, 5, 2), (2015, 5, 2)), (ds, (2015, 6, 1), (2015, 6, 1)), (plaza, (2015, 1, 1), (2015, 1, 1)), (system, (2015, 1, 1), (2015, 1, 1)), (old, (2014, 1, 1), (2011, 1, 1)))): struct.pack_into('<QIHHHHI', d, 0xC3510 + i*24, t, 3600 + i, 2, 1, D(*f), D(*u), 0)
        c = struct.pack('<HB', 2, 1) + b''.join(n.encode('utf-16-le').ljust(128, b'\0') + bytes(18) + struct.pack('<QB', t, 1) for n, t in (('Pokémon Test', g), ('?.?', clock)))
        self.assertEqual((F.jksm_titles(c), F.jksm_titles(c + b'x'), F.jksm_titles(b'')), ({'0004000099900100': 'Pokémon Test'}, {}, {}))
        with tempfile.TemporaryDirectory() as t:
            r = os.path.join(t, 'JKSV', 'SysSave', 'Activity Log', 'x'); os.makedirs(r); self.write(os.path.join(r, 'pld.dat'), bytes(d)); self.write(os.path.join(t, 'JKSV', 'titles'), c)
            e = Scanner([t]); p = {q.id: q for q in e.scan()}; self.assertEqual(e.errors, [])
        self.assertEqual({k: (q.console, q.title, q.seconds) for k, q in p.items()}, {'99001': ('Nintendo 3DS', 'Pokémon Test', 3600), '99002': ('Nintendo 3DS', '99002', 3601), '99001-demo': ('Nintendo 3DS', 'Pokémon Test (demo)', 3602),
                         'QQQP': ('Nintendo DS', 'QQQP', 3603), '00228': ('Nintendo 3DS', 'StreetPass Mii Plaza', 3604), '99003': ('Nintendo 3DS', '99003', 3606)})
        self.assertEqual({k for k, q in p.items() if not q.date_reliable}, {'99002', '99003'}); self.assertIn('after 2015-05-02', p['99002'].note); self.assertIn('flash cards', p['QQQP'].note)
    def test_xbox360_save(self):
        d = bytearray(0xB000); d[:4] = b'CON '; d[0x344:0x348] = bytes([0, 0, 0, 1]); d[0x360:0x364] = bytes.fromhex('12345678'); d[0x371:0x379] = bytes.fromhex('0123456789ABCDEF')
        for o, x in ((0x411, 'Slot 1 01:02:03'), (0x1691, 'Test Game')): b = x.encode('utf-16-be'); d[o:o+len(b)] = b
        with tempfile.TemporaryDirectory() as t:
            self.write(os.path.join(t, 'save1'), bytes(d)); e = Scanner([t]); p = e.scan(); self.assertEqual(e.errors, [])
        self.assertEqual([(q.console, q.id, q.title, q.seconds, q.profile) for q in p], [('Xbox 360', '12345678', 'Test Game', 3723, 'Xbox 360|0123456789ABCDEF')])
    def test_3dsdb_titles(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, 'titles')); b, K.BASE = K.BASE, t
            try:
                self.write(os.path.join(t, 'titles', 'list_GB.json'), b'[{"Name": "Full", "TitleID": "0004000099900100"}, {"Name": "Update", "TitleID": "0004000E99900200"}]'); self.write(os.path.join(t, 'titles', 'list_US.json'), b'broken')
                self.assertEqual(K.titles()['n3ds'], {'99001': 'Full'}); self.write(os.path.join(t, 'titles', 'titles.json'), b'{"n3ds": {"99001": "Mine"}}'); self.assertEqual(K.titles()['n3ds'], {'99001': 'Mine'})
            finally: K.BASE = b
    def test_profiles(self):
        with tempfile.TemporaryDirectory() as t:
            sv = os.path.join(t, 'mlc01', 'usr', 'save'); b = lambda n: 'MiiName='.encode() + n.encode('utf-16-be').hex().encode() + b'0000\n'
            for u, n in (('80000001', 'Ana'), ('80000002', '')):
                for r in (os.path.join(sv, '00050000', '1019e600', 'user', u), os.path.join(sv, 'system', 'act', u)): os.makedirs(r)
                self.write(os.path.join(sv, '00050000', '1019e600', 'user', u, 'x.bin'), u.encode())
                if n: self.write(os.path.join(sv, 'system', 'act', u, 'account.dat'), b'AccountInstance_00000000\n' + b(n))
            for d, c in (('BLES01465A', '0123456789abcdef'), ('BLES01465B', 'fedcba9876543210'), ('BLES01465C', '')):
                r = os.path.join(t, 'PS3', d); os.makedirs(r); self.write(os.path.join(r, 'PARAM.SFO'), sfo(CATEGORY='SD', SAVEDATA_DIRECTORY=d, TITLE='J', SUB_TITLE='s', DETAIL=d, ACCOUNT_ID=c))
            ps = Scanner([t]).scan()
            self.assertEqual(sorted(p.person for p in ps if p.console == 'Wii U'), ['Ana', 'User 2 (Wii U)'])
            self.assertEqual(sorted(p.profile for p in ps if p.console == 'PS3'), ['', 'PSN|0123456789abcdef', 'PSN|fedcba9876543210'])
    def test_shared_game(self):
        j = group([Save('Xbox 360', '1', 'U', profile='a', person='Luis').with_time(4210, 'Confirmed', ''), Save('Xbox 360', '1', 'U', profile='b', person='Ana').with_time(36610, 'Confirmed', '')])[0]
        self.assertEqual((j.seconds, j.profiles), (36610, 'Ana (10:10:10), Luis (1:10:10)'))
    def test_cancel(self):
        with tempfile.TemporaryDirectory() as t: e = Scanner([t]); e.stop.set(); self.assertEqual(e.scan(), [])
    def test_save_and_load(self):
        p = Save('PSP', 'X', 'Y', last_played=dt.datetime(2020, 1, 2)).with_time(5, 'Confirmed', 'z'); self.assertEqual(Save.from_dict(p.to_dict()), p)

if __name__ == '__main__': unittest.main()
