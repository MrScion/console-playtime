"""Scans real folders and prints the result as text. Usage: compare.py <folder>..."""
import collections, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from console_playtime.scanner import Scanner
from console_playtime.model import group, hms
if __name__ == '__main__':
    t = time.time(); e = Scanner(sys.argv[1:]); ps = e.scan(); js = group(ps)
    print(e.n, 'saves', len(ps), 'games', len(js), f'{time.time()-t:.0f} s', 'errors', len(e.errors))
    for x in e.errors[:12]: print('  ERR', x)
    c = collections.defaultdict(lambda: [0, 0, 0, 0])
    for j in js: x = c[j.console]; x[0] += 1; x[1] += bool(j.seconds); x[2] += j.seconds or 0; x[3] += j.last_played is not None
    for k, x in sorted(c.items()): print(f'{k:20} {x[0]:4} {x[1]:4} {hms(x[2]):>10} dated {x[3]}')
    for j in js:
        if j.seconds or j.launches: print(j.console, '|', j.title, '|', hms(j.seconds), j.reliability, '|', j.launches, '|', str(j.last_played)[:10], '|', j.ids[:30], '|', j.sources[:50])
