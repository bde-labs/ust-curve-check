import sys
import json
from .checks import check_files
from .load import InputError, MAX_BYTES

USAGE = 'usage: python3 -B -m ust_curve_check [--json] [--against OTHER.csv] FILE.csv [FILE.csv ...]'
FOOTER = 'not checked: whether any yield is right, Treasury tables other than the daily par yield curve, H.15 series other than the 11 Treasury constant maturities, file shapes other than the two layouts read on 2026-12-01; the Treasury and Fed sites win'


def read_file(path):
    with open(path, 'rb') as stream:
        return stream.read(MAX_BYTES + 1)


def render(report):
    lines = ['%s %s %s %s: %s' % (f.file, f.where, f.check_id, f.severity, f.message) for f in report.findings]
    lines.append('result files=%d rows=%d errors=%d warnings=%d infos=%d' % (report.files, report.rows, report.count('error'), report.count('warning'), report.count('info')))
    return '\n'.join(lines) + '\n'


def to_json(names, against, report):
    return {'files': names, 'against': against, 'rows': report.rows, 'findings': [{'file': f.file, 'where': f.where, 'check': f.check_id, 'severity': f.severity, 'message': f.message} for f in report.findings], 'errors': report.count('error'), 'warnings': report.count('warning'), 'infos': report.count('info'), 'not_checked': FOOTER}


def main(argv, stdout, stderr, reader=read_file):
    names = []
    against = None
    json_mode = False
    problem = None
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == '--json':
            if json_mode:
                problem = '--json given twice'
                break
            json_mode = True
        elif arg == '--against':
            if against is not None:
                problem = '--against given twice'
                break
            if i + 1 == len(argv):
                problem = '--against needs a value'
                break
            i += 1
            against = argv[i]
        elif arg.startswith('-'):
            problem = 'unknown option ' + arg
            break
        else:
            names.append(arg)
        i += 1
    if problem is None and not names:
        problem = 'give at least one FILE.csv'
    if problem is None:
        seen = set()
        for name in names + ([against] if against is not None else []):
            if name in seen:
                problem = name + ' is named twice'
                break
            seen.add(name)
    if problem:
        stderr.write('error: ' + problem + '\n' + USAGE + '\n')
        return 2
    inputs = []
    for name in names + ([against] if against is not None else []):
        try:
            inputs.append((name, reader(name)))
        except OSError:
            stderr.write(name + ': input error: cannot read file\n')
            return 2
    try:
        report = check_files(inputs[:len(names)], inputs[-1] if against is not None else None)
    except InputError as exc:
        stderr.write('%s: input error: %s\n' % (exc.file, exc.message))
        return 2
    if json_mode:
        stdout.write(json.dumps(to_json(names, against, report), indent=2, sort_keys=True) + '\n')
    else:
        stdout.write(render(report) + FOOTER + '\n')
    return 1 if report.has_error else 0


def main_cli() -> int:
    """Console-script entry point: run main() on the process arguments."""
    return main(sys.argv[1:], sys.stdout, sys.stderr)
