import csv
import io
import json
import re
from datetime import datetime
from typing import List, Optional, Tuple
from .model import Finding, Row, Table
from .tenors import FED_CODES, FED_META, TREASURY_HEADERS

MAX_BYTES = 10_000_000
TREASURY = 'treasury'
FED = 'fed-h15'


class InputError(Exception):
    def __init__(self, message, file=''):
        super().__init__(message)
        self.message = message
        self.file = file


def read_rows(data: bytes) -> List[List[str]]:
    if len(data) > MAX_BYTES:
        raise InputError('larger than 10000000 bytes')
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        raise InputError('not UTF-8')
    if '\x00' in text:
        raise InputError('contains a NUL character')
    try:
        return list(csv.reader(io.StringIO(text, newline='')))
    except csv.Error:
        raise InputError('not a readable CSV file')


def quote(text):
    return json.dumps(text[:40])


def parse_table(name, rows) -> Tuple[List[Finding], Optional[Table]]:
    findings = []
    def error(where, message):
        findings.append(Finding(name, where, 'layout', 'error', message))
    if not rows or not rows[0]:
        error('row1', 'the first row is empty')
        return findings, None
    first = rows[0][0]
    if first.casefold() == 'date':
        layout, index = TREASURY, 0
    elif first == FED_META[0]:
        layout, index = FED, 5
        for i, expected in enumerate(FED_META[1:] + ('Time Period',), 1):
            cell = rows[i][0] if i < len(rows) and rows[i] else None
            actual = cell.rstrip(' ') if cell is not None and i < 5 else cell
            if actual != expected:
                error('row%d' % (i + 1), 'expected first cell %s in the Fed H.15 layout, found %s' % (quote(expected), quote(cell) if cell is not None else 'nothing'))
        if findings:
            return findings, None
    else:
        error('row1', 'first cell %s is neither "Date" (Treasury) nor "Series Description" (Fed H.15)' % quote(first))
        return findings, None
    header = rows[index]
    tenors = []
    for cell in header[1:]:
        tenor = TREASURY_HEADERS.get(cell.casefold()) if layout == TREASURY else FED_CODES.get(cell)
        if tenor is None:
            error('row%d' % (index + 1), 'column %s is not a known %s' % (quote(cell), 'tenor' if layout == TREASURY else 'H.15 series code'))
        elif tenor in tenors:
            error('row%d' % (index + 1), 'column %s repeats tenor %s' % (quote(cell), tenor))
        else:
            tenors.append(tenor)
    if not findings and not tenors:
        error('row%d' % (index + 1), 'the header has no tenor columns')
    if findings:
        return findings, None
    table = Table(name, layout, tuple(tenors))
    for number, row in enumerate(rows[index + 1:], index + 2):
        where = 'row%d' % number
        if len(row) != len(header):
            error(where, 'expected %d fields, found %d' % (len(header), len(row)))
            continue
        pattern, fmt, label = (r'[0-9]{2}/[0-9]{2}/[0-9]{4}', '%m/%d/%Y', 'MM/DD/YYYY') if layout == TREASURY else (r'[0-9]{4}-[0-9]{2}-[0-9]{2}', '%Y-%m-%d', 'YYYY-MM-DD')
        try:
            if not re.fullmatch(pattern, row[0]):
                raise ValueError()
            day = datetime.strptime(row[0], fmt).date()
        except ValueError:
            error(where, 'date %s is not a valid %s date' % (quote(row[0]), label))
            continue
        cells = {}
        for tenor, value in zip(tenors, row[1:]):
            if value == ('' if layout == TREASURY else 'ND'):
                cells[tenor] = None
            elif re.fullmatch(r'-?[0-9]{1,3}(?:\.[0-9]{1,6})?', value):
                cells[tenor] = value
            else:
                error(where, '%s value %s is not a number%s' % (tenor, quote(value), ' or ND' if layout == FED else ''))
                break
        else:
            table.rows.append(Row(number, day, cells))
    if findings:
        return findings, None
    if not table.rows:
        error('-', 'the file has no data rows')
        return findings, None
    return findings, table
