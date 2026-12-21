"""Ficheros opcionales que aporta el usuario; la aplicación no los incluye y funciona sin ellos.

Van en %APPDATA%\\TiempoConsolas\\complementos (o en la carpeta de la variable TIEMPO_CONSOLAS_COMPLEMENTOS):
  games.csv     títulos de PS1 y PS2 por ID («SLES-12345;Título»)
  titulos.json  títulos de otras consolas: {"gc": {ID: título}, "wii": …, "wiiu": …, "n3ds": …, "sfo": …, "ps": …}
  claves.json   claves y tablas para las partidas que el juego o la consola guardan cifradas (ver README)
"""
import csv, json, os, re
CARPETA = os.environ.get('TIEMPO_CONSOLAS_COMPLEMENTOS') or os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'TiempoConsolas', 'complementos')
TABLAS = ('gc', 'wii', 'wiiu', 'n3ds', 'sfo', 'ps')

def _json(n):
    try:
        with open(os.path.join(CARPETA, n), encoding='utf8') as f: x = json.load(f)
        return x if isinstance(x, dict) else {}
    except (OSError, ValueError): return {}
def titulos():
    j = _json('titulos.json'); t = {k: dict(j.get(k) or {}) for k in TABLAS}; ps = {}
    try:
        with open(os.path.join(CARPETA, 'games.csv'), encoding='cp1252', errors='replace') as f:
            for r in csv.reader(f, delimiter=';'):
                if len(r) > 1: ps.setdefault(r[0], re.sub(r'\s*\((?:EDC|Disc \d.*?)\)|\s*\[.*?\]', '', r[1]).strip())
    except (OSError, csv.Error): pass
    t['ps'] = {**ps, **t['ps']}
    return t
CLAVES = _json('claves.json')
