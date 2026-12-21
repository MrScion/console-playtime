"""Datos que maneja la aplicación: Partida (lo que se encuentra) y Juego (partidas agrupadas)."""
from __future__ import annotations
import datetime as dt, re, unicodedata
from dataclasses import dataclass, field, asdict, fields

NIVELES = ('Confirmado', 'Muy probable', 'Probable', 'Dudoso')

@dataclass
class Partida:
    consola: str
    id: str = ''
    titulo: str = ''
    nombre: str = ''                 # texto o ranura de la partida
    tiempo: int | None = None        # segundos
    fiabilidad: str = ''
    veces: int | None = None
    ultima: dt.datetime | None = None
    fecha_fiable: bool = True
    origen: str = 'Consola'          # Consola | Emulador
    soporte: str = ''                # tarjeta, perfil, carpeta de emulador…
    ruta: str = ''
    metodo: str = ''
    nota: str = ''
    registro: bool = False           # True: registro de actividad, no una partida
    huella: str = ''
    copias: list = field(default_factory=list)
    perfil: str = ''                 # identificador del usuario de la consola; vacío si la consola no los tiene
    persona: str = ''                # nombre visible de ese usuario

    @property
    def clave(self): return '|'.join((self.consola, self.id, self.huella or self.ruta))
    def anotar(self, t): self.nota = f'{self.nota}; {t}' if self.nota else t
    def con_tiempo(self, seg, nivel, metodo):
        if seg and seg > 0 and (self.tiempo is None or seg > self.tiempo):
            self.tiempo, self.fiabilidad, self.metodo = round(seg), nivel, metodo
        return self
    def a_dict(self):
        d = asdict(self); d['ultima'] = self.ultima.isoformat() if self.ultima else None; return d
    @classmethod
    def de_dict(cls, d):
        d = {k: v for k, v in d.items() if k in {f.name for f in fields(cls)}}
        d['ultima'] = dt.datetime.fromisoformat(d['ultima']) if d.get('ultima') else None
        return cls(**d)

def limpiar(t):
    return re.sub(r'\s+', ' ', re.sub('[\x00-\x1f™®©\ufffd]', ' ', t or '')).strip()

def normal(t):
    t = unicodedata.normalize('NFKD', limpiar(t).lower())
    return re.sub(r'[^a-z0-9\u3040-\u9fff]+', '', ''.join(c for c in t if not unicodedata.combining(c)))

def hms(s):
    return '' if s is None else f'{s//3600}:{s//60%60:02}:{s%60:02}'

class Juego:
    """Un título en una consola. El tiempo es el mayor de sus partidas y registros: nunca se suman."""
    def __init__(self, partidas):
        self.partidas = sorted(partidas, key=lambda p: -(p.tiempo or 0)); p = self.partidas[0]
        self.consola, self.titulo = p.consola, p.titulo
    @property
    def tiempo(self): return self.partidas[0].tiempo
    @property
    def fiabilidad(self): return self.partidas[0].fiabilidad
    def veces_en(self, origen): return max((p.veces for p in self.partidas if p.veces and p.origen == origen), default=None)
    @property
    def veces(self): return self.veces_en('Consola') or self.veces_en('Emulador')
    @property
    def _reciente(self): return max((p for p in self.partidas if p.ultima and p.fecha_fiable), key=lambda p: p.ultima, default=None)
    @property
    def ultima(self): r = self._reciente; return r.ultima if r else None
    @property
    def ultima_origen(self): r = self._reciente; return r.origen if r else ''
    def _unir(self, c): return ', '.join(dict.fromkeys(getattr(p, c) for p in self.partidas if getattr(p, c)))
    @property
    def ids(self): return self._unir('id')
    @property
    def soportes(self): return self._unir('soporte')
    @property
    def perfiles(self):
        """Cada perfil con su propio tiempo, el más largo primero: «Ana (52:01:28), Luis (1:10:22)»."""
        t = {}
        for p in self.partidas:
            if p.persona: t[p.persona] = max(t.get(p.persona, 0), p.tiempo or 0)
        return ', '.join(f'{n} ({hms(s)})' if s else n for n, s in t.items())
    @property
    def origen(self): return ' y '.join(sorted({p.origen for p in self.partidas}))
    @property
    def notas(self): return self._unir('nota')
    @property
    def guardados(self): return sum(not p.registro for p in self.partidas)

def agrupar(partidas):
    g = {}
    for p in partidas: g.setdefault((p.consola, normal(p.titulo) or p.id), []).append(p)
    return sorted(map(Juego, g.values()), key=lambda j: (-(j.tiempo or 0), j.titulo.lower()))
