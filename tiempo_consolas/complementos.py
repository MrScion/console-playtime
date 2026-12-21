"""Ficheros opcionales que pone el usuario junto a la aplicación. No se incluyen, y sin ellos todo lo demás funciona.

  keys\\ps3.json, melee.json, soulcalibur2.json, tekken.json   claves de partidas cifradas (formato en keys\\README.txt)
  titles\\games.csv, titles.json                               títulos por ID (formato en titles\\README.txt)
"""
import csv, json, os, re, sys
BASE = os.environ.get('TIEMPO_CONSOLAS_CARPETA') or os.path.dirname(sys.executable if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__)))
CAMPOS = {'ps3': {'sistema', 'relleno', 'juegos'}, 'melee': {'permutaciones', 'xor'}, 'soulcalibur2': {'clave'}, 'tekken': {'multiplicador', 'suma'}}
TABLAS = ('gc', 'wii', 'wiiu', 'n3ds', 'sfo', 'ps')

class FaltaClave(KeyError):
    """El tiempo está cifrado y no hay fichero de claves para leerlo."""
    def __str__(self): return f'Tiempo cifrado: falta {self.args[0]}'

def _json(*r):
    try:
        with open(os.path.join(BASE, *r), encoding='utf-8-sig') as f: x = json.load(f)
        return x if isinstance(x, dict) else {}
    except (OSError, ValueError): return {}
CLAVES = {n: x for n, c in CAMPOS.items() if c <= (x := _json('keys', n + '.json')).keys()}
def clave(n):
    if n not in CLAVES: raise FaltaClave(f'keys\\{n}.json')
    return CLAVES[n]

def titulos():
    j = _json('titles', 'titles.json'); t = {k: dict(j.get(k) or {}) for k in TABLAS}; ps = {}
    try:
        with open(os.path.join(BASE, 'titles', 'games.csv'), encoding='cp1252', errors='replace') as f:
            for r in csv.reader(f, delimiter=';'):
                if len(r) > 1: ps.setdefault(r[0], re.sub(r'\s*\((?:EDC|Disc \d.*?)\)|\s*\[.*?\]', '', r[1]).strip())
    except (OSError, csv.Error): pass
    t['ps'] = {**ps, **t['ps']}
    return t
