# ust-curve-check

Check saved Treasury yield curve CSV files for layout drift, bad dates and cross-source mismatches before you load them.

[![Checks](https://github.com/bde-labs/ust-curve-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/ust-curve-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

An offline checker for saved copies of the U.S. Treasury daily par yield curve table (the "constant maturity" yields). It reads Treasury's CSV files and the Federal Reserve's H.15 data download of the same yields, and tells you whether the files are safe to load: header spelling and column drift, row order, weekend and repeated dates, values outside Treasury's own tenor start dates and gaps, blank cells that no Treasury note explains, all-blank rows, negative yields, and, with `--against`, any date and tenor where the Treasury and Fed copies disagree.

**Engineering demo.** It checks file shape and the notes Treasury publishes about its own series. It cannot say whether a yield is right, and it says nothing about where rates are going. It never opens a network connection and never writes a file. The Treasury and Fed sites win over this tool. The layouts were read on 2026-12-01 only.

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/ust-curve-check ust-curve-check FILE.csv

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/ust-curve-check
ust-curve-check FILE.csv

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/ust-curve-check.git && cd ust-curve-check
python3 -B -m ust_curve_check --against samples/fed-h15-2026-03.csv samples/treasury-2026-03.csv
bash check
```

Output of `python3 -B -m ust_curve_check samples/bad.csv` (exit code 1):

```text
samples/bad.csv - columns info: treasury layout, 14 tenors: 1 mo, 1.5 mo, 2 mo, 3 mo, 4 mo, 6 mo, 1 yr, 2 yr, 3 yr, 5 yr, 7 yr, 10 yr, 20 yr, 30 yr; "1.5 Month" is read as 1.5 mo
samples/bad.csv - order info: newest first: 10 rows, 2026-03-02 to 2026-03-13
samples/bad.csv 2026-03-11 blank-unexpected warning: 3 mo has no value and no Treasury series note explains it
samples/bad.csv 2026-03-13 negative error: 1 mo yield -0.05 is below zero; Treasury floors its par yields at zero
result files=1 rows=10 errors=1 warnings=1 infos=2
not checked: whether any yield is right, Treasury tables other than the daily par yield curve, H.15 series other than the 11 Treasury constant maturities, file shapes other than the two layouts read on 2026-12-01; the Treasury and Fed sites win
```

## Run

    python3 -B -m ust_curve_check [--json] [--against OTHER.csv] FILE.csv [FILE.csv ...]

- Several `FILE.csv` are merged by date and header name, never by column position.
- `--against OTHER.csv`: compare the merged files with one more file (usually the other layout). `OTHER.csv` gets the file checks only (layout, columns, weekend, order, repeated dates).
- `--json`: one JSON object instead of text lines.

Each finding is one line: `<file> <where> <check> <severity>: <message>`. `<where>` is a date (`YYYY-MM-DD`), a CSV row (`row7`) or `-`. Exit 0 when there is no error finding, 1 when there is one, 2 for a usage error or an unreadable file.

## Layouts

- **Treasury** (the 1990 to 2023 archive and the one-file-per-year downloads): first header cell `Date` in any case, tenor headers in any case among `1 Mo`, `1.5 Mo` (also `1.5 Month`), `2 Mo`, `3 Mo`, `4 Mo`, `6 Mo`, `1 Yr`, `2 Yr`, `3 Yr`, `5 Yr`, `7 Yr`, `10 Yr`, `20 Yr`, `30 Yr`; dates `MM/DD/YYYY`; a blank cell means no value. The yearly files from 2025 put `1.5 Month` second, so stacking files by position puts the 1.5-month yield under the older files' 2-month heading.
- **Fed H.15 data download**: five metadata rows (`Series Description`, `Unit:`, `Multiplier:`, `Currency:`, `Unique Identifier:`), then `Time Period` and series codes `RIFLGFCM01_N.B` (1 month), `RIFLGFCM03_N.B`, `RIFLGFCM06_N.B`, `RIFLGFCY01_N.B` to `RIFLGFCY30_N.B`; dates `YYYY-MM-DD`; `ND` means no data.

Anything else is a `layout` error, including a file that starts with a UTF-8 byte order mark. A `layout` error in any file stops all later checks.

## Tenor start dates and gaps

| Tenor | Rule | Source |
|---|---|---|
| 1.5 mo | first date 2025-02-18 | Treasury's series note |
| 2 mo | first date 2018-10-16 | Treasury's series note |
| 4 mo | first date 2022-10-19 | Treasury's series note |
| 1 mo | first date 2001-07-31 | first value seen in Treasury's archive, not a published date |
| 20 yr | no values 1987-01-01 to 1993-09-30 | Treasury's series note |
| 30 yr | no values 2002-02-18 to 2006-02-08 | Treasury's series note |

## Checks

| Check | Severity | Rule |
|---|---|---|
| `layout` | error | unknown first cell, tenor or series code, repeated tenor, wrong field count, bad date, value that is not a number (or `ND` in the Fed layout) |
| `columns` | info | the layout and tenors read from each file |
| `order` | info | oldest first, newest first, or one row |
| `order-mixed` | warning | rows in no order, or files that run in different directions |
| `dup-date` | error | a date already seen in the same or an earlier file (the first one is kept) |
| `weekend` | error | a Saturday or Sunday date |
| `value-in-gap` | error | a value before a tenor's first date or inside a gap |
| `blank-unexpected` | warning | a blank (or `ND`) cell outside every start date and gap |
| `row-all-blank` | warning | every yield cell in a row is blank |
| `holiday-row` | info | a weekday Fed row where every cell is `ND` |
| `negative` | error | a yield below zero (Treasury floors its par yields at zero) |
| `zero` | info | how many yields are exactly zero, per file; never an error |
| `format` | warning | a yield with more than two decimals |
| `mismatch` | error | `--against`: the same date and tenor hold different numbers |
| `compared` | info | `--against`: how many dates and yields were compared |
| `only-in-files`, `only-in-against` | info | `--against`: dates with yields on one side only, inside the shared date range |

## Test

    bash check

The tests build small made-up files in memory. The samples are made-up too: `samples/treasury-2026-03.csv` and `samples/fed-h15-2026-03.csv` hold the same invented yields in the two layouts; `samples/bad.csv` has a negative yield and a blank cell.

## Contributing

Bug reports, false positives and new sample files are welcome. Open an issue at
https://github.com/bde-labs/ust-curve-check/issues or start a thread at
https://github.com/bde-labs/ust-curve-check/discussions. Run `bash check` before you send a pull request.
