"""Optional files the user puts next to the app. They are not included, and everything else works without them.

  keys\\ps3.json, melee.json, soulcalibur2.json, tekken.json   keys for encrypted saves (format in keys\\README.txt)
  titles\\games.csv, titles.json, list_*.json                  titles by ID (format in titles\\README.txt)
"""
import csv, glob, json, os, re, sys
BASE = os.environ.get('CONSOLE_PLAYTIME_DIR') or os.path.dirname(sys.executable if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__)))
FIELDS = {'ps3': {'system_key', 'filler', 'games'}, 'melee': {'permutations', 'xor'}, 'soulcalibur2': {'key'}, 'tekken': {'multiplier', 'increment'}}
TABLES = ('gc', 'wii', 'wiiu', 'n3ds', 'nds', 'sfo', 'ps')

class MissingKey(KeyError):
    """The time is encrypted and there is no key file to read it."""
    def __str__(self): return f'Encrypted time: missing {self.args[0]}'

def _json(*r):
    try:
        with open(os.path.join(BASE, *r), encoding='utf-8-sig') as f: x = json.load(f)
        return x if isinstance(x, dict) else {}
    except (OSError, ValueError): return {}
KEYS = {n: x for n, c in FIELDS.items() if c <= (x := _json('keys', n + '.json')).keys()}
def key(n):
    if n not in KEYS: raise MissingKey(f'keys\\{n}.json')
    return KEYS[n]

def titles():
    j = _json('titles', 'titles.json'); t = {k: dict(j.get(k) or {}) for k in TABLES}; ps = {}
    try:
        with open(os.path.join(BASE, 'titles', 'games.csv'), encoding='cp1252', errors='replace') as f:
            for r in csv.reader(f, delimiter=';'):
                if len(r) > 1: ps.setdefault(r[0], re.sub(r'\s*\((?:EDC|Disc \d.*?)\)|\s*\[.*?\]', '', r[1]).strip())
    except (OSError, csv.Error): pass
    t['ps'] = {**ps, **t['ps']}
    for p in sorted(glob.glob(os.path.join(glob.escape(BASE), 'titles', 'list_*.json'))):      # 3dsdb: one list per region
        try:
            with open(p, encoding='utf-8-sig') as f:
                for x in json.load(f):
                    if str(x.get('TitleID', '')).startswith('00040000') and x.get('Name'): t['n3ds'].setdefault(x['TitleID'][-7:-2].upper(), x['Name'])
        except (OSError, ValueError, TypeError, AttributeError): pass
    return t
