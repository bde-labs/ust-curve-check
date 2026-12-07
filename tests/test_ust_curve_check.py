import io
import json
import unittest
from datetime import date, timedelta

from ust_curve_check.checks import check_files
from ust_curve_check.cli import FOOTER, USAGE, main
from ust_curve_check.load import MAX_BYTES, InputError

YEARLY = ["1 Mo", "1.5 Month", "2 Mo", "3 Mo", "4 Mo", "6 Mo", "1 Yr", "2 Yr", "3 Yr",
          "5 Yr", "7 Yr", "10 Yr", "20 Yr", "30 Yr"]
ARCHIVE = ["1 mo", "2 mo", "3 mo", "4 mo", "6 mo", "1 yr", "2 yr", "3 yr", "5 yr", "7 yr",
           "10 yr", "20 yr", "30 yr"]
FED = ["RIFLGFCM01_N.B", "RIFLGFCM03_N.B", "RIFLGFCM06_N.B", "RIFLGFCY01_N.B",
       "RIFLGFCY02_N.B", "RIFLGFCY03_N.B", "RIFLGFCY05_N.B", "RIFLGFCY07_N.B",
       "RIFLGFCY10_N.B", "RIFLGFCY20_N.B", "RIFLGFCY30_N.B"]
FED_INDEX = [0, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13]
DAYS = [date(2026, 3, 2) + timedelta(days=n) for n in (0, 1, 2, 3, 4, 7, 8, 9, 10, 11)]


def us(day):
    return "%02d/%02d/%04d" % (day.month, day.day, day.year)


def yields(i):
    return ["%d.%02d" % divmod(400 + 5 * t + i, 100) for t in range(14)]


def to_csv(lines):
    return ("\n".join(lines) + "\n").encode("utf-8")


def yearly_rows(days=DAYS):
    return [",".join([us(d)] + yields(i)) for i, d in reversed(list(enumerate(days)))]


def yearly(rows=None, header=None):
    head = "Date," + ",".join(header or YEARLY)
    return to_csv([head] + (yearly_rows() if rows is None else rows))


def archive(rows):
    return to_csv(["date," + ",".join(ARCHIVE)] + rows)


def archive_row(day, blank=(), values=None):
    cells = dict((t, "2.0") for t in ARCHIVE)
    for t in blank:
        cells[t] = ""
    cells.update(values or {})
    return ",".join([us(day)] + [cells[t] for t in ARCHIVE])


def fed_rows(days=DAYS):
    return [",".join([d.isoformat()] + [yields(i)[k] for k in FED_INDEX])
            for i, d in enumerate(days)]


def fed(rows=None, meta=None):
    head = meta or ["Series Description", "Unit:", "Multiplier:", "Currency:",
                    "Unique Identifier: "]
    lines = [head[0] + "," + ",".join("yield %d" % i for i in range(11)),
             head[1] + "," + ",".join(["Percent:_Per_Year"] * 11),
             head[2] + "," + ",".join(["1"] * 11),
             head[3] + "," + ",".join(["NA"] * 11),
             head[4] + "," + ",".join("H15/H15/" + c for c in FED),
             "Time Period," + ",".join(FED)]
    return to_csv(lines + (fed_rows() if rows is None else rows))


def ids(report, skip=("columns", "order")):
    return [(f.file, f.where, f.check_id) for f in report.findings if f.check_id not in skip]


def msg(report, check_id):
    return [f.message for f in report.findings if f.check_id == check_id]


def run(argv, files):
    out, err = io.StringIO(), io.StringIO()

    def reader(path):
        if path not in files:
            raise OSError(path)
        return files[path]

    code = main(argv, out, err, reader=reader)
    return code, out.getvalue(), err.getvalue()


class LayoutTests(unittest.TestCase):
    def test_yearly_file_clean(self):
        r = check_files([("y.csv", yearly())])
        self.assertEqual([(f.where, f.check_id, f.severity) for f in r.findings],
                         [("-", "columns", "info"), ("-", "order", "info")])
        self.assertEqual(r.findings[0].message,
                         "treasury layout, 14 tenors: 1 mo, 1.5 mo, 2 mo, 3 mo, 4 mo, 6 mo, "
                         "1 yr, 2 yr, 3 yr, 5 yr, 7 yr, 10 yr, 20 yr, 30 yr; "
                         "\"1.5 Month\" is read as 1.5 mo")
        self.assertEqual(r.findings[1].message, "newest first: 10 rows, 2026-03-02 to 2026-03-13")
        self.assertEqual((r.files, r.rows, r.has_error), (1, 10, False))

    def test_archive_header_lower_case(self):
        r = check_files([("a.csv", archive([archive_row(d) for d in DAYS]))])
        self.assertEqual(ids(r), [])
        self.assertEqual(msg(r, "columns"), [
            "treasury layout, 13 tenors: 1 mo, 2 mo, 3 mo, 4 mo, 6 mo, 1 yr, 2 yr, 3 yr, "
            "5 yr, 7 yr, 10 yr, 20 yr, 30 yr"])
        self.assertEqual(msg(r, "order"), ["oldest first: 10 rows, 2026-03-02 to 2026-03-13"])

    def test_fed_file_with_holiday_row(self):
        rows = fed_rows()
        rows[4] = DAYS[4].isoformat() + "," + ",".join(["ND"] * 11)
        r = check_files([("f.csv", fed(rows))])
        self.assertEqual(ids(r), [("f.csv", "2026-03-06", "holiday-row")])
        self.assertEqual(msg(r, "holiday-row"), [
            "every cell is ND, a holiday row; Treasury's yearly files leave such dates out"])
        self.assertEqual(msg(r, "columns"), [
            "fed-h15 layout, 11 tenors: 1 mo, 3 mo, 6 mo, 1 yr, 2 yr, 3 yr, 5 yr, 7 yr, "
            "10 yr, 20 yr, 30 yr"])
        self.assertEqual(r.rows, 10)

    def test_unknown_first_cell_stops(self):
        r = check_files([("y.csv", yearly().replace(b"Date,", b"Day,", 1))])
        self.assertEqual(ids(r), [("y.csv", "row1", "layout")])
        self.assertEqual(msg(r, "layout"), [
            "first cell \"Day\" is neither \"Date\" (Treasury) nor \"Series Description\" (Fed H.15)"])
        self.assertEqual(r.rows, 0)

    def test_renamed_tenor_header(self):
        header = list(YEARLY)
        header[2] = "2 Months"
        r = check_files([("y.csv", yearly(header=header))])
        self.assertEqual(ids(r), [("y.csv", "row1", "layout")])
        self.assertEqual(msg(r, "layout"), ["column \"2 Months\" is not a known tenor"])

    def test_repeated_tenor(self):
        header = list(YEARLY)
        header[2] = "1.5 Mo"
        r = check_files([("y.csv", yearly(header=header))])
        self.assertEqual(msg(r, "layout"), ["column \"1.5 Mo\" repeats tenor 1.5 mo"])

    def test_row_layout_errors(self):
        rows = yearly_rows()
        rows[0] = rows[0].rsplit(",", 1)[0]
        rows[1] = rows[1].replace(us(DAYS[8]), "2026-03-12")
        rows[2] = rows[2].replace(us(DAYS[7]), "02/30/2026")
        rows[3] = rows[3].replace(",4.06,", ",4.1e0,", 1)
        rows[4] = rows[4].replace(",4.05,", ",ND,", 1)
        rows[5] = rows[5].replace(",4.04,", ",+4.04,", 1)
        r = check_files([("y.csv", yearly(rows))])
        self.assertEqual(ids(r), [("y.csv", "row%d" % n, "layout") for n in (2, 3, 4, 5, 6, 7)])
        self.assertEqual(msg(r, "layout"), [
            "expected 15 fields, found 14",
            "date \"2026-03-12\" is not a valid MM/DD/YYYY date",
            "date \"02/30/2026\" is not a valid MM/DD/YYYY date",
            "1 mo value \"4.1e0\" is not a number",
            "1 mo value \"ND\" is not a number",
            "1 mo value \"+4.04\" is not a number"])

    def test_fed_layout_errors(self):
        meta = ["Series Description", "Units:", "Multiplier:", "Currency:", "Unique Identifier:"]
        r = check_files([("f.csv", fed(meta=meta))])
        self.assertEqual(ids(r), [("f.csv", "row2", "layout")])
        self.assertEqual(msg(r, "layout"), [
            "expected first cell \"Unit:\" in the Fed H.15 layout, found \"Units:\""])
        r = check_files([("f.csv", fed().split(b"\n", 5)[5].replace(b"Time Period", b"Date", 1))])
        self.assertEqual(ids(r)[0], ("f.csv", "row1", "layout"))
        rows = fed_rows()
        rows[0] = rows[0].replace(",4.00,", ",,", 1)
        r = check_files([("f.csv", fed(rows))])
        self.assertEqual(msg(r, "layout"), ["1 mo value \"\" is not a number or ND"])
        r = check_files([("f.csv", to_csv(["Series Description,x", "Unit:,x"]))])
        self.assertEqual(msg(r, "layout"), [
            "expected first cell \"Multiplier:\" in the Fed H.15 layout, found nothing",
            "expected first cell \"Currency:\" in the Fed H.15 layout, found nothing",
            "expected first cell \"Unique Identifier:\" in the Fed H.15 layout, found nothing",
            "expected first cell \"Time Period\" in the Fed H.15 layout, found nothing"])

    def test_empty_header_only_and_no_tenors(self):
        cases = [
            (b"", "row1", "the first row is empty"),
            (yearly(rows=[]), "-", "the file has no data rows"),
            (to_csv(["Date", "03/02/2026"]), "row1", "the header has no tenor columns"),
        ]
        for data, where, message in cases:
            r = check_files([("y.csv", data)])
            self.assertEqual([(f.where, f.check_id, f.message) for f in r.findings],
                             [(where, "layout", message)])

    def test_input_errors(self):
        cases = [
            (b"\xff\xfe", "not UTF-8"),
            (b"a\x00b", "contains a NUL character"),
            (b"x" * (MAX_BYTES + 1), "larger than 10000000 bytes"),
            (b"a" * 140000, "not a readable CSV file"),
        ]
        for data, message in cases:
            with self.assertRaises(InputError) as ctx:
                check_files([("ok.csv", yearly()), ("b.csv", data)])
            self.assertEqual((ctx.exception.file, ctx.exception.message), ("b.csv", message))


class DateTests(unittest.TestCase):
    def test_dup_date_in_one_file(self):
        rows = yearly_rows()
        rows.insert(1, rows[0])
        r = check_files([("y.csv", yearly(rows))])
        self.assertEqual(ids(r), [("y.csv", "2026-03-13", "dup-date")])
        self.assertEqual(msg(r, "dup-date"), [
            "row3 repeats a date already in y.csv row2; the first one is kept"])
        self.assertEqual(r.rows, 11)

    def test_dup_date_across_files(self):
        r = check_files([("a.csv", yearly()), ("b.csv", yearly(yearly_rows()[:1]))])
        self.assertEqual(ids(r), [("b.csv", "2026-03-13", "dup-date")])
        self.assertEqual(msg(r, "dup-date"), [
            "row2 repeats a date already in a.csv row2; the first one is kept"])
        self.assertEqual(msg(r, "order"), ["newest first: 10 rows, 2026-03-02 to 2026-03-13",
                                           "one row: 2026-03-13"])

    def test_weekend(self):
        rows = yearly_rows()
        rows[0] = rows[0].replace(us(DAYS[9]), "03/15/2026")
        r = check_files([("y.csv", yearly(rows))])
        self.assertEqual(ids(r), [("y.csv", "2026-03-15", "weekend")])
        self.assertEqual(msg(r, "weekend"), [
            "2026-03-15 is a Sunday; the curve is published on weekdays only"])

    def test_order_mixed_within_file(self):
        rows = yearly_rows()
        rows[0], rows[5] = rows[5], rows[0]
        r = check_files([("y.csv", yearly(rows))])
        self.assertEqual(ids(r, skip=("columns",)), [("y.csv", "-", "order-mixed")])
        self.assertEqual(r.findings[1].severity, "warning")
        self.assertEqual(msg(r, "order-mixed"), [
            "rows are neither oldest first nor newest first (10 rows, 2026-03-02 to 2026-03-13)"])

    def test_order_mixed_across_files(self):
        old = archive([archive_row(d) for d in DAYS[:5]])
        new = yearly(yearly_rows()[:5])
        r = check_files([("old.csv", old), ("new.csv", new)])
        self.assertEqual(ids(r), [("new.csv", "-", "order-mixed")])
        self.assertEqual(msg(r, "order-mixed"), [
            "newest first here but oldest first in old.csv; merge the files by date and header "
            "name, not by position"])


class WindowTests(unittest.TestCase):
    def test_values_before_start_dates(self):
        rows = [archive_row(date(2018, 10, 12), blank=("2 mo", "4 mo")),
                archive_row(date(2018, 10, 15), blank=("4 mo",)),
                archive_row(date(2018, 10, 16), blank=("4 mo",)),
                archive_row(date(2022, 10, 18)),
                archive_row(date(2022, 10, 19))]
        r = check_files([("a.csv", archive(rows))])
        self.assertEqual(ids(r), [("a.csv", "2018-10-15", "value-in-gap"),
                                  ("a.csv", "2022-10-18", "value-in-gap")])
        self.assertEqual(msg(r, "value-in-gap"), [
            "2 mo has a value (2.0) before 2018-10-16 (Treasury's series note)",
            "4 mo has a value (2.0) before 2022-10-19 (Treasury's series note)"])
        rows = [",".join([d] + ["4.00"] * 14) for d in ("02/18/2025", "02/14/2025")]
        r = check_files([("y.csv", yearly(rows))])
        self.assertEqual(msg(r, "value-in-gap"), [
            "1.5 mo has a value (4.00) before 2025-02-18 (Treasury's series note)"])

    def test_20_and_30_year_gaps(self):
        both = ("1 mo", "2 mo", "4 mo")
        rows = [archive_row(date(1993, 9, 29), blank=both + ("20 yr",)),
                archive_row(date(1993, 9, 30), blank=both),
                archive_row(date(1993, 10, 1), blank=both),
                archive_row(date(2002, 2, 15), blank=("2 mo", "4 mo")),
                archive_row(date(2002, 2, 19), blank=("2 mo", "4 mo", "30 yr")),
                archive_row(date(2006, 2, 8), blank=("2 mo", "4 mo")),
                archive_row(date(2006, 2, 9), blank=("2 mo", "4 mo"))]
        r = check_files([("a.csv", archive(rows))])
        self.assertEqual(ids(r), [("a.csv", "1993-09-30", "value-in-gap"),
                                  ("a.csv", "2006-02-08", "value-in-gap")])
        self.assertEqual(msg(r, "value-in-gap"), [
            "20 yr has a value (2.0) inside the 1987-01-01 to 1993-09-30 gap (Treasury's series note)",
            "30 yr has a value (2.0) inside the 2002-02-18 to 2006-02-08 gap (Treasury's series note)"])

    def test_one_month_observed_start(self):
        rows = [archive_row(date(2001, 7, 30), blank=("2 mo", "4 mo")),
                archive_row(date(2001, 7, 31), blank=("2 mo", "4 mo"))]
        r = check_files([("a.csv", archive(rows))])
        self.assertEqual(msg(r, "value-in-gap"), [
            "1 mo has a value (2.0) before 2001-07-31 (the first value seen in Treasury's "
            "archive, not a published date)"])

    def test_blank_unexpected(self):
        rows = yearly_rows()
        rows[2] = rows[2].replace(",4.22,", ",,", 1)
        r = check_files([("y.csv", yearly(rows))])
        self.assertEqual(ids(r), [("y.csv", "2026-03-11", "blank-unexpected")])
        self.assertEqual(r.findings[2].severity, "warning")
        self.assertEqual(msg(r, "blank-unexpected"), [
            "3 mo has no value and no Treasury series note explains it"])

    def test_row_all_blank(self):
        rows = yearly_rows()
        rows[2] = us(DAYS[7]) + "," * 14
        r = check_files([("y.csv", yearly(rows))])
        self.assertEqual(ids(r), [("y.csv", "2026-03-11", "row-all-blank")])
        self.assertEqual(msg(r, "row-all-blank"), [
            "every yield cell is blank; a loader that forward-fills turns this row into a copy "
            "of the day before"])

    def test_fed_nd_cell_and_weekend_nd_row(self):
        rows = fed_rows()
        rows[0] = rows[0].replace(",4.15,", ",ND,", 1)
        rows.append("2026-03-14," + ",".join(["ND"] * 11))
        r = check_files([("f.csv", fed(rows))])
        self.assertEqual(ids(r), [("f.csv", "2026-03-14", "weekend"),
                                  ("f.csv", "2026-03-02", "blank-unexpected"),
                                  ("f.csv", "2026-03-14", "row-all-blank")])
        self.assertEqual(msg(r, "weekend"), [
            "2026-03-14 is a Saturday; the curve is published on weekdays only"])


class ValueTests(unittest.TestCase):
    def test_negative(self):
        rows = yearly_rows()
        rows[0] = rows[0].replace(",4.09,", ",-0.05,", 1)
        r = check_files([("y.csv", yearly(rows))])
        self.assertEqual(ids(r), [("y.csv", "2026-03-13", "negative")])
        self.assertEqual(msg(r, "negative"), [
            "1 mo yield -0.05 is below zero; Treasury floors its par yields at zero"])

    def test_zero_is_info_with_count(self):
        rows = yearly_rows()
        rows[0] = rows[0].replace(",4.09,", ",0.00,", 1)
        rows[1] = rows[1].replace(",4.23,", ",0.0,", 1)
        r = check_files([("y.csv", yearly(rows))])
        self.assertEqual(ids(r), [("y.csv", "-", "zero")])
        self.assertEqual(r.findings[2].severity, "info")
        self.assertEqual(msg(r, "zero"), [
            "2 yields are exactly zero (1 mo 1, 3 mo 1); Treasury floors its par yields at "
            "zero, so zero is a value, not an error"])
        self.assertFalse(r.has_error)

    def test_more_than_two_decimals(self):
        rows = yearly_rows()
        rows[0] = rows[0].replace(",4.09,", ",4.091,", 1)
        r = check_files([("y.csv", yearly(rows))])
        self.assertEqual(ids(r), [("y.csv", "2026-03-13", "format")])
        self.assertEqual(msg(r, "format"), ["1 mo yield 4.091 has more than two decimals"])


class CompareTests(unittest.TestCase):
    def test_against_unchanged(self):
        r = check_files([("y.csv", yearly())], ("f.csv", fed()))
        self.assertEqual(ids(r), [("f.csv", "-", "compared")])
        self.assertEqual(msg(r, "compared"), [
            "10 dates in both from 2026-03-02 to 2026-03-13, 110 yields compared"])
        self.assertEqual(r.files, 1)

    def test_against_changed_yield(self):
        rows = fed_rows()
        rows[3] = rows[3].replace(",4.18,", ",4.19,", 1).replace(",4.03,", ",4.030,", 1)
        r = check_files([("y.csv", yearly())], ("f.csv", fed(rows)))
        self.assertEqual(ids(r), [("y.csv", "2026-03-05", "mismatch"),
                                  ("f.csv", "-", "compared")])
        self.assertEqual(msg(r, "mismatch"), ["3 mo is 4.18 here and 4.19 in f.csv"])

    def test_against_only_in_counts(self):
        rows = fed_rows()
        rows[2] = DAYS[2].isoformat() + "," + ",".join(["ND"] * 11)
        del rows[5]
        rows.append("2026-03-16," + ",".join(["4.00"] * 11))
        treasury = yearly_rows()
        del treasury[7]
        r = check_files([("y.csv", yearly(treasury))], ("f.csv", fed(rows)))
        self.assertEqual(ids(r), [("f.csv", "-", "compared"),
                                  ("f.csv", "-", "only-in-files")])
        self.assertEqual(msg(r, "compared"), [
            "8 dates in both from 2026-03-02 to 2026-03-13, 88 yields compared"])
        self.assertEqual(msg(r, "only-in-files"), [
            "1 dates from 2026-03-02 to 2026-03-13 have yields in the files but not in f.csv: "
            "2026-03-09"])
        r = check_files([("y.csv", yearly(yearly_rows()[1:]))], ("f.csv", fed()))
        self.assertEqual(msg(r, "only-in-against"), [])
        r = check_files([("y.csv", yearly(yearly_rows()[:1] + yearly_rows()[2:]))],
                        ("f.csv", fed()))
        self.assertEqual(msg(r, "only-in-against"), [
            "1 dates from 2026-03-02 to 2026-03-13 have yields in f.csv but not in the files: "
            "2026-03-12"])

    def test_against_no_overlap(self):
        r = check_files([("y.csv", yearly(yearly_rows()[:2]))], ("f.csv", fed(fed_rows()[:2])))
        self.assertEqual(msg(r, "compared"), [
            "the date ranges do not overlap (files 2026-03-12 to 2026-03-13, f.csv 2026-03-02 "
            "to 2026-03-03)"])
        blank = [d.isoformat() + "," + ",".join(["ND"] * 11) for d in DAYS[:2]]
        r = check_files([("y.csv", yearly())], ("f.csv", fed(blank)))
        self.assertEqual(msg(r, "compared"), ["nothing to compare: one side has no yields"])

    def test_against_layout_error_stops(self):
        r = check_files([("y.csv", yearly())], ("f.csv", fed().replace(b"RIFLGFCY30", b"RIFLGFCY31")))
        self.assertEqual(ids(r), [("f.csv", "row6", "layout")])
        self.assertEqual(msg(r, "layout"), [
            "column \"RIFLGFCY31_N.B\" is not a known H.15 series code"])


class CliTests(unittest.TestCase):
    def test_text_output_and_exit_codes(self):
        rows = yearly_rows()
        rows[0] = rows[0].replace(",4.09,", ",-0.05,", 1)
        files = {"ok.csv": yearly(), "bad.csv": yearly(rows),
                 "warn.csv": yearly(yearly_rows()[:5] + [us(DAYS[4]) + "," * 14])}
        code, out, err = run(["ok.csv"], files)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.splitlines()[2:], [
            "result files=1 rows=10 errors=0 warnings=0 infos=2", FOOTER])
        self.assertEqual(run(["warn.csv"], files)[0], 0)
        code, out, _ = run(["bad.csv"], files)
        self.assertEqual(code, 1)
        self.assertEqual(out.splitlines()[2], "bad.csv 2026-03-13 negative error: 1 mo yield "
                         "-0.05 is below zero; Treasury floors its par yields at zero")
        self.assertEqual(out.splitlines()[3], "result files=1 rows=10 errors=1 warnings=0 infos=2")

    def test_usage_errors(self):
        cases = [
            ([], "give at least one FILE.csv"),
            (["--json"], "give at least one FILE.csv"),
            (["--json", "--json", "a.csv"], "--json given twice"),
            (["--against"], "--against needs a value"),
            (["--against", "b.csv", "--against", "b.csv", "a.csv"], "--against given twice"),
            (["--verbose", "a.csv"], "unknown option --verbose"),
            (["a.csv", "a.csv"], "a.csv is named twice"),
            (["--against", "a.csv", "a.csv"], "a.csv is named twice"),
        ]
        for argv, problem in cases:
            code, out, err = run(argv, {"a.csv": yearly(), "b.csv": fed()})
            self.assertEqual((code, out, err), (2, "", "error: " + problem + "\n" + USAGE + "\n"),
                             argv)

    def test_read_errors(self):
        code, out, err = run(["a.csv", "missing.csv"], {"a.csv": yearly()})
        self.assertEqual((code, out, err), (2, "", "missing.csv: input error: cannot read file\n"))
        code, out, err = run(["a.csv", "--against", "bin.csv"], {"a.csv": yearly(), "bin.csv": b"\xff"})
        self.assertEqual((code, out, err), (2, "", "bin.csv: input error: not UTF-8\n"))

    def test_json_output(self):
        code, out, _ = run(["--json", "--against", "f.csv", "y.csv"],
                           {"y.csv": yearly(), "f.csv": fed()})
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(sorted(data), ["against", "errors", "files", "findings", "infos",
                                        "not_checked", "rows", "warnings"])
        self.assertEqual((data["files"], data["against"], data["rows"], data["errors"],
                          data["warnings"], data["infos"]), (["y.csv"], "f.csv", 10, 0, 0, 5))
        self.assertEqual(data["findings"][-1], {
            "file": "f.csv", "where": "-", "check": "compared", "severity": "info",
            "message": "10 dates in both from 2026-03-02 to 2026-03-13, 110 yields compared"})
        self.assertEqual(data["not_checked"], FOOTER)


if __name__ == "__main__":
    unittest.main()
