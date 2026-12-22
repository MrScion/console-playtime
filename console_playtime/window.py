"""The app's interface (PySide6)."""
import datetime as dt, json, os, sys, traceback
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QKeySequence, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem,
    QTableView, QTabWidget, QVBoxLayout, QWidget)
from . import VERSION
from .scanner import Scanner
from .export import export
from .model import Save, group, hms, normalize

APP_NAME = 'Console Playtime'
CONSOLES = 'PS1 · PS2 · PS3 · PSP · Xbox 360 · GameCube · Wii · Wii U · Nintendo DS · Nintendo 3DS · Dreamcast · RetroArch'
COLOR = {'Confirmed': '#2e9e5b', 'Very likely': '#6aa84f', 'Likely': '#c98a00', 'Doubtful': '#d0563b'}
date = lambda f: f.strftime('%Y-%m-%d') if f else ''

class Settings:
    """Folders, corrected titles, exclusions and last result, in %APPDATA%."""
    def __init__(self, base=None):
        self.dir = base or os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'ConsolePlaytime'); os.makedirs(self.dir, exist_ok=True)
        self.d = {'folders': [], 'excluded': [], 'titles': {}, 'hidden_profiles': [], 'profile_names': {}, **self._read('settings.json', {})}
    def _read(self, n, default):
        try:
            with open(os.path.join(self.dir, n), encoding='utf8') as f: return json.load(f)
        except (OSError, ValueError): return default
    def _write(self, n, x):
        r = os.path.join(self.dir, n)
        with open(r + '.tmp', 'w', encoding='utf8') as f: json.dump(x, f, ensure_ascii=False)
        os.replace(r + '.tmp', r)
    def save(self): self._write('settings.json', self.d)
    def save_result(self, ps): self._write('result.json', {'version': 2, 'date': dt.datetime.now().isoformat(), 'saves': [p.to_dict() for p in ps]})
    def load_result(self):
        x = self._read('result.json', {}); self.outdated = bool(x) and x.get('version') != 2      # no profiles
        try: return dt.datetime.fromisoformat(x['date']), [Save.from_dict(p) for p in x['saves']]
        except (KeyError, TypeError, ValueError): return None, []

class Worker(QThread):
    progress = Signal(dict, int); ready = Signal(list, list, bool); failed = Signal(str)
    def __init__(self, folders): super().__init__(); self.e = Scanner(folders, self.progress.emit)
    def run(self):
        try: ps = self.e.scan(); self.ready.emit(ps, self.e.errors, self.e.stop.is_set())
        except Exception: self.failed.emit(traceback.format_exc())

SORT = Qt.ItemDataRole.UserRole; OBJ = Qt.ItemDataRole.UserRole + 1
class Table(QAbstractTableModel):
    """cols: (title, text, sort key, align right?)"""
    def __init__(self, cols): super().__init__(); self.cols, self.rows, self.greyed, self.tone = cols, [], lambda o: False, lambda o, c: None
    def put(self, rows): self.beginResetModel(); self.rows = rows; self.endResetModel()
    def rowCount(self, p=QModelIndex()): return 0 if p.isValid() else len(self.rows)
    def columnCount(self, p=QModelIndex()): return 0 if p.isValid() else len(self.cols)
    def headerData(self, s, o, r=Qt.ItemDataRole.DisplayRole):
        if o != Qt.Orientation.Horizontal: return None
        if r == Qt.ItemDataRole.DisplayRole: return self.cols[s][0] + '\u00a0'*4*bool(self.cols[s][3])     # room for the sort arrow
        if r == Qt.ItemDataRole.TextAlignmentRole: return int((Qt.AlignmentFlag.AlignRight if self.cols[s][3] else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter)
    def data(self, i, r=Qt.ItemDataRole.DisplayRole):
        if not i.isValid(): return None
        o, (_, txt, sort_key, der) = self.rows[i.row()], self.cols[i.column()]
        if r == Qt.ItemDataRole.DisplayRole: return txt(o)
        if r == Qt.ItemDataRole.ToolTipRole: return txt(o) or None
        if r == SORT: return sort_key(o)
        if r == OBJ: return o
        if r == Qt.ItemDataRole.TextAlignmentRole: return int((Qt.AlignmentFlag.AlignRight if der else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter)
        if r == Qt.ItemDataRole.ForegroundRole:
            if self.greyed(o): return QColor('#8a8f98')
            c = self.tone(o, i.column()); return QColor(c) if c else None

secs = lambda o: o.seconds or -1
day = lambda f: f.toordinal()*86400 + f.hour*3600 + f.minute*60 + f.second if f else -1
COLS_J = [('Game', lambda j: j.title, lambda j: j.title.casefold(), 0), ('Console', lambda j: j.console, lambda j: j.console.casefold(), 0),
    ('Time', lambda j: hms(j.seconds), secs, 1), ('Reliability', lambda j: j.reliability, lambda j: list(COLOR).index(j.reliability) if j.reliability else 9, 0),
    ('Launches', lambda j: str(j.launches or ''), lambda j: j.launches or -1, 1), ('Last played', lambda j: date(j.last_played), lambda j: day(j.last_played), 1),
    ('Saves', lambda j: str(j.save_count or ''), lambda j: j.save_count, 1), ('Played on', lambda j: j.origin, lambda j: j.origin, 0),
    ('Profile', lambda j: j.profiles, lambda j: j.profiles.casefold(), 0), ('ID', lambda j: j.ids, lambda j: j.ids, 0), ('Card or source', lambda j: j.sources, lambda j: j.sources.casefold(), 0)]
COLS_P = [('Save', lambda p: p.name or p.title, lambda p: p.name.casefold(), 0), ('Time', lambda p: hms(p.seconds), secs, 1), ('Reliability', lambda p: p.reliability, lambda p: p.reliability, 0),
    ('Launches', lambda p: str(p.launches or ''), lambda p: p.launches or -1, 1), ('Date', lambda p: date(p.last_played) + (' (unreliable)' if p.last_played and not p.date_reliable else ''), lambda p: day(p.last_played), 1),
    ('Profile', lambda p: p.person, lambda p: p.person.casefold(), 0), ('Played on', lambda p: p.origin, lambda p: p.origin, 0), ('Card or source', lambda p: p.source, lambda p: p.source, 0), ('Copies', lambda p: str(len(p.copies) or ''), lambda p: len(p.copies), 1),
    ('How it was obtained', lambda p: '; '.join(x for x in (p.method if p.seconds else '', p.note) if x), lambda p: p.method, 0), ('Path', lambda p: p.path, lambda p: p.path, 0)]
COLS_R = [('Console', lambda r: r[0], lambda r: (r[0] == 'Total', r[0].casefold()), 0), ('Games', lambda r: str(r[1]), lambda r: r[1], 1), ('With time', lambda r: str(r[2]), lambda r: r[2], 1),
    ('Hours', lambda r: hms(r[3]), lambda r: r[3], 1), ('Hours excluding doubtful', lambda r: hms(r[4]), lambda r: r[4], 1), ('With date', lambda r: str(r[5]), lambda r: r[5], 1)]

class Filter(QSortFilterProxyModel):
    def __init__(self): super().__init__(); self.setSortRole(SORT); self.text_, self.console, self.with_time, self.hide_doubtful = '', '', False, False
    def apply(self, **k): self.__dict__.update(k); self.invalidateFilter()
    def filterAcceptsRow(self, r, p):
        j = self.sourceModel().rows[r]
        return not (self.console and j.console != self.console or self.with_time and not j.seconds or self.hide_doubtful and j.reliability == 'Doubtful'
                    or self.text_ and self.text_ not in normalize(j.title) and self.text_ not in normalize(j.ids))

def make_view(model, widths, sel=QAbstractItemView.SelectionMode.ExtendedSelection):
    v = QTableView(); v.setModel(model); v.setSortingEnabled(True); v.setAlternatingRowColors(True); v.setShowGrid(False); v.setWordWrap(False); v.setSelectionMode(sel)
    v.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); v.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); v.verticalHeader().hide(); v.verticalHeader().setDefaultSectionSize(28)
    h = v.horizontalHeader(); h.setStretchLastSection(True); h.setHighlightSections(False); h.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    for i, a in enumerate(widths): v.setColumnWidth(i, a)
    return v

class Window(QMainWindow):
    def __init__(self, settings=None):
        super().__init__(); self.aj = settings or Settings(); self.worker = None; self.errors = []; self.saves = []; self.date = None
        self.setWindowTitle(f'{APP_NAME} {VERSION}'); self.resize(1280, 800); self.setAcceptDrops(True)
        root = QWidget(); self.setCentralWidget(root); g = QVBoxLayout(root); g.setContentsMargins(16, 14, 16, 10); g.setSpacing(10)
        # folders
        line = QHBoxLayout(); g.addLayout(line)
        self.folder_list = QListWidget(); self.folder_list.setMaximumHeight(92); self.folder_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection); self.folder_list.addItems(self.aj.d['folders'])
        self.folder_list.setToolTip('Folders to scan for saves. You can also drag them here.'); line.addWidget(self.folder_list, 1)
        col = QVBoxLayout(); line.addLayout(col); self.b_add = QPushButton('Add folder…'); self.b_remove = QPushButton('Remove'); col.addWidget(self.b_add); col.addWidget(self.b_remove); col.addStretch()
        col = QVBoxLayout(); line.addLayout(col); self.b_scan = QPushButton('Scan for saves'); self.b_scan.setObjectName('primary'); self.b_excel = QPushButton('Export to Excel…'); col.addWidget(self.b_scan); col.addWidget(self.b_excel); col.addStretch()
        for b in (self.b_add, self.b_remove, self.b_scan, self.b_excel): b.setMinimumWidth(150)
        # filters
        line = QHBoxLayout(); line.setSpacing(12); g.addLayout(line)
        self.text_ = QLineEdit(); self.text_.setPlaceholderText('Search game or ID'); self.text_.setClearButtonEnabled(True); self.text_.setMaximumWidth(300); line.addWidget(self.text_)
        self.combo = QComboBox(); self.combo.setMinimumWidth(170); line.addWidget(self.combo)
        self.b_profiles = QPushButton(); self.b_profiles.setToolTip('Choose whose saves are counted'); line.addWidget(self.b_profiles)
        self.c_timed = QCheckBox('Only with time'); self.c_doubtful = QCheckBox('Hide doubtful'); self.c_excluded = QCheckBox('Show excluded')
        for c in (self.c_timed, self.c_doubtful, self.c_excluded): line.addWidget(c)
        line.addStretch(); self.totals = QLabel(); self.totals.setObjectName('totals'); line.addWidget(self.totals)
        # tables
        self.mj, self.mp, self.mr = Table(COLS_J), Table(COLS_P), Table(COLS_R); self.fj = Filter(); self.fj.setSourceModel(self.mj)
        self.fp, self.fr = QSortFilterProxyModel(), QSortFilterProxyModel()
        for f, m in ((self.fp, self.mp), (self.fr, self.mr)): f.setSourceModel(m); f.setSortRole(SORT)
        self.mj.tone = lambda j, c: COLOR.get(j.reliability) if c == 3 else None; self.mp.tone = lambda p, c: COLOR.get(p.reliability) if c == 2 else None
        self.mj.greyed = lambda j: all(self.is_excluded(p) for p in j.saves); self.mp.greyed = self.is_excluded
        self.vj = make_view(self.fj, (300, 105, 95, 105, 110, 115, 95, 90, 230, 110)); self.vp = make_view(self.fp, (320, 95, 105, 110, 130, 120, 90, 170, 85, 270)); self.vr = make_view(self.fr, (200, 90, 110, 120, 230, 110)); self.vr.horizontalHeader().setStretchLastSection(False)
        self.vj.sortByColumn(2, Qt.SortOrder.DescendingOrder); self.vp.sortByColumn(1, Qt.SortOrder.DescendingOrder); self.vr.sortByColumn(3, Qt.SortOrder.DescendingOrder)
        bottom = QWidget(); v = QVBoxLayout(bottom); v.setContentsMargins(0, 6, 0, 0); self.t_details = QLabel(); self.t_details.setObjectName('heading'); v.addWidget(self.t_details); v.addWidget(self.vp)
        div = QSplitter(Qt.Orientation.Vertical); div.addWidget(self.vj); div.addWidget(bottom); div.setSizes([420, 260]); div.setChildrenCollapsible(False)
        self.empty = QLabel(); self.empty.setObjectName('empty'); self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter); self.empty.setWordWrap(True)
        page = QWidget(); v = QVBoxLayout(page); v.setContentsMargins(0, 8, 0, 0); v.addWidget(self.empty, 1); v.addWidget(div, 1); self.div = div
        self.tabs = QTabWidget(); self.tabs.setDocumentMode(True); self.tabs.addTab(page, 'Games'); self.tabs.addTab(self.vr, 'Summary by console'); g.addWidget(self.tabs, 1)
        # footer
        line = QHBoxLayout(); g.addLayout(line); self.status = QLabel(); line.addWidget(self.status, 1); self.bar = QProgressBar(); self.bar.setMaximumWidth(260); self.bar.setTextVisible(False); self.bar.hide(); line.addWidget(self.bar)
        self.b_err = QPushButton(); self.b_err.setFlat(True); self.b_err.hide(); line.addWidget(self.b_err)
        # signals
        self.b_add.clicked.connect(self.add_folder); self.b_remove.clicked.connect(self.remove_folder); self.b_scan.clicked.connect(self.scan); self.b_excel.clicked.connect(self.export_excel); self.b_err.clicked.connect(self.show_errors); self.b_profiles.clicked.connect(self.choose_profiles)
        self.timer = QTimer(self, singleShot=True, interval=150); self.timer.timeout.connect(self.refilter); self.text_.textChanged.connect(lambda: self.timer.start())
        self.combo.currentIndexChanged.connect(self.refilter); self.c_timed.toggled.connect(self.refilter); self.c_doubtful.toggled.connect(self.refilter); self.c_excluded.toggled.connect(self.refresh)
        self.folder_list.itemSelectionChanged.connect(self.update_buttons); self.vj.selectionModel().selectionChanged.connect(self.show_details)
        for w, f in ((self.vj, self.game_menu), (self.vp, self.save_menu)): w.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu); w.customContextMenuRequested.connect(f)
        self.vp.doubleClicked.connect(lambda i: self.open_folder(i.data(OBJ)))
        for t, f in (('Ctrl+F', self.text_.setFocus), ('F5', self.scan), ('Ctrl+E', self.export_excel)): a = QAction(self); a.setShortcut(QKeySequence(t)); a.triggered.connect(f); self.addAction(a)
        self.date, self.saves = self.aj.load_result(); self.refresh()

    # ---------------------------------------------------------------- state
    def is_excluded(self, p): return p.key in self._excluded
    def busy(self): return self.worker is not None
    def folders(self): return [self.folder_list.item(i).text() for i in range(self.folder_list.count())]
    def update_buttons(self):
        o = self.busy(); self.b_add.setEnabled(not o); self.b_remove.setEnabled(not o and bool(self.folder_list.selectedItems())); self.b_excel.setEnabled(not o and bool(self.saves))
        self.b_scan.setEnabled(o or self.folder_list.count() > 0); self.b_scan.setText('Cancel' if o else 'Scan for saves')
    def visible(self): return [p for p in self.saves if p.profile not in self._hidden]
    def included(self): return group([p for p in self.visible() if not self.is_excluded(p)])
    def profiles(self):
        """{name: IDs}. Two profiles with the same name are treated as the same person."""
        r = {}
        for p in self.saves: r.setdefault(p.person, set()).add(p.profile)
        return dict(sorted(r.items(), key=lambda x: (not x[0], x[0].casefold())))
    def profiles_text(self):
        t = self.profiles(); v = [n or 'no profile' for n, i in t.items() if not i & self._hidden]
        return '' if len(v) == len(t) else ', '.join(v) or 'none'
    def refresh(self):
        self._excluded = set(self.aj.d['excluded']); ttl = self.aj.d['titles']; self._hidden = set(self.aj.d['hidden_profiles']); nm = self.aj.d['profile_names']
        for p in self.saves:
            p.person = nm.get(p.profile) or p.person
            if (t := ttl.get(f'{p.console}|{normalize(p.title)}')): p.title = t
        inc = self.included(); self.mj.put(group(self.visible()) if self.c_excluded.isChecked() else inc)
        t = self.profiles_text(); self.b_profiles.setText('Profiles: ' + (t if len(t) < 28 else f'{t.count(", ") + 1} of {len(self.profiles())}') if t else 'Profiles: all'); self.b_profiles.setEnabled(any(self.profiles()))
        act = self.combo.currentData(); cs = {}
        for j in self.mj.rows: cs[j.console] = cs.get(j.console, 0) + 1
        self.combo.blockSignals(True); self.combo.clear(); self.combo.addItem('All consoles', '')
        for c in sorted(cs, key=str.casefold): self.combo.addItem(f'{c} ({cs[c]})', c)
        self.combo.setCurrentIndex(max(0, self.combo.findData(act))); self.combo.blockSignals(False)
        r = {}
        for j in inc:
            for k in (j.console, 'Total'):
                x = r.setdefault(k, [k, 0, 0, 0, 0, 0]); x[1] += 1; x[2] += bool(j.seconds); x[3] += j.seconds or 0; x[4] += (j.seconds or 0)*(j.reliability != 'Doubtful'); x[5] += j.last_played is not None
        self.mr.put(list(r.values())); self.refilter()
        if not self.busy(): self.show_last_scan()
        found = bool(self.saves); self.empty.setVisible(not found); self.div.setVisible(found)
        self.empty.setText('No saves found in these folders.' if self.date else f'<p style="font-size:18px">Add the folder where you keep your saves and press “Scan for saves”.</p><p>{CONSOLES}</p><p>Files are only read: nothing is modified.</p>')
        self.update_buttons()
    def show_last_scan(self): self.status.setText(f'Last scan: {self.date:%Y-%m-%d %H:%M}' + (' · Scan again to filter by profile' if self.aj.outdated else '') if self.date else '')
    def refilter(self):
        self.fj.apply(text_=normalize(self.text_.text()), console=self.combo.currentData() or '', with_time=self.c_timed.isChecked(), hide_doubtful=self.c_doubtful.isChecked())
        js = [self.mj.rows[self.fj.mapToSource(self.fj.index(i, 0)).row()] for i in range(self.fj.rowCount())]; js = [j for j in js if not self.mj.greyed(j)]
        s = sum(j.seconds or 0 for j in js); self.totals.setText(f'{len(js)} games · {sum(bool(j.seconds) for j in js)} with time · {hms(s)}' if self.saves else ''); self.show_details()
    def selected(self, v): return [i.data(OBJ) for i in v.selectionModel().selectedRows()]
    def show_details(self, *_):
        js = self.selected(self.vj); self.mp.put([p for j in js for p in j.saves])
        self.t_details.setText(f'{js[0].title} · {js[0].console}' if len(js) == 1 else f'{len(js)} games selected' if js else 'Select a game to see its saves')

    # ---------------------------------------------------------------- folders and scanning
    def add_folders(self, rs):
        ya = {os.path.normcase(c) for c in self.folders()}
        for r in map(os.path.normpath, rs):
            if os.path.isdir(r) and os.path.normcase(r) not in ya: self.folder_list.addItem(r); ya.add(os.path.normcase(r))
        self.aj.d['folders'] = self.folders(); self.aj.save(); self.update_buttons()
    def add_folder(self):
        r = QFileDialog.getExistingDirectory(self, 'Folder with saves'); r and self.add_folders([r])
    def remove_folder(self):
        for i in self.folder_list.selectedItems(): self.folder_list.takeItem(self.folder_list.row(i))
        self.add_folders([])
    def dragEnterEvent(self, e): e.mimeData().hasUrls() and not self.busy() and e.acceptProposedAction()
    def dropEvent(self, e): self.add_folders([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
    def scan(self):
        if self.busy(): self.worker.e.stop.set(); self.status.setText('Cancelling…'); self.b_scan.setEnabled(False); return
        if not self.folder_list.count(): return
        missing = [c for c in self.folders() if not os.path.isdir(c)]
        if len(missing) == self.folder_list.count(): QMessageBox.warning(self, APP_NAME, 'None of the folders can be accessed:\n\n' + '\n'.join(missing)); return
        self.worker = Worker([c for c in self.folders() if c not in missing]); self.folder_warnings = [(c, 'The folder can\'t be accessed') for c in missing]
        self.worker.progress.connect(self.progress); self.worker.ready.connect(self.ready); self.worker.failed.connect(self.failed); self.worker.finished.connect(self.on_finished)
        self.bar.setRange(0, 0); self.bar.show(); self.b_err.hide(); self.status.setText('Going through folders…'); self.update_buttons(); self.worker.start()
    def progress(self, n, ps):
        if self.busy() and not self.worker.e.stop.is_set(): self.status.setText(f"{n['folders']:,} folders and {n['files']:,} files checked · {ps} saves found")
    def ready(self, ps, errors, stopped):
        self.summary = 'Scan cancelled: the previous result is kept' if stopped else ''
        if stopped: return
        self.saves, self.date, self.errors = ps, dt.datetime.now(), self.folder_warnings + errors; self.aj.save_result(ps); self.aj.outdated = False
    def failed(self, t): self.summary = 'The scan failed'; self.errors = [('Internal error', t)]
    def on_finished(self):
        self.worker = None; self.bar.hide(); self.refresh(); self.summary and self.status.setText(self.summary)
        self.b_err.setText(f'{len(self.errors)} warnings' if len(self.errors) != 1 else '1 warning'); self.b_err.setVisible(bool(self.errors))
    def show_errors(self):
        d = QDialog(self); d.setWindowTitle('Files that couldn\'t be read'); d.resize(900, 420); v = QVBoxLayout(d); t = QPlainTextEdit('\n\n'.join(f'{a}\n    {b}' for a, b in self.errors)); t.setReadOnly(True); v.addWidget(t)
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Close); b.rejected.connect(d.reject); v.addWidget(b); d.exec()
    def closeEvent(self, e):
        if self.busy(): self.worker.e.stop.set(); self.worker.wait(8000)
        e.accept()

    # ---------------------------------------------------------------- profiles
    def profiles_dialog(self):
        d = QDialog(self); d.setWindowTitle('Profiles'); d.resize(620, 380); v = QVBoxLayout(d); t = QLabel('Tick whose saves you want to see. Times, summary and Excel are calculated from those only.\nDouble-click a name to change it; if you give two profiles the same name, they are treated as the same person.'); t.setWordWrap(True); v.addWidget(t)
        a = QTreeWidget(); a.setHeaderLabels(['Profile', 'Consoles', 'Games', 'Time']); a.setRootIsDecorated(False); a.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); v.addWidget(a); d.tree = a
        for n, ids in self.profiles().items():
            js = group([p for p in self.saves if p.profile in ids and not self.is_excluded(p)])
            i = QTreeWidgetItem(a, [n or 'No profile (memory cards and consoles without users)', ', '.join(sorted({j.console for j in js})), str(len(js)), hms(sum(j.seconds or 0 for j in js))])
            i.setData(0, OBJ, sorted(ids)); i.setToolTip(1, i.text(1)); i.setCheckState(0, Qt.CheckState.Unchecked if ids & self._hidden else Qt.CheckState.Checked)
            if n: i.setFlags(i.flags() | Qt.ItemFlag.ItemIsEditable)
        for c, w in enumerate((290, 150, 60)): a.setColumnWidth(c, w)
        a.itemDoubleClicked.connect(lambda i, c: a.editItem(i, 0) if c == 0 else None); d.rows = [a.topLevelItem(k) for k in range(a.topLevelItemCount())]
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel); v.addWidget(b); b.accepted.connect(d.accept); b.rejected.connect(d.reject); b.button(QDialogButtonBox.StandardButton.Cancel).setText('Cancel'); b.button(QDialogButtonBox.StandardButton.Ok).setText('Apply')
        for t, e in (('All', Qt.CheckState.Checked), ('None', Qt.CheckState.Unchecked)): b.addButton(t, QDialogButtonBox.ButtonRole.ResetRole).clicked.connect(lambda _=False, e=e: [i.setCheckState(0, e) for i in d.rows])
        return d
    def apply_profiles(self, d):
        oc = set(self.aj.d['hidden_profiles'])
        for i in d.rows:
            ids = i.data(0, OBJ); oc = oc - set(ids) if i.checkState(0) == Qt.CheckState.Checked else oc | set(ids)
            if ids != [''] and i.text(0).strip():
                for x in ids:
                    if any(p.profile == x and p.person != i.text(0).strip() for p in self.saves): self.aj.d['profile_names'][x] = i.text(0).strip()
        self.aj.d['hidden_profiles'] = sorted(oc); self.aj.save(); self.refresh()
    def choose_profiles(self):
        d = self.profiles_dialog()
        if d.exec(): self.apply_profiles(d)

    # ---------------------------------------------------------------- actions
    def exclude(self, ps, si):
        k = {p.key for p in ps}; s = set(self.aj.d['excluded']); self.aj.d['excluded'] = sorted(s | k if si else s - k); self.aj.save(); self.refresh()
    def rename(self, j):
        t, ok = QInputDialog.getText(self, 'Change title', 'Game title:', text=j.title); t = t.strip()
        if not ok or not t or t == j.title: return
        for p in j.saves: self.aj.d['titles'][f'{p.console}|{normalize(p.title)}'] = t; p.title = t
        self.aj.save(); self.aj.save_result(self.saves); self.refresh()
    def open_folder(self, p):
        r = p.path if os.path.isdir(p.path) else os.path.dirname(p.path)
        if not os.path.isdir(r) or not QDesktopServices.openUrl(QUrl.fromLocalFile(r)): QMessageBox.information(self, APP_NAME, f'The folder is no longer available:\n{r}')
    def _menu(self, v, pos, actions):
        if v.indexAt(pos).isValid():
            m = QMenu(self)
            for t, f in actions: m.addAction(t, f)
            m.exec(v.viewport().mapToGlobal(pos))
    def _exclude_action(self, ps):
        all_excluded = all(self.is_excluded(p) for p in ps)
        return ('Include again' if all_excluded else 'Exclude: not mine'), lambda: self.exclude(ps, not all_excluded)
    def game_menu(self, pos):
        js = self.selected(self.vj)
        if not js: return
        a = [self._exclude_action([p for j in js for p in j.saves])]
        if len(js) == 1: a = [('Open folder', lambda: self.open_folder(js[0].saves[0])), ('Change title…', lambda: self.rename(js[0]))] + a
        self._menu(self.vj, pos, a)
    def save_menu(self, pos):
        ps = self.selected(self.vp)
        if ps: self._menu(self.vp, pos, [('Open folder', lambda: self.open_folder(ps[0])), ('Copy path', lambda: QApplication.clipboard().setText('\n'.join(p.path for p in ps))), self._exclude_action(ps)])
    def export_excel(self, target=None):
        if self.busy() or not self.saves: return
        if not isinstance(target, str):
            doc = self.aj.d.get('last_excel') or os.path.join(os.path.expanduser('~'), 'Documents', 'console playtime.xlsx')
            target, _ = QFileDialog.getSaveFileName(self, 'Export to Excel', doc, 'Excel workbook (*.xlsx)')
            if not target: return
        if not target.lower().endswith('.xlsx'): target += '.xlsx'
        try: export(self.included(), target, self.profiles_text())
        except PermissionError: QMessageBox.warning(self, APP_NAME, 'That file can\'t be written. If it is open in Excel, close it and export again.'); return
        except OSError as x: QMessageBox.warning(self, APP_NAME, f'The workbook couldn\'t be saved:\n{x}'); return
        self.aj.d['last_excel'] = target; self.aj.save(); self.status.setText(f'Exported: {target}')
        m = QMessageBox(QMessageBox.Icon.Information, APP_NAME, 'Workbook exported.', parent=self); b = m.addButton('Open', QMessageBox.ButtonRole.AcceptRole); m.addButton('Close', QMessageBox.ButtonRole.RejectRole); m.exec()
        if m.clickedButton() is b: QDesktopServices.openUrl(QUrl.fromLocalFile(target))

def apply_style(app):
    app.setStyle('Fusion'); dark = app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    c = dict(f='#16181d', p='#1e2128', a='#232731', b='#343945', t='#e6e8ec', s='#9aa1ad', k='#4c8dff', sel='#2b4a7f') if dark else dict(f='#f5f6f8', p='#ffffff', a='#f7f9fc', b='#d5d9e0', t='#1d2129', s='#5f6773', k='#2563eb', sel='#cfe0ff')
    p = QPalette(); R = QPalette.ColorRole
    for r, x in ((R.Window, 'f'), (R.WindowText, 't'), (R.Base, 'p'), (R.AlternateBase, 'a'), (R.Text, 't'), (R.Button, 'p'), (R.ButtonText, 't'), (R.Highlight, 'sel'), (R.HighlightedText, 't'), (R.ToolTipBase, 'p'), (R.ToolTipText, 't'), (R.PlaceholderText, 's'), (R.Link, 'k')): p.setColor(r, QColor(c[x]))
    for r in (R.Text, R.ButtonText, R.WindowText): p.setColor(QPalette.ColorGroup.Disabled, r, QColor(c['s']))
    app.setPalette(p)
    app.setStyleSheet('''* {{ font-family: "Segoe UI"; font-size: 13px; }}
QPushButton {{ background: {p}; border: 1px solid {b}; border-radius: 6px; padding: 6px 14px; }} QPushButton:hover {{ border-color: {k}; }} QPushButton:focus {{ border-color: {k}; }} QPushButton:disabled {{ color: {s}; }}
QPushButton#primary {{ background: {k}; border-color: {k}; color: white; font-weight: 600; }} QPushButton#primary:disabled {{ background: {b}; border-color: {b}; color: {s}; }} QPushButton:flat {{ border: none; background: transparent; color: {k}; }}
QLineEdit {{ background: {p}; border: 1px solid {b}; border-radius: 6px; padding: 5px 8px; }} QLineEdit:focus {{ border-color: {k}; }} QComboBox {{ padding: 4px 8px; }}
QListWidget, QTableView, QTreeWidget, QPlainTextEdit {{ background: {p}; border: 1px solid {b}; border-radius: 6px; }} QTableView::item {{ padding: 0 6px; }}
QHeaderView::section {{ background: {f}; color: {s}; border: none; border-bottom: 1px solid {b}; padding: 7px 8px; font-weight: 600; }} QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ padding: 7px 14px; color: {s}; border-bottom: 2px solid transparent; }} QTabBar::tab:selected {{ color: {t}; border-bottom-color: {k}; }}
QLabel#totals, QLabel#heading {{ font-weight: 600; }} QLabel#empty {{ color: {s}; }} QSplitter::handle {{ background: transparent; height: 8px; }}'''.format(**c))

def main():
    app = QApplication(sys.argv); app.setApplicationName(APP_NAME); apply_style(app); v = Window(); v.show(); return app.exec()
