#!/usr/bin/env python3
"""Checker for the SIL reference cases. Python 3.8+, standard library only.

  python check/check.py                     recompute the 12 formula cases and validate the reference-case file
  python check/check.py --compare my.csv    compare your tool's results (CSV with columns: id,value[,sil][,rrf])

Formula cases are recomputed with exact fractions (no floating point), so a result on a SIL band limit is decided
exactly: the lower limit of a band is inclusive, the upper limit exclusive. PFDavg is checked with a relative
tolerance, the SIL band exactly, and the RRF as the nearest whole number. Exit code 1 if anything fails."""
import argparse, csv, json, math, os, sys
from decimal import Decimal
from fractions import Fraction as F

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.join(os.path.dirname(HERE), 'cases')
LOW = [(4, F(1, 10**5), F(1, 10**4)), (3, F(1, 10**4), F(1, 10**3)), (2, F(1, 10**3), F(1, 10**2)), (1, F(1, 10**2), F(1, 10))]
HIGH = [(4, F(1, 10**9), F(1, 10**8)), (3, F(1, 10**8), F(1, 10**7)), (2, F(1, 10**7), F(1, 10**6)), (1, F(1, 10**6), F(1, 10**5))]
SOURCE_TYPES = {'standard-reference', 'hand-calculation', 'engine-derived'}


def num(text):
    """A number as an exact fraction. Accepts '1E-6', '0.05' and '2E-2/8760'."""
    text = str(text).strip()
    if '/' in text:
        top, bottom = text.split('/')
        return F(Decimal(top)) / F(Decimal(bottom))
    return F(Decimal(text))


def sil_band(value, table=LOW):
    """The SIL band of a value: lower limit inclusive, upper limit exclusive. None outside SIL 1 to 4."""
    for sil, low, high in table:
        if low <= value < high:
            return sil
    return None


def rrf(pfd):
    """The risk reduction factor 1 / PFDavg as the nearest whole number (halves round up)."""
    return math.floor(1 / pfd + F(1, 2))


def pfd_avg(case):
    """PFDavg of a formula case, low demand, simplified equations (docs/formulas.md)."""
    i, arch = case['inputs'], case['architecture']
    if arch == 'series':
        return sum(num(x) for x in i['subsystem_pfd_avg'])
    lam, ti, beta = num(i['lambda_du_per_h']), num(i['proof_test_interval_h']), num(i.get('beta', '0'))
    if arch == '1oo1':
        if 'proof_test_coverage' in i:
            c, t = num(i['proof_test_coverage']), num(i['mission_time_h'])
            return c * lam * ti / 2 + (1 - c) * lam * t / 2
        return lam * ti / 2
    if arch == '1oo2':
        return ((1 - beta) * lam * ti) ** 2 / 3 + beta * lam * ti / 2
    if arch == '2oo3':
        return ((1 - beta) * lam * ti) ** 2 + beta * lam * ti / 2
    raise ValueError('unknown architecture ' + arch)


def sci(x, digits=4):
    """Scientific notation with the given significant digits, for example 4.380E-3."""
    text = ('%.' + str(digits - 1) + 'E') % (Decimal(x.numerator) / Decimal(x.denominator))
    mantissa, exponent = text.split('E')
    return '%sE%d' % (mantissa, int(exponent))


def digits(text):
    """Significant digits of a number written as text, for example 1.0512E-2 has 5."""
    return len(str(text).lower().split('e')[0].replace('.', '').replace('-', '').lstrip('0')) or 1


def load(name):
    with open(os.path.join(CASES, name), encoding='utf-8') as fh:
        return json.load(fh)


def check_formula_cases(out):
    failures = 0
    for case in load('formula-cases.json')['cases']:
        exp, tol = case['expected'], num(case['tolerance'])
        pfd = pfd_avg(case)
        dev = abs(pfd / num(exp['pfd_avg']) - 1)
        problems = []
        if dev > tol:
            problems.append('PFDavg %s outside %s %% of expected %s' % (sci(pfd), float(tol * 100), exp['pfd_avg']))
        if sil_band(pfd) != exp['sil_band']:
            problems.append('SIL band %s, expected %s' % (sil_band(pfd), exp['sil_band']))
        if rrf(pfd) != exp['rrf']:
            problems.append('RRF %s, expected %s' % (rrf(pfd), exp['rrf']))
        if 'shares_percent' in exp:
            parts = [num(x) for x in case['inputs']['subsystem_pfd_avg']]
            shares = ['%.1f' % float(100 * p / pfd) for p in parts]
            if shares != exp['shares_percent']:
                problems.append('shares %s, expected %s' % (shares, exp['shares_percent']))
        failures += bool(problems)
        out('%s %s  PFDavg %s (expected %s, deviation %.3f %%)  SIL %s  RRF %s%s' % (
            'FAIL' if problems else 'PASS', case['id'], sci(pfd, digits(exp['pfd_avg'])), exp['pfd_avg'], float(dev * 100), sil_band(pfd), rrf(pfd),
            '  <- ' + '; '.join(problems) if problems else ''))
    return failures


REQUIRED = ('id', 'title', 'architecture', 'inputs', 'expected', 'tolerance', 'source_reference', 'source_type')


def check_reference_structure(out):
    """The reference cases are for comparing another tool: only the file structure is validated here."""
    data = load('reference-cases.json')
    failures, ids = 0, set()
    out('')
    out('%-34s %-8s %-22s %s' % ('Reference case', 'Voting', 'Expected', 'Source type'))
    for case in data['cases']:
        missing = [k for k in REQUIRED if k not in case]
        bad = []
        if missing: bad.append('missing ' + ', '.join(missing))
        if case.get('id') in ids: bad.append('duplicate id')
        ids.add(case.get('id'))
        if case.get('source_type') not in SOURCE_TYPES - {'engine-derived'}:
            bad.append('source_type must be standard-reference or hand-calculation')
        try: num(case.get('tolerance', 'x'))
        except Exception: bad.append('tolerance is not a number')
        failures += bool(bad)
        exp = ', '.join('%s %s' % (k.replace('_', ' '), v) for k, v in case.get('expected', {}).items() if k in ('pfd_avg', 'pfh_per_h', 'combined_sil'))
        out('%-34s %-8s %-22s %s%s' % (case.get('id', '?'), case.get('architecture', '?'), exp, case.get('source_type', '?'), '  FAIL: ' + '; '.join(bad) if bad else ''))
    out('%s reference-cases.json: %d cases' % ('FAIL' if failures else 'PASS', len(data['cases'])))
    return failures


def compare(path, out):
    """Compare a CSV of your tool's results (id,value[,sil][,rrf]) with every case it names."""
    cases = {c['id']: c for name in ('formula-cases.json', 'reference-cases.json') for c in load(name)['cases']}
    failures = seen = 0
    with open(path, newline='', encoding='utf-8') as fh:
        for row in csv.DictReader(fh):
            case = cases.get(row['id'])
            if not case:
                out('SKIP %s  (unknown id)' % row['id']); continue
            seen += 1
            exp = case['expected']
            key = next((k for k in ('pfd_avg', 'pfh_per_h', 'combined_sil') if k in exp), None)
            got, want, tol = num(row['value']), num(exp[key]), num(case.get('tolerance_numerical_model', case['tolerance']))
            dev = abs(got / want - 1) if want else abs(got)
            problems = []
            if key == 'combined_sil':
                if got != want: problems.append('SIL %s, expected %s' % (row['value'], exp[key]))
            elif dev > tol:
                problems.append('%.3f %% off (limit %s %%)' % (float(dev * 100), float(tol * 100)))
            if row.get('sil') and 'sil_band' in exp and int(row['sil']) != exp['sil_band']:
                problems.append('SIL %s, expected %s' % (row['sil'], exp['sil_band']))
            if row.get('rrf') and 'rrf' in exp and int(float(row['rrf'])) != exp['rrf']:
                problems.append('RRF %s, expected %s' % (row['rrf'], exp['rrf']))
            failures += bool(problems)
            out('%s %s  %s %s (expected %s)%s' % ('FAIL' if problems else 'PASS', case['id'], key, row['value'], exp[key], '  <- ' + '; '.join(problems) if problems else ''))
    out('\n%d of %d compared cases pass' % (seen - failures, seen))
    return failures + (0 if seen else 1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--compare', metavar='CSV', help="compare your tool's results (columns: id,value[,sil][,rrf])")
    args = ap.parse_args(argv)
    if args.compare:
        return 1 if compare(args.compare, print) else 0
    failed = check_formula_cases(print)
    out_of = len(load('formula-cases.json')['cases'])
    print('\n%d of %d formula cases pass' % (out_of - failed, out_of))
    failed += check_reference_structure(print)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
