"""Exports the result to Excel: Games, Summary, Saves and Notes."""
import datetime as dt
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter as L

BLUE = PatternFill('solid', fgColor='1F3864'); COLOR = {'Confirmed': 'C6EFCE', 'Very likely': 'E2EFDA', 'Likely': 'FFF2CC', 'Doubtful': 'F8CBAD'}
NOTES = ['*How to read this workbook',
    'Games: one row per game and console. The time is that of its longest save or record; they are never added up.',
    'Saves: everything found, with the path of each save.',
    'Summary: calculated with formulas from the Games sheet.',
    '*Where the time comes from',
    'From the save itself (text written by the game or an internal counter) or from the activity log of the console or emulator. If a game doesn\'t store its time, the cell is left empty.',
    'Lost or restarted saves don\'t count, so the real time may be higher.',
    '*Reliability',
    'Confirmed: written by the game, a documented format, or given by an activity log.',
    'Very likely / Likely: the counter fits, but it hasn\'t been checked inside the game.',
    'Doubtful: it could be something else. The Summary gives the hours with and without these.',
    '*Launches and dates',
    'The PS2 records launches on the memory card (63 at most), PS1 discs included. Other consoles only give them in their activity log.',
    'Last played is the date of the record or of the last save. If many games share the same time, it is the date of a copy and isn\'t used.']

def _txt(x): return ILLEGAL_CHARACTERS_RE.sub(' ', x)[:32000] if isinstance(x, str) else x
def _safe(x):
    """Text starting with = must not become a formula."""
    x = _txt(x); return "'" + x if isinstance(x, str) and x[:1] == '=' else x or None
def _t(s): return dt.timedelta(seconds=s) if s else None

def export(games, target, profiles=''):
    wb = Workbook(); wj = wb.active; wj.title = 'Games'; wr = wb.create_sheet('Summary'); wp = wb.create_sheet('Saves'); wn = wb.create_sheet('Notes')
    F = lambda **k: Font(name='Arial', size=10, **k)
    def sheet(w, headers, widths, rows, time_cols='', dates='', wrap_from=99):
        w.append(headers)
        for r in rows: w.append([_safe(x) for x in r])
        for i, a in enumerate(widths, 1): w.column_dimensions[L(i)].width = a
        for line in w.iter_rows(min_row=2):
            for c in line:
                c.font = F(); c.alignment = Alignment(vertical='top', wrap_text=c.column >= wrap_from, horizontal='left' if c.column == 1 else None)
                if c.column_letter in time_cols: c.number_format = '[h]:mm:ss'
                if c.column_letter in dates: c.number_format = 'yyyy-mm-dd'
        for c in w[1]: c.font = F(bold=True, color='FFFFFF'); c.fill = BLUE; c.alignment = Alignment(wrap_text=True, vertical='center')
        w.row_dimensions[1].height = 32; w.freeze_panes = 'B2'
    sheet(wj, ['Game', 'Console', 'Play time', 'Reliability', 'Console launches', 'Emulator launches', 'Last played', 'Played on', 'Saves', 'Game ID', 'Profile (time of each)', 'Card or source', 'Notes'],
         [46, 18, 12, 14, 11, 11, 13, 20, 9, 24, 40, 44, 60],
         ([j.title, j.console, _t(j.seconds), j.reliability, j.launches_in('Console'), j.launches_in('Emulator'), j.last_played, j.origin, j.save_count, j.ids, j.profiles, j.sources, j.notes] for j in games), 'C', 'G', 11)
    sheet(wp, ['Game', 'Console', 'Play time', 'Reliability', 'Launches', 'Date', 'Play date?', 'Played on', 'Type', 'Game ID', 'Profile', 'Card or source', 'Save text', 'How the time was obtained', 'Notes', 'Path', 'Other copies'],
         [46, 18, 12, 14, 10, 12, 11, 12, 11, 20, 24, 30, 50, 40, 40, 60, 9],
         ([p.title, p.console, _t(p.seconds), p.reliability, p.launches, p.last_played, None if not p.last_played else 'Yes' if p.date_reliable else 'No, copy', p.origin, 'Record' if p.record else 'Save', p.id, p.person, p.source, p.name, p.method if p.seconds else '', p.note, p.path, len(p.copies)]
          for j in games for p in j.saves), 'C', 'F', 13)
    consoles = sorted({j.console for j in games}, key=str.casefold); n = max(len(games) + 1, 2); R = lambda c: f'Games!${c}$2:${c}${n}'
    sheet(wr, ['Console', 'Games', 'With time', 'Total hours', 'Hours excluding doubtful', 'With date'], [20, 10, 12, 14, 18, 12], [])
    for i, c in enumerate(consoles, 2):
        wr.append([c, f'=COUNTIFS({R("B")},A{i})', f'=COUNTIFS({R("B")},A{i},{R("C")},">0")', f'=SUMIFS({R("C")},{R("B")},A{i})', f'=SUMIFS({R("C")},{R("B")},A{i},{R("D")},"<>Doubtful")', f'=COUNTIFS({R("B")},A{i},{R("G")},">0")'])
    f = len(consoles) + 2; wr.append(['Total'] + [f'=SUM({c}2:{c}{f-1})' if consoles else 0 for c in 'BCDEF'])
    for line in wr.iter_rows(min_row=2):
        for c in line:
            c.font = F(bold=c.row == f)
            if c.column_letter in 'DE': c.number_format = '[h]:mm:ss'
    wn.column_dimensions['A'].width = 120
    for x in NOTES + ['*Profiles', 'Xbox 360, PS3 and Wii U store which user each save belongs to. Other consoles don\'t, and those rows have no profile.', f'Profiles included in this workbook: {profiles or "all"}.', f'Exported on {dt.datetime.now():%Y-%m-%d at %H:%M}.']:
        wn.append([x.lstrip('*')]); c = wn.cell(wn.max_row, 1); c.font = F(bold=x[0] == '*'); c.alignment = Alignment(wrap_text=True, vertical='top')
    for w in (wj, wp):
        w.auto_filter.ref = f'A1:{L(w.max_column)}{max(w.max_row, 2)}'
        for v, col in COLOR.items(): w.conditional_formatting.add(f'D2:D{max(w.max_row, 2)}', FormulaRule(formula=[f'$D2="{v}"'], fill=PatternFill('solid', bgColor=col)))
        w.page_setup.orientation = 'landscape'; w.page_setup.fitToHeight = 0; w.sheet_properties.pageSetUpPr.fitToPage = True
    wb.calculation.fullCalcOnLoad = True
    wb.save(target)
