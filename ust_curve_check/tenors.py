from datetime import date

TENORS = ('1 mo', '1.5 mo', '2 mo', '3 mo', '4 mo', '6 mo', '1 yr', '2 yr', '3 yr', '5 yr', '7 yr', '10 yr', '20 yr', '30 yr')
TREASURY_HEADERS = {t: t for t in TENORS}
TREASURY_HEADERS['1.5 month'] = '1.5 mo'
FED_CODES = dict(zip(('RIFLGFCM01_N.B', 'RIFLGFCM03_N.B', 'RIFLGFCM06_N.B', 'RIFLGFCY01_N.B', 'RIFLGFCY02_N.B', 'RIFLGFCY03_N.B', 'RIFLGFCY05_N.B', 'RIFLGFCY07_N.B', 'RIFLGFCY10_N.B', 'RIFLGFCY20_N.B', 'RIFLGFCY30_N.B'), ('1 mo', '3 mo', '6 mo', '1 yr', '2 yr', '3 yr', '5 yr', '7 yr', '10 yr', '20 yr', '30 yr')))
FED_META = ('Series Description', 'Unit:', 'Multiplier:', 'Currency:', 'Unique Identifier:')
NOTE = "Treasury's series note"
STARTS = {'1 mo': (date(2001, 7, 31), "the first value seen in Treasury's archive, not a published date"), '1.5 mo': (date(2025, 2, 18), NOTE), '2 mo': (date(2018, 10, 16), NOTE), '4 mo': (date(2022, 10, 19), NOTE)}
GAPS = {'20 yr': (date(1987, 1, 1), date(1993, 9, 30)), '30 yr': (date(2002, 2, 18), date(2006, 2, 8))}
