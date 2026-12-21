"""Escanea carpetas reales y muestra el resultado en texto. Uso: comparar.py <carpeta>..."""
import collections, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tiempo_consolas.escaner import Escaner
from tiempo_consolas.modelo import agrupar, hms
if __name__ == '__main__':
    t = time.time(); e = Escaner(sys.argv[1:]); ps = e.buscar(); js = agrupar(ps)
    print(e.n, 'partidas', len(ps), 'juegos', len(js), f'{time.time()-t:.0f} s', 'errores', len(e.errores))
    for x in e.errores[:12]: print('  ERR', x)
    c = collections.defaultdict(lambda: [0, 0, 0, 0])
    for j in js: x = c[j.consola]; x[0] += 1; x[1] += bool(j.tiempo); x[2] += j.tiempo or 0; x[3] += j.ultima is not None
    for k, x in sorted(c.items()): print(f'{k:20} {x[0]:4} {x[1]:4} {hms(x[2]):>10} con fecha {x[3]}')
    for j in js:
        if j.tiempo or j.veces: print(j.consola, '|', j.titulo, '|', hms(j.tiempo), j.fiabilidad, '|', j.veces, '|', str(j.ultima)[:10], '|', j.ids[:30], '|', j.soportes[:50])
