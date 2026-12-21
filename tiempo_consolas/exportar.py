"""Exporta el resultado a Excel: Juegos, Resumen, Partidas y Notas."""
import datetime as dt
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L

AZUL = PatternFill('solid', fgColor='1F3864'); COLOR = {'Confirmado': 'C6EFCE', 'Muy probable': 'E2EFDA', 'Probable': 'FFF2CC', 'Dudoso': 'F8CBAD'}
NOTAS = ['*Cómo leer este libro',
    'Juegos: una fila por juego y consola. El tiempo es el de la partida o el registro más largo; nunca se suman.',
    'Partidas: todo lo encontrado, con la ruta de cada partida.',
    'Resumen: se calcula con fórmulas a partir de la hoja Juegos.',
    '*De dónde sale el tiempo',
    'De la propia partida (texto que escribe el juego o contador interno) o del registro de actividad de la consola o del emulador. Si un juego no guarda su tiempo, la celda queda vacía.',
    'Las partidas perdidas o empezadas de nuevo no cuentan, así que el tiempo real puede ser mayor.',
    '*Fiabilidad',
    'Confirmado: lo escribe el juego, es un formato documentado o lo da un registro de actividad.',
    'Muy probable / Probable: el contador encaja, pero no se ha comprobado dentro del juego.',
    'Dudoso: puede ser otro dato. El Resumen da las horas con y sin estos.',
    '*Arranques y fechas',
    'PS2 anota los arranques en la tarjeta (63 como máximo), también de discos de PS1. Las demás consolas solo los dan en su registro de actividad.',
    'La última vez jugado es la del registro o la del último guardado. Si muchos juegos comparten la misma hora, es la fecha de una copia y no se usa.']

def _txt(x): return ILLEGAL_CHARACTERS_RE.sub(' ', x)[:32000] if isinstance(x, str) else x
def _seguro(x):
    """Un texto que empieza por = no debe convertirse en fórmula."""
    x = _txt(x); return "'" + x if isinstance(x, str) and x[:1] == '=' else x or None
def _t(s): return dt.timedelta(seconds=s) if s else None

def exportar(juegos, destino, perfiles=''):
    wb = Workbook(); wj = wb.active; wj.title = 'Juegos'; wr = wb.create_sheet('Resumen'); wp = wb.create_sheet('Partidas'); wn = wb.create_sheet('Notas')
    F = lambda **k: Font(name='Arial', size=10, **k)
    def hoja(w, cab, anchos, filas, tiempos='', fechas='', largo=99):
        w.append(cab)
        for r in filas: w.append([_seguro(x) for x in r])
        for i, a in enumerate(anchos, 1): w.column_dimensions[L(i)].width = a
        for fila in w.iter_rows(min_row=2):
            for c in fila:
                c.font = F(); c.alignment = Alignment(vertical='top', wrap_text=c.column >= largo, horizontal='left' if c.column == 1 else None)
                if c.column_letter in tiempos: c.number_format = '[h]:mm:ss'
                if c.column_letter in fechas: c.number_format = 'dd/mm/yyyy'
        for c in w[1]: c.font = F(bold=True, color='FFFFFF'); c.fill = AZUL; c.alignment = Alignment(wrap_text=True, vertical='center')
        w.row_dimensions[1].height = 32; w.freeze_panes = 'B2'
    hoja(wj, ['Juego', 'Consola', 'Tiempo de juego', 'Fiabilidad', 'Arranques en consola', 'Arranques en emulador', 'Última vez jugado', 'Dónde se jugó', 'Partidas', 'ID del juego', 'Perfil (tiempo de cada uno)', 'Tarjeta u origen', 'Observaciones'],
         [46, 18, 12, 14, 11, 11, 13, 20, 9, 24, 40, 44, 60],
         ([j.titulo, j.consola, _t(j.tiempo), j.fiabilidad, j.veces_en('Consola'), j.veces_en('Emulador'), j.ultima, j.origen, j.guardados, j.ids, j.perfiles, j.soportes, j.notas] for j in juegos), 'C', 'G', 11)
    hoja(wp, ['Juego', 'Consola', 'Tiempo de juego', 'Fiabilidad', 'Arranques', 'Fecha', '¿Fecha de juego?', 'Dónde se jugó', 'Tipo', 'ID del juego', 'Perfil', 'Tarjeta u origen', 'Texto de la partida', 'Cómo se obtuvo el tiempo', 'Observaciones', 'Ruta', 'Otras copias'],
         [46, 18, 12, 14, 10, 12, 11, 12, 11, 20, 24, 30, 50, 40, 40, 60, 9],
         ([p.titulo, p.consola, _t(p.tiempo), p.fiabilidad, p.veces, p.ultima, None if not p.ultima else 'Sí' if p.fecha_fiable else 'No, copia', p.origen, 'Registro' if p.registro else 'Partida', p.id, p.persona, p.soporte, p.nombre, p.metodo if p.tiempo else '', p.nota, p.ruta, len(p.copias)]
          for j in juegos for p in j.partidas), 'C', 'F', 13)
    cons = sorted({j.consola for j in juegos}, key=str.casefold); n = max(len(juegos) + 1, 2); R = lambda c: f'Juegos!${c}$2:${c}${n}'
    hoja(wr, ['Consola', 'Juegos', 'Con tiempo', 'Horas totales', 'Horas sin contar las dudosas', 'Con fecha'], [20, 10, 12, 14, 18, 12], [])
    for i, c in enumerate(cons, 2):
        wr.append([c, f'=COUNTIFS({R("B")},A{i})', f'=COUNTIFS({R("B")},A{i},{R("C")},">0")', f'=SUMIFS({R("C")},{R("B")},A{i})', f'=SUMIFS({R("C")},{R("B")},A{i},{R("D")},"<>Dudoso")', f'=COUNTIFS({R("B")},A{i},{R("G")},">0")'])
    f = len(cons) + 2; wr.append(['Total'] + [f'=SUM({c}2:{c}{f-1})' if cons else 0 for c in 'BCDEF'])
    for fila in wr.iter_rows(min_row=2):
        for c in fila:
            c.font = F(bold=c.row == f)
            if c.column_letter in 'DE': c.number_format = '[h]:mm:ss'
    wn.column_dimensions['A'].width = 120
    for x in NOTAS + ['*Perfiles', 'Xbox 360, PS3 y Wii U guardan de qué usuario es cada partida. Las demás consolas no, y esas filas van sin perfil.', f'Perfiles incluidos en este libro: {perfiles or "todos"}.', f'Exportado el {dt.datetime.now():%d/%m/%Y a las %H:%M}.']:
        wn.append([x.lstrip('*')]); c = wn.cell(wn.max_row, 1); c.font = F(bold=x[0] == '*'); c.alignment = Alignment(wrap_text=True, vertical='top')
    for w in (wj, wp):
        w.auto_filter.ref = f'A1:{L(w.max_column)}{max(w.max_row, 2)}'
        for v, col in COLOR.items(): w.conditional_formatting.add(f'D2:D{max(w.max_row, 2)}', FormulaRule(formula=[f'$D2="{v}"'], fill=PatternFill('solid', bgColor=col)))
        w.page_setup.orientation = 'landscape'; w.page_setup.fitToHeight = 0; w.sheet_properties.pageSetUpPr.fitToPage = True
    wb.calculation.fullCalcOnLoad = True
    wb.save(destino)
