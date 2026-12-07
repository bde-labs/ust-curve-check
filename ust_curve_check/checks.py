from decimal import Decimal
from typing import List, Optional, Tuple
from .load import FED, TREASURY, InputError, parse_table, quote, read_rows
from .model import Finding, Report
from .tenors import GAPS, STARTS, TENORS


def check_files(files: List[Tuple[str, bytes]], against: Optional[Tuple[str, bytes]] = None) -> Report:
    report = Report(files=len(files))
    tables = []
    directions = []
    def add(name, where, check, severity, message):
        report.findings.append(Finding(name, where, check, severity, message))
    for name, data in files + ([against] if against is not None else []):
        try:
            rows = read_rows(data)
        except InputError as exc:
            exc.file = name
            raise
        findings, table = parse_table(name, rows)
        report.findings.extend(findings)
        tables.append(table)
        if table is None:
            directions.append(None)
            continue
        message = '%s layout, %d tenors: %s' % (table.layout, len(table.tenors), ', '.join(table.tenors))
        if table.layout == TREASURY:
            for cell in rows[0][1:]:
                if cell.casefold() == '1.5 month':
                    message += '; %s is read as 1.5 mo' % quote(cell)
        add(name, '-', 'columns', 'info', message)
        days = [row.day for row in table.rows]
        for day in days:
            if day.weekday() >= 5:
                add(name, day.isoformat(), 'weekend', 'error', '%s is a %s; the curve is published on weekdays only' % (day.isoformat(), ('Saturday', 'Sunday')[day.weekday() - 5]))
        direction = None
        if len(days) == 1:
            message = 'one row: %s' % days[0].isoformat()
        else:
            tail = '%d rows, %s to %s' % (len(days), min(days).isoformat(), max(days).isoformat())
            if all(a <= b for a, b in zip(days, days[1:])):
                direction = 'oldest first'
            elif all(a >= b for a, b in zip(days, days[1:])):
                direction = 'newest first'
            message = direction + ': ' + tail if direction else 'rows are neither oldest first nor newest first (%s)' % tail
        add(name, '-', 'order' if len(days) == 1 or direction else 'order-mixed', 'info' if len(days) == 1 or direction else 'warning', message)
        directions.append(direction)
    if any(t is None for t in tables):
        return report
    mine_tables = tables[:len(files)]
    report.rows = sum(len(t.rows) for t in mine_tables)
    def merge(group):
        result = {}
        for table in group:
            for row in table.rows:
                if row.day in result:
                    first_table, first_row = result[row.day]
                    add(table.name, row.day.isoformat(), 'dup-date', 'error', 'row%d repeats a date already in %s row%d; the first one is kept' % (row.number, first_table.name, first_row.number))
                else:
                    result[row.day] = (table, row)
        return result
    mine = merge(mine_tables)
    first_direction = None
    first_name = None
    for table, direction in zip(mine_tables, directions):
        if direction and first_direction is None:
            first_direction, first_name = direction, table.name
        elif direction and direction != first_direction:
            add(table.name, '-', 'order-mixed', 'warning', '%s here but %s in %s; merge the files by date and header name, not by position' % (direction, first_direction, first_name))
    theirs = merge([tables[-1]]) if against is not None else {}
    zeros = {}
    for day in sorted(mine):
        table, row = mine[day]
        where = day.isoformat()
        if all(value is None for value in row.cells.values()):
            if table.layout == FED and day.weekday() < 5:
                add(table.name, where, 'holiday-row', 'info', "every cell is ND, a holiday row; Treasury's yearly files leave such dates out")
            else:
                add(table.name, where, 'row-all-blank', 'warning', 'every yield cell is blank; a loader that forward-fills turns this row into a copy of the day before')
            continue
        for tenor in TENORS:
            if tenor not in row.cells:
                continue
            value = row.cells[tenor]
            window = None
            if tenor in STARTS and day < STARTS[tenor][0]:
                start, note = STARTS[tenor]
                window = 'before %s (%s)' % (start.isoformat(), note)
            elif tenor in GAPS and GAPS[tenor][0] <= day <= GAPS[tenor][1]:
                a, b = GAPS[tenor]
                window = "inside the %s to %s gap (Treasury's series note)" % (a.isoformat(), b.isoformat())
            if value is None:
                if not window:
                    add(table.name, where, 'blank-unexpected', 'warning', '%s has no value and no Treasury series note explains it' % tenor)
                continue
            if window:
                add(table.name, where, 'value-in-gap', 'error', '%s has a value (%s) %s' % (tenor, value, window))
            number = Decimal(value)
            if number < 0:
                add(table.name, where, 'negative', 'error', '%s yield %s is below zero; Treasury floors its par yields at zero' % (tenor, value))
            if number == 0:
                counts = zeros.setdefault(table.name, {})
                counts[tenor] = counts.get(tenor, 0) + 1
            if '.' in value and len(value.split('.')[1]) > 2:
                add(table.name, where, 'format', 'warning', '%s yield %s has more than two decimals' % (tenor, value))
    for table in mine_tables:
        counts = zeros.pop(table.name, {})
        if counts:
            add(table.name, '-', 'zero', 'info', '%d yields are exactly zero (%s); Treasury floors its par yields at zero, so zero is a value, not an error' % (sum(counts.values()), ', '.join('%s %d' % (t, counts[t]) for t in TENORS if t in counts)))
    if against is None:
        return report
    name = against[0]
    mine = {day: pair for day, pair in mine.items() if any(v is not None for v in pair[1].cells.values())}
    theirs = {day: pair for day, pair in theirs.items() if any(v is not None for v in pair[1].cells.values())}
    if not mine or not theirs:
        add(name, '-', 'compared', 'info', 'nothing to compare: one side has no yields')
        return report
    low, high = max(min(mine), min(theirs)), min(max(mine), max(theirs))
    if low > high:
        add(name, '-', 'compared', 'info', 'the date ranges do not overlap (files %s to %s, %s %s to %s)' % (min(mine), max(mine), name, min(theirs), max(theirs)))
        return report
    both = sorted(set(mine) & set(theirs))
    count = 0
    for day in both:
        table, row = mine[day]
        other = theirs[day][1]
        for tenor in TENORS:
            a, b = row.cells.get(tenor), other.cells.get(tenor)
            if a is not None and b is not None:
                count += 1
                if Decimal(a) != Decimal(b):
                    add(table.name, day.isoformat(), 'mismatch', 'error', '%s is %s here and %s in %s' % (tenor, a, b, name))
    add(name, '-', 'compared', 'info', '%d dates in both from %s to %s, %d yields compared' % (len(both), low, high, count))
    for own, other, check, description in ((mine, theirs, 'only-in-files', 'in the files but not in ' + name), (theirs, mine, 'only-in-against', 'in ' + name + ' but not in the files')):
        dates = sorted(d for d in own if low <= d <= high and d not in other)
        if dates:
            listing = ', '.join(d.isoformat() for d in dates[:5]) + (', ...' if len(dates) > 5 else '')
            add(name, '-', check, 'info', '%d dates from %s to %s have yields %s: %s' % (len(dates), low, high, description, listing))
    return report
