"""The app's data: Save (whatever is found) and Game (saves grouped by title)."""
from __future__ import annotations
import datetime as dt, re, unicodedata
from dataclasses import dataclass, field, asdict, fields

LEVELS = ('Confirmed', 'Very likely', 'Likely', 'Doubtful')

@dataclass
class Save:
    console: str
    id: str = ''
    title: str = ''
    name: str = ''                 # text or slot of the save
    seconds: int | None = None        # play time
    reliability: str = ''
    launches: int | None = None
    last_played: dt.datetime | None = None
    date_reliable: bool = True
    origin: str = 'Console'          # Console | Emulator
    source: str = ''                # memory card, profile, emulator folder…
    path: str = ''
    method: str = ''
    note: str = ''
    record: bool = False           # True: activity record, not a save
    fingerprint: str = ''
    copies: list = field(default_factory=list)
    profile: str = ''                 # console user ID; empty if the console has no users
    person: str = ''                # display name of that user

    @property
    def key(self): return '|'.join((self.console, self.id, self.fingerprint or self.path))
    def add_note(self, t): self.note = f'{self.note}; {t}' if self.note else t
    def with_time(self, secs, level, method):
        if secs and secs > 0 and (self.seconds is None or secs > self.seconds):
            self.seconds, self.reliability, self.method = round(secs), level, method
        return self
    def to_dict(self):
        d = asdict(self); d['last_played'] = self.last_played.isoformat() if self.last_played else None; return d
    @classmethod
    def from_dict(cls, d):
        d = {k: v for k, v in d.items() if k in {f.name for f in fields(cls)}}
        d['last_played'] = dt.datetime.fromisoformat(d['last_played']) if d.get('last_played') else None
        return cls(**d)

def clean(t):
    return re.sub(r'\s+', ' ', re.sub('[\x00-\x1f™®©\ufffd]', ' ', t or '')).strip()

def normalize(t):
    t = unicodedata.normalize('NFKD', clean(t).lower())
    return re.sub(r'[^a-z0-9\u3040-\u9fff]+', '', ''.join(c for c in t if not unicodedata.combining(c)))

def hms(s):
    return '' if s is None else f'{s//3600}:{s//60%60:02}:{s%60:02}'

class Game:
    """A title on a console. Its time is the longest of its saves and records: they are never added up."""
    def __init__(self, saves):
        self.saves = sorted(saves, key=lambda p: -(p.seconds or 0)); p = self.saves[0]
        self.console, self.title = p.console, p.title
    @property
    def seconds(self): return self.saves[0].seconds
    @property
    def reliability(self): return self.saves[0].reliability
    def launches_in(self, origin): return max((p.launches for p in self.saves if p.launches and p.origin == origin), default=None)
    @property
    def launches(self): return self.launches_in('Console') or self.launches_in('Emulator')
    @property
    def _latest(self): return max((p for p in self.saves if p.last_played and p.date_reliable), key=lambda p: p.last_played, default=None)
    @property
    def last_played(self): r = self._latest; return r.last_played if r else None
    @property
    def last_origin(self): r = self._latest; return r.origin if r else ''
    def _join(self, c): return ', '.join(dict.fromkeys(getattr(p, c) for p in self.saves if getattr(p, c)))
    @property
    def ids(self): return self._join('id')
    @property
    def sources(self): return self._join('source')
    @property
    def profiles(self):
        """Each profile with its own time, longest first: "Ana (10:10:10), Luis (1:10:10)"."""
        t = {}
        for p in self.saves:
            if p.person: t[p.person] = max(t.get(p.person, 0), p.seconds or 0)
        return ', '.join(f'{n} ({hms(s)})' if s else n for n, s in t.items())
    @property
    def origin(self): return ' and '.join(sorted({p.origin for p in self.saves}))
    @property
    def notes(self): return self._join('note')
    @property
    def save_count(self): return sum(not p.record for p in self.saves)

def group(saves):
    g = {}
    for p in saves: g.setdefault((p.console, normalize(p.title) or p.id), []).append(p)
    return sorted(map(Game, g.values()), key=lambda j: (-(j.seconds or 0), j.title.lower()))
