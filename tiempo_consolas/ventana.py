"""Interfaz de la aplicación (PySide6)."""
import datetime as dt, json, os, sys, traceback
from PySide6.QtCore import QAbstractTableModel, QModelIndex, QSortFilterProxyModel, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QColor, QDesktopServices, QKeySequence, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QMainWindow, QMenu, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QSplitter, QTreeWidget, QTreeWidgetItem,
    QTableView, QTabWidget, QVBoxLayout, QWidget)
from . import VERSION
from .escaner import Escaner
from .exportar import exportar
from .modelo import Partida, agrupar, hms, normal

NOMBRE = 'Tiempo de consolas'
CONSOLAS = 'PS1 · PS2 · PS3 · PSP · Xbox 360 · GameCube · Wii · Wii U · Nintendo DS · Nintendo 3DS · Dreamcast · RetroArch'
COLOR = {'Confirmado': '#2e9e5b', 'Muy probable': '#6aa84f', 'Probable': '#c98a00', 'Dudoso': '#d0563b'}
fecha = lambda f: f.strftime('%d/%m/%Y') if f else ''

class Ajustes:
    """Carpetas, títulos corregidos, exclusiones y último resultado, en %APPDATA%."""
    def __init__(self, base=None):
        self.dir = base or os.path.join(os.environ.get('APPDATA') or os.path.expanduser('~'), 'TiempoConsolas'); os.makedirs(self.dir, exist_ok=True)
        self.d = {'carpetas': [], 'excluidas': [], 'titulos': {}, 'perfiles_ocultos': [], 'nombres_perfil': {}, **self._leer('ajustes.json', {})}
    def _leer(self, n, defecto):
        try:
            with open(os.path.join(self.dir, n), encoding='utf8') as f: return json.load(f)
        except (OSError, ValueError): return defecto
    def _escribir(self, n, x):
        r = os.path.join(self.dir, n)
        with open(r + '.tmp', 'w', encoding='utf8') as f: json.dump(x, f, ensure_ascii=False)
        os.replace(r + '.tmp', r)
    def guardar(self): self._escribir('ajustes.json', self.d)
    def guardar_resultado(self, ps): self._escribir('resultado.json', {'version': 2, 'fecha': dt.datetime.now().isoformat(), 'partidas': [p.a_dict() for p in ps]})
    def resultado(self):
        x = self._leer('resultado.json', {}); self.antiguo = bool(x) and x.get('version') != 2      # sin perfiles
        try: return dt.datetime.fromisoformat(x['fecha']), [Partida.de_dict(p) for p in x['partidas']]
        except (KeyError, TypeError, ValueError): return None, []

class Hilo(QThread):
    progreso = Signal(dict, int); listo = Signal(list, list, bool); fallo = Signal(str)
    def __init__(self, carpetas): super().__init__(); self.e = Escaner(carpetas, self.progreso.emit)
    def run(self):
        try: ps = self.e.buscar(); self.listo.emit(ps, self.e.errores, self.e.parar.is_set())
        except Exception: self.fallo.emit(traceback.format_exc())

ORDEN = Qt.ItemDataRole.UserRole; OBJ = Qt.ItemDataRole.UserRole + 1
class Tabla(QAbstractTableModel):
    """cols: (título, texto, clave de orden, ¿alinear a la derecha?)"""
    def __init__(self, cols): super().__init__(); self.cols, self.filas, self.gris, self.tono = cols, [], lambda o: False, lambda o, c: None
    def poner(self, filas): self.beginResetModel(); self.filas = filas; self.endResetModel()
    def rowCount(self, p=QModelIndex()): return 0 if p.isValid() else len(self.filas)
    def columnCount(self, p=QModelIndex()): return 0 if p.isValid() else len(self.cols)
    def headerData(self, s, o, r=Qt.ItemDataRole.DisplayRole):
        if o != Qt.Orientation.Horizontal: return None
        if r == Qt.ItemDataRole.DisplayRole: return self.cols[s][0] + '\u00a0'*4*bool(self.cols[s][3])     # hueco para la flecha de orden
        if r == Qt.ItemDataRole.TextAlignmentRole: return int((Qt.AlignmentFlag.AlignRight if self.cols[s][3] else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter)
    def data(self, i, r=Qt.ItemDataRole.DisplayRole):
        if not i.isValid(): return None
        o, (_, txt, orden, der) = self.filas[i.row()], self.cols[i.column()]
        if r == Qt.ItemDataRole.DisplayRole: return txt(o)
        if r == Qt.ItemDataRole.ToolTipRole: return txt(o) or None
        if r == ORDEN: return orden(o)
        if r == OBJ: return o
        if r == Qt.ItemDataRole.TextAlignmentRole: return int((Qt.AlignmentFlag.AlignRight if der else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter)
        if r == Qt.ItemDataRole.ForegroundRole:
            if self.gris(o): return QColor('#8a8f98')
            c = self.tono(o, i.column()); return QColor(c) if c else None

seg = lambda o: o.tiempo or -1
dia = lambda f: f.toordinal()*86400 + f.hour*3600 + f.minute*60 + f.second if f else -1
COLS_J = [('Juego', lambda j: j.titulo, lambda j: j.titulo.casefold(), 0), ('Consola', lambda j: j.consola, lambda j: j.consola.casefold(), 0),
    ('Tiempo', lambda j: hms(j.tiempo), seg, 1), ('Fiabilidad', lambda j: j.fiabilidad, lambda j: list(COLOR).index(j.fiabilidad) if j.fiabilidad else 9, 0),
    ('Veces', lambda j: str(j.veces or ''), lambda j: j.veces or -1, 1), ('Última vez', lambda j: fecha(j.ultima), lambda j: dia(j.ultima), 1),
    ('Partidas', lambda j: str(j.guardados or ''), lambda j: j.guardados, 1), ('Dónde', lambda j: j.origen, lambda j: j.origen, 0),
    ('Perfil', lambda j: j.perfiles, lambda j: j.perfiles.casefold(), 0), ('ID', lambda j: j.ids, lambda j: j.ids, 0), ('Tarjeta u origen', lambda j: j.soportes, lambda j: j.soportes.casefold(), 0)]
COLS_P = [('Partida', lambda p: p.nombre or p.titulo, lambda p: p.nombre.casefold(), 0), ('Tiempo', lambda p: hms(p.tiempo), seg, 1), ('Fiabilidad', lambda p: p.fiabilidad, lambda p: p.fiabilidad, 0),
    ('Veces', lambda p: str(p.veces or ''), lambda p: p.veces or -1, 1), ('Fecha', lambda p: fecha(p.ultima) + (' (copia)' if p.ultima and not p.fecha_fiable else ''), lambda p: dia(p.ultima), 1),
    ('Perfil', lambda p: p.persona, lambda p: p.persona.casefold(), 0), ('Dónde', lambda p: p.origen, lambda p: p.origen, 0), ('Tarjeta u origen', lambda p: p.soporte, lambda p: p.soporte, 0), ('Copias', lambda p: str(len(p.copias) or ''), lambda p: len(p.copias), 1),
    ('Cómo se obtuvo', lambda p: '; '.join(x for x in (p.metodo if p.tiempo else '', p.nota) if x), lambda p: p.metodo, 0), ('Ruta', lambda p: p.ruta, lambda p: p.ruta, 0)]
COLS_R = [('Consola', lambda r: r[0], lambda r: (r[0] == 'Total', r[0].casefold()), 0), ('Juegos', lambda r: str(r[1]), lambda r: r[1], 1), ('Con tiempo', lambda r: str(r[2]), lambda r: r[2], 1),
    ('Horas', lambda r: hms(r[3]), lambda r: r[3], 1), ('Horas sin las dudosas', lambda r: hms(r[4]), lambda r: r[4], 1), ('Con fecha', lambda r: str(r[5]), lambda r: r[5], 1)]

class Filtro(QSortFilterProxyModel):
    def __init__(self): super().__init__(); self.setSortRole(ORDEN); self.texto, self.consola, self.con_tiempo, self.sin_dudosos = '', '', False, False
    def aplicar(self, **k): self.__dict__.update(k); self.invalidateFilter()
    def filterAcceptsRow(self, r, p):
        j = self.sourceModel().filas[r]
        return not (self.consola and j.consola != self.consola or self.con_tiempo and not j.tiempo or self.sin_dudosos and j.fiabilidad == 'Dudoso'
                    or self.texto and self.texto not in normal(j.titulo) and self.texto not in normal(j.ids))

def vista(modelo, anchos, sel=QAbstractItemView.SelectionMode.ExtendedSelection):
    v = QTableView(); v.setModel(modelo); v.setSortingEnabled(True); v.setAlternatingRowColors(True); v.setShowGrid(False); v.setWordWrap(False); v.setSelectionMode(sel)
    v.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); v.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); v.verticalHeader().hide(); v.verticalHeader().setDefaultSectionSize(28)
    h = v.horizontalHeader(); h.setStretchLastSection(True); h.setHighlightSections(False); h.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    for i, a in enumerate(anchos): v.setColumnWidth(i, a)
    return v

class Ventana(QMainWindow):
    def __init__(self, ajustes=None):
        super().__init__(); self.aj = ajustes or Ajustes(); self.hilo = None; self.errores = []; self.partidas = []; self.fecha = None
        self.setWindowTitle(f'{NOMBRE} {VERSION}'); self.resize(1280, 800); self.setAcceptDrops(True)
        raiz = QWidget(); self.setCentralWidget(raiz); g = QVBoxLayout(raiz); g.setContentsMargins(16, 14, 16, 10); g.setSpacing(10)
        # carpetas
        fila = QHBoxLayout(); g.addLayout(fila)
        self.lista = QListWidget(); self.lista.setMaximumHeight(92); self.lista.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection); self.lista.addItems(self.aj.d['carpetas'])
        self.lista.setToolTip('Carpetas donde buscar partidas. También puedes arrastrarlas aquí.'); fila.addWidget(self.lista, 1)
        col = QVBoxLayout(); fila.addLayout(col); self.b_mas = QPushButton('Añadir carpeta…'); self.b_menos = QPushButton('Quitar'); col.addWidget(self.b_mas); col.addWidget(self.b_menos); col.addStretch()
        col = QVBoxLayout(); fila.addLayout(col); self.b_buscar = QPushButton('Buscar partidas'); self.b_buscar.setObjectName('principal'); self.b_excel = QPushButton('Exportar a Excel…'); col.addWidget(self.b_buscar); col.addWidget(self.b_excel); col.addStretch()
        for b in (self.b_mas, self.b_menos, self.b_buscar, self.b_excel): b.setMinimumWidth(150)
        # filtros
        fila = QHBoxLayout(); fila.setSpacing(12); g.addLayout(fila)
        self.texto = QLineEdit(); self.texto.setPlaceholderText('Buscar juego o ID'); self.texto.setClearButtonEnabled(True); self.texto.setMaximumWidth(300); fila.addWidget(self.texto)
        self.combo = QComboBox(); self.combo.setMinimumWidth(170); fila.addWidget(self.combo)
        self.b_perf = QPushButton(); self.b_perf.setToolTip('Elegir de quién son las partidas que se cuentan'); fila.addWidget(self.b_perf)
        self.c_tiempo = QCheckBox('Solo con tiempo'); self.c_dud = QCheckBox('Ocultar dudosos'); self.c_exc = QCheckBox('Mostrar excluidos')
        for c in (self.c_tiempo, self.c_dud, self.c_exc): fila.addWidget(c)
        fila.addStretch(); self.totales = QLabel(); self.totales.setObjectName('totales'); fila.addWidget(self.totales)
        # tablas
        self.mj, self.mp, self.mr = Tabla(COLS_J), Tabla(COLS_P), Tabla(COLS_R); self.fj = Filtro(); self.fj.setSourceModel(self.mj)
        self.fp, self.fr = QSortFilterProxyModel(), QSortFilterProxyModel()
        for f, m in ((self.fp, self.mp), (self.fr, self.mr)): f.setSourceModel(m); f.setSortRole(ORDEN)
        self.mj.tono = lambda j, c: COLOR.get(j.fiabilidad) if c == 3 else None; self.mp.tono = lambda p, c: COLOR.get(p.fiabilidad) if c == 2 else None
        self.mj.gris = lambda j: all(self.excluida(p) for p in j.partidas); self.mp.gris = self.excluida
        self.vj = vista(self.fj, (300, 105, 95, 105, 80, 105, 95, 90, 230, 110)); self.vp = vista(self.fp, (320, 95, 105, 80, 130, 120, 90, 170, 85, 270)); self.vr = vista(self.fr, (200, 90, 100, 120, 180, 100)); self.vr.horizontalHeader().setStretchLastSection(False)
        self.vj.sortByColumn(2, Qt.SortOrder.DescendingOrder); self.vp.sortByColumn(1, Qt.SortOrder.DescendingOrder); self.vr.sortByColumn(3, Qt.SortOrder.DescendingOrder)
        abajo = QWidget(); v = QVBoxLayout(abajo); v.setContentsMargins(0, 6, 0, 0); self.t_det = QLabel(); self.t_det.setObjectName('titulo'); v.addWidget(self.t_det); v.addWidget(self.vp)
        div = QSplitter(Qt.Orientation.Vertical); div.addWidget(self.vj); div.addWidget(abajo); div.setSizes([420, 260]); div.setChildrenCollapsible(False)
        self.vacio = QLabel(); self.vacio.setObjectName('vacio'); self.vacio.setAlignment(Qt.AlignmentFlag.AlignCenter); self.vacio.setWordWrap(True)
        pag = QWidget(); v = QVBoxLayout(pag); v.setContentsMargins(0, 8, 0, 0); v.addWidget(self.vacio, 1); v.addWidget(div, 1); self.div = div
        self.pest = QTabWidget(); self.pest.setDocumentMode(True); self.pest.addTab(pag, 'Juegos'); self.pest.addTab(self.vr, 'Resumen por consola'); g.addWidget(self.pest, 1)
        # pie
        fila = QHBoxLayout(); g.addLayout(fila); self.estado = QLabel(); fila.addWidget(self.estado, 1); self.barra = QProgressBar(); self.barra.setMaximumWidth(260); self.barra.setTextVisible(False); self.barra.hide(); fila.addWidget(self.barra)
        self.b_err = QPushButton(); self.b_err.setFlat(True); self.b_err.hide(); fila.addWidget(self.b_err)
        # conexiones
        self.b_mas.clicked.connect(self.anadir); self.b_menos.clicked.connect(self.quitar); self.b_buscar.clicked.connect(self.buscar); self.b_excel.clicked.connect(self.excel); self.b_err.clicked.connect(self.ver_errores); self.b_perf.clicked.connect(self.elegir_perfiles)
        self.reloj = QTimer(self, singleShot=True, interval=150); self.reloj.timeout.connect(self.filtrar); self.texto.textChanged.connect(lambda: self.reloj.start())
        self.combo.currentIndexChanged.connect(self.filtrar); self.c_tiempo.toggled.connect(self.filtrar); self.c_dud.toggled.connect(self.filtrar); self.c_exc.toggled.connect(self.refrescar)
        self.lista.itemSelectionChanged.connect(self.botones); self.vj.selectionModel().selectionChanged.connect(self.detalle)
        for w, f in ((self.vj, self.menu_juego), (self.vp, self.menu_partida)): w.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu); w.customContextMenuRequested.connect(f)
        self.vp.doubleClicked.connect(lambda i: self.abrir(i.data(OBJ)))
        for t, f in (('Ctrl+F', self.texto.setFocus), ('F5', self.buscar), ('Ctrl+E', self.excel)): a = QAction(self); a.setShortcut(QKeySequence(t)); a.triggered.connect(f); self.addAction(a)
        self.fecha, self.partidas = self.aj.resultado(); self.refrescar()

    # ---------------------------------------------------------------- estado
    def excluida(self, p): return p.clave in self._exc
    def ocupado(self): return self.hilo is not None
    def carpetas(self): return [self.lista.item(i).text() for i in range(self.lista.count())]
    def botones(self):
        o = self.ocupado(); self.b_mas.setEnabled(not o); self.b_menos.setEnabled(not o and bool(self.lista.selectedItems())); self.b_excel.setEnabled(not o and bool(self.partidas))
        self.b_buscar.setEnabled(o or self.lista.count() > 0); self.b_buscar.setText('Cancelar' if o else 'Buscar partidas')
    def visibles(self): return [p for p in self.partidas if p.perfil not in self._ocultos]
    def incluidos(self): return agrupar([p for p in self.visibles() if not self.excluida(p)])
    def perfiles(self):
        """{nombre: identificadores}. Dos perfiles con el mismo nombre se tratan como la misma persona."""
        r = {}
        for p in self.partidas: r.setdefault(p.persona, set()).add(p.perfil)
        return dict(sorted(r.items(), key=lambda x: (not x[0], x[0].casefold())))
    def texto_perfiles(self):
        t = self.perfiles(); v = [n or 'sin perfil' for n, i in t.items() if not i & self._ocultos]
        return '' if len(v) == len(t) else ', '.join(v) or 'ninguno'
    def refrescar(self):
        self._exc = set(self.aj.d['excluidas']); tit = self.aj.d['titulos']; self._ocultos = set(self.aj.d['perfiles_ocultos']); nom = self.aj.d['nombres_perfil']
        for p in self.partidas:
            p.persona = nom.get(p.perfil) or p.persona
            if (t := tit.get(f'{p.consola}|{normal(p.titulo)}')): p.titulo = t
        inc = self.incluidos(); self.mj.poner(agrupar(self.visibles()) if self.c_exc.isChecked() else inc)
        t = self.texto_perfiles(); self.b_perf.setText('Perfiles: ' + (t if len(t) < 28 else f'{t.count(", ") + 1} de {len(self.perfiles())}') if t else 'Perfiles: todos'); self.b_perf.setEnabled(any(self.perfiles()))
        act = self.combo.currentData(); cs = {}
        for j in self.mj.filas: cs[j.consola] = cs.get(j.consola, 0) + 1
        self.combo.blockSignals(True); self.combo.clear(); self.combo.addItem('Todas las consolas', '')
        for c in sorted(cs, key=str.casefold): self.combo.addItem(f'{c} ({cs[c]})', c)
        self.combo.setCurrentIndex(max(0, self.combo.findData(act))); self.combo.blockSignals(False)
        r = {}
        for j in inc:
            for k in (j.consola, 'Total'):
                x = r.setdefault(k, [k, 0, 0, 0, 0, 0]); x[1] += 1; x[2] += bool(j.tiempo); x[3] += j.tiempo or 0; x[4] += (j.tiempo or 0)*(j.fiabilidad != 'Dudoso'); x[5] += j.ultima is not None
        self.mr.poner(list(r.values())); self.filtrar()
        if not self.ocupado(): self.pie()
        hay = bool(self.partidas); self.vacio.setVisible(not hay); self.div.setVisible(hay)
        self.vacio.setText('No se ha encontrado ninguna partida en estas carpetas.' if self.fecha else f'<p style="font-size:18px">Añade la carpeta donde guardas tus partidas y pulsa «Buscar partidas».</p><p>{CONSOLAS}</p><p>Solo se leen los ficheros: no se modifica nada.</p>')
        self.botones()
    def pie(self): self.estado.setText(f'Última búsqueda: {self.fecha:%d/%m/%Y %H:%M}' + (' · Vuelve a buscar para poder filtrar por perfil' if self.aj.antiguo else '') if self.fecha else '')
    def filtrar(self):
        self.fj.aplicar(texto=normal(self.texto.text()), consola=self.combo.currentData() or '', con_tiempo=self.c_tiempo.isChecked(), sin_dudosos=self.c_dud.isChecked())
        js = [self.mj.filas[self.fj.mapToSource(self.fj.index(i, 0)).row()] for i in range(self.fj.rowCount())]; js = [j for j in js if not self.mj.gris(j)]
        s = sum(j.tiempo or 0 for j in js); self.totales.setText(f'{len(js)} juegos · {sum(bool(j.tiempo) for j in js)} con tiempo · {hms(s)}' if self.partidas else ''); self.detalle()
    def elegidos(self, v): return [i.data(OBJ) for i in v.selectionModel().selectedRows()]
    def detalle(self, *_):
        js = self.elegidos(self.vj); self.mp.poner([p for j in js for p in j.partidas])
        self.t_det.setText(f'{js[0].titulo} · {js[0].consola}' if len(js) == 1 else f'{len(js)} juegos seleccionados' if js else 'Selecciona un juego para ver sus partidas')

    # ---------------------------------------------------------------- carpetas y búsqueda
    def poner_carpetas(self, rs):
        ya = {os.path.normcase(c) for c in self.carpetas()}
        for r in map(os.path.normpath, rs):
            if os.path.isdir(r) and os.path.normcase(r) not in ya: self.lista.addItem(r); ya.add(os.path.normcase(r))
        self.aj.d['carpetas'] = self.carpetas(); self.aj.guardar(); self.botones()
    def anadir(self):
        r = QFileDialog.getExistingDirectory(self, 'Carpeta con partidas'); r and self.poner_carpetas([r])
    def quitar(self):
        for i in self.lista.selectedItems(): self.lista.takeItem(self.lista.row(i))
        self.poner_carpetas([])
    def dragEnterEvent(self, e): e.mimeData().hasUrls() and not self.ocupado() and e.acceptProposedAction()
    def dropEvent(self, e): self.poner_carpetas([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])
    def buscar(self):
        if self.ocupado(): self.hilo.e.parar.set(); self.estado.setText('Cancelando…'); self.b_buscar.setEnabled(False); return
        if not self.lista.count(): return
        faltan = [c for c in self.carpetas() if not os.path.isdir(c)]
        if len(faltan) == self.lista.count(): QMessageBox.warning(self, NOMBRE, 'No se puede acceder a ninguna de las carpetas:\n\n' + '\n'.join(faltan)); return
        self.hilo = Hilo([c for c in self.carpetas() if c not in faltan]); self.avisos = [(c, 'No se puede acceder a la carpeta') for c in faltan]
        self.hilo.progreso.connect(self.progreso); self.hilo.listo.connect(self.listo); self.hilo.fallo.connect(self.fallo); self.hilo.finished.connect(self.fin)
        self.barra.setRange(0, 0); self.barra.show(); self.b_err.hide(); self.estado.setText('Recorriendo carpetas…'); self.botones(); self.hilo.start()
    def progreso(self, n, ps):
        if self.ocupado() and not self.hilo.e.parar.is_set(): self.estado.setText(f"{n['carpetas']:,} carpetas y {n['ficheros']:,} ficheros revisados · {ps} partidas encontradas".replace(',', '.'))
    def listo(self, ps, errores, parado):
        self.resumen = 'Búsqueda cancelada: se conserva el resultado anterior' if parado else ''
        if parado: return
        self.partidas, self.fecha, self.errores = ps, dt.datetime.now(), self.avisos + errores; self.aj.guardar_resultado(ps); self.aj.antiguo = False
    def fallo(self, t): self.resumen = 'La búsqueda ha fallado'; self.errores = [('Error interno', t)]
    def fin(self):
        self.hilo = None; self.barra.hide(); self.refrescar(); self.resumen and self.estado.setText(self.resumen)
        self.b_err.setText(f'{len(self.errores)} avisos' if len(self.errores) != 1 else '1 aviso'); self.b_err.setVisible(bool(self.errores))
    def ver_errores(self):
        d = QDialog(self); d.setWindowTitle('Ficheros que no se han podido leer'); d.resize(900, 420); v = QVBoxLayout(d); t = QPlainTextEdit('\n\n'.join(f'{a}\n    {b}' for a, b in self.errores)); t.setReadOnly(True); v.addWidget(t)
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Close); b.rejected.connect(d.reject); v.addWidget(b); d.exec()
    def closeEvent(self, e):
        if self.ocupado(): self.hilo.e.parar.set(); self.hilo.wait(8000)
        e.accept()

    # ---------------------------------------------------------------- perfiles
    def dialogo_perfiles(self):
        d = QDialog(self); d.setWindowTitle('Perfiles'); d.resize(620, 380); v = QVBoxLayout(d); t = QLabel('Marca de quién son las partidas que quieres ver. Los tiempos, el resumen y el Excel se calculan solo con ellas.\nDoble clic en un nombre para cambiarlo; si pones el mismo a dos perfiles, se tratan como la misma persona.'); t.setWordWrap(True); v.addWidget(t)
        a = QTreeWidget(); a.setHeaderLabels(['Perfil', 'Consolas', 'Juegos', 'Tiempo']); a.setRootIsDecorated(False); a.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); v.addWidget(a); d.arbol = a
        for n, ids in self.perfiles().items():
            js = agrupar([p for p in self.partidas if p.perfil in ids and not self.excluida(p)])
            i = QTreeWidgetItem(a, [n or 'Sin perfil (tarjetas y consolas sin usuarios)', ', '.join(sorted({j.consola for j in js})), str(len(js)), hms(sum(j.tiempo or 0 for j in js))])
            i.setData(0, OBJ, sorted(ids)); i.setToolTip(1, i.text(1)); i.setCheckState(0, Qt.CheckState.Unchecked if ids & self._ocultos else Qt.CheckState.Checked)
            if n: i.setFlags(i.flags() | Qt.ItemFlag.ItemIsEditable)
        for c, w in enumerate((290, 150, 60)): a.setColumnWidth(c, w)
        a.itemDoubleClicked.connect(lambda i, c: a.editItem(i, 0) if c == 0 else None); d.filas = [a.topLevelItem(k) for k in range(a.topLevelItemCount())]
        b = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel); v.addWidget(b); b.accepted.connect(d.accept); b.rejected.connect(d.reject); b.button(QDialogButtonBox.StandardButton.Cancel).setText('Cancelar'); b.button(QDialogButtonBox.StandardButton.Ok).setText('Aplicar')
        for t, e in (('Todos', Qt.CheckState.Checked), ('Ninguno', Qt.CheckState.Unchecked)): b.addButton(t, QDialogButtonBox.ButtonRole.ResetRole).clicked.connect(lambda _=False, e=e: [i.setCheckState(0, e) for i in d.filas])
        return d
    def aplicar_perfiles(self, d):
        oc = set(self.aj.d['perfiles_ocultos'])
        for i in d.filas:
            ids = i.data(0, OBJ); oc = oc - set(ids) if i.checkState(0) == Qt.CheckState.Checked else oc | set(ids)
            if ids != [''] and i.text(0).strip():
                for x in ids:
                    if any(p.perfil == x and p.persona != i.text(0).strip() for p in self.partidas): self.aj.d['nombres_perfil'][x] = i.text(0).strip()
        self.aj.d['perfiles_ocultos'] = sorted(oc); self.aj.guardar(); self.refrescar()
    def elegir_perfiles(self):
        d = self.dialogo_perfiles()
        if d.exec(): self.aplicar_perfiles(d)

    # ---------------------------------------------------------------- acciones
    def excluir(self, ps, si):
        k = {p.clave for p in ps}; s = set(self.aj.d['excluidas']); self.aj.d['excluidas'] = sorted(s | k if si else s - k); self.aj.guardar(); self.refrescar()
    def renombrar(self, j):
        t, ok = QInputDialog.getText(self, 'Cambiar título', 'Título del juego:', text=j.titulo); t = t.strip()
        if not ok or not t or t == j.titulo: return
        for p in j.partidas: self.aj.d['titulos'][f'{p.consola}|{normal(p.titulo)}'] = t; p.titulo = t
        self.aj.guardar(); self.aj.guardar_resultado(self.partidas); self.refrescar()
    def abrir(self, p):
        r = p.ruta if os.path.isdir(p.ruta) else os.path.dirname(p.ruta)
        if not os.path.isdir(r) or not QDesktopServices.openUrl(QUrl.fromLocalFile(r)): QMessageBox.information(self, NOMBRE, f'La carpeta ya no está disponible:\n{r}')
    def _menu(self, v, pos, acciones):
        if v.indexAt(pos).isValid():
            m = QMenu(self)
            for t, f in acciones: m.addAction(t, f)
            m.exec(v.viewport().mapToGlobal(pos))
    def _exc_accion(self, ps):
        todas = all(self.excluida(p) for p in ps)
        return ('Volver a incluir' if todas else 'Excluir: no es mía'), lambda: self.excluir(ps, not todas)
    def menu_juego(self, pos):
        js = self.elegidos(self.vj)
        if not js: return
        a = [self._exc_accion([p for j in js for p in j.partidas])]
        if len(js) == 1: a = [('Abrir carpeta', lambda: self.abrir(js[0].partidas[0])), ('Cambiar título…', lambda: self.renombrar(js[0]))] + a
        self._menu(self.vj, pos, a)
    def menu_partida(self, pos):
        ps = self.elegidos(self.vp)
        if ps: self._menu(self.vp, pos, [('Abrir carpeta', lambda: self.abrir(ps[0])), ('Copiar ruta', lambda: QApplication.clipboard().setText('\n'.join(p.ruta for p in ps))), self._exc_accion(ps)])
    def excel(self, destino=None):
        if self.ocupado() or not self.partidas: return
        if not isinstance(destino, str):
            doc = self.aj.d.get('ultimo_excel') or os.path.join(os.path.expanduser('~'), 'Documents', 'tiempo de consolas.xlsx')
            destino, _ = QFileDialog.getSaveFileName(self, 'Exportar a Excel', doc, 'Libro de Excel (*.xlsx)')
            if not destino: return
        if not destino.lower().endswith('.xlsx'): destino += '.xlsx'
        try: exportar(self.incluidos(), destino, self.texto_perfiles())
        except PermissionError: QMessageBox.warning(self, NOMBRE, 'No se puede escribir en ese archivo. Si está abierto en Excel, ciérralo y vuelve a exportar.'); return
        except OSError as x: QMessageBox.warning(self, NOMBRE, f'No se ha podido guardar el libro:\n{x}'); return
        self.aj.d['ultimo_excel'] = destino; self.aj.guardar(); self.estado.setText(f'Exportado: {destino}')
        m = QMessageBox(QMessageBox.Icon.Information, NOMBRE, 'Libro exportado.', parent=self); b = m.addButton('Abrir', QMessageBox.ButtonRole.AcceptRole); m.addButton('Cerrar', QMessageBox.ButtonRole.RejectRole); m.exec()
        if m.clickedButton() is b: QDesktopServices.openUrl(QUrl.fromLocalFile(destino))

def estilo(app):
    app.setStyle('Fusion'); osc = app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    c = dict(f='#16181d', p='#1e2128', a='#232731', b='#343945', t='#e6e8ec', s='#9aa1ad', k='#4c8dff', sel='#2b4a7f') if osc else dict(f='#f5f6f8', p='#ffffff', a='#f7f9fc', b='#d5d9e0', t='#1d2129', s='#5f6773', k='#2563eb', sel='#cfe0ff')
    p = QPalette(); R = QPalette.ColorRole
    for r, x in ((R.Window, 'f'), (R.WindowText, 't'), (R.Base, 'p'), (R.AlternateBase, 'a'), (R.Text, 't'), (R.Button, 'p'), (R.ButtonText, 't'), (R.Highlight, 'sel'), (R.HighlightedText, 't'), (R.ToolTipBase, 'p'), (R.ToolTipText, 't'), (R.PlaceholderText, 's'), (R.Link, 'k')): p.setColor(r, QColor(c[x]))
    for r in (R.Text, R.ButtonText, R.WindowText): p.setColor(QPalette.ColorGroup.Disabled, r, QColor(c['s']))
    app.setPalette(p)
    app.setStyleSheet('''* {{ font-family: "Segoe UI"; font-size: 13px; }}
QPushButton {{ background: {p}; border: 1px solid {b}; border-radius: 6px; padding: 6px 14px; }} QPushButton:hover {{ border-color: {k}; }} QPushButton:focus {{ border-color: {k}; }} QPushButton:disabled {{ color: {s}; }}
QPushButton#principal {{ background: {k}; border-color: {k}; color: white; font-weight: 600; }} QPushButton#principal:disabled {{ background: {b}; border-color: {b}; color: {s}; }} QPushButton:flat {{ border: none; background: transparent; color: {k}; }}
QLineEdit {{ background: {p}; border: 1px solid {b}; border-radius: 6px; padding: 5px 8px; }} QLineEdit:focus {{ border-color: {k}; }} QComboBox {{ padding: 4px 8px; }}
QListWidget, QTableView, QTreeWidget, QPlainTextEdit {{ background: {p}; border: 1px solid {b}; border-radius: 6px; }} QTableView::item {{ padding: 0 6px; }}
QHeaderView::section {{ background: {f}; color: {s}; border: none; border-bottom: 1px solid {b}; padding: 7px 8px; font-weight: 600; }} QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ padding: 7px 14px; color: {s}; border-bottom: 2px solid transparent; }} QTabBar::tab:selected {{ color: {t}; border-bottom-color: {k}; }}
QLabel#totales, QLabel#titulo {{ font-weight: 600; }} QLabel#vacio {{ color: {s}; }} QSplitter::handle {{ background: transparent; height: 8px; }}'''.format(**c))

def main():
    app = QApplication(sys.argv); app.setApplicationName(NOMBRE); estilo(app); v = Ventana(); v.show(); return app.exec()
