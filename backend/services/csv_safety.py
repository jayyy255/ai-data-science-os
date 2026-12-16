"""Neutralise spreadsheet formulas in CSV files the platform hands back to users.

A cell such as ``=HYPERLINK(...)`` or ``=cmd|' /C calc'!A0`` runs as a formula when the export is
opened in Excel or Sheets (CSV injection). Following OWASP, text cells that start with = + - @ or a
tab/carriage return get a leading apostrophe, which spreadsheets display as plain text. Numbers such
as -3.5 or +1 are left alone.
"""
import csv
import io

TRIGGERS = ('=', '+', '-', '@', '\t', '\r')


def _is_number(cell):
    try:
        float(cell)
        return True
    except ValueError:
        return False


def escape_cell(cell):
    if cell and cell.startswith(TRIGGERS) and not _is_number(cell):
        return "'" + cell
    return cell


def safe_csv(data: bytes) -> bytes:
    for encoding in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    out = io.StringIO()
    writer = csv.writer(out, lineterminator='\n')
    for row in csv.reader(io.StringIO(text, newline='')):
        writer.writerow([escape_cell(cell) for cell in row])
    return out.getvalue().encode('utf-8')
