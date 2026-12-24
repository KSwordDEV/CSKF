# SIL reference cases

Open reference cases and a small checker to verify any SIL calculation tool against numbers you can reproduce by hand
(IEC 61508 / IEC 61511, low demand and high demand).

## Scope and assumptions

- The **12 formula cases** (`BM-01` to `BM-12`) use the simplified low-demand equations in `docs/formulas.md`:
  dangerous undetected failures only (lambda_DU), no diagnostics, no repair time. They are recomputed by the checker
  with exact arithmetic and each has a step-by-step hand working in `docs/worked/`.
- The **28 reference cases** in `cases/reference-cases.json` cover fuller models (diagnostics, repair time, beta_D,
  partial stroke tests, high demand PFH, 1oo2D and the combining of redundant legs). They are data only, to compare
  another tool against. The checker validates their structure and does not recompute them.
- A tool may legitimately differ from the formula cases if it uses the full model. Check the settings first.

## How many cases, and why not 36?

This repository holds **40 cases**: 28 reference cases and 12 formula cases. There is no official count to match.
IEC 61508-6 gives equations, not a numbered list of test cases, so every count of "cases" is the publisher's own choice.

SILProof's [validation page](https://silproof.com/validation/) lists **36 benchmark cases**. This repository is built
from that list, but it is not the same set:

- **28 of the 36 are here** as the reference cases. Of these, 17 cite a clause of the standard as their source
  (clause numbers only, nothing from the standards is copied) and 11 are hand calculations from closed-form equations.
  The `source_type` field of each case says which.
- **5 are left out because they repeat another case.** They solve the same scenario as a case already included, using a
  second method (a Markov model). The inputs and the reference value are the same, so they add no new check.
- **3 are left out on purpose.** They are Route 1H cases whose expected values depend on table look-ups. This repository
  only publishes expected values that anyone can reproduce by hand or from the cited clause, without any vendor tool, so
  those three are not included.
- **12 are new here.** The formula cases `BM-01` to `BM-12` are not on the validation page. They are the part of this
  repository you can recompute exactly with `check/check.py`.

So 28 + 5 + 3 = 36 on the validation page, and 28 + 12 = 40 here.

Python 3.8 or newer, no packages to install:

```bash
python check/check.py
python -m unittest discover -s check
```

Expected output of the formula part:

```
PASS BM-01  PFDavg 4.380E-3 (expected 4.380E-3, deviation 0.000 %)  SIL 2  RRF 228
PASS BM-02  PFDavg 2.190E-3 (expected 2.190E-3, deviation 0.000 %)  SIL 2  RRF 457
PASS BM-03  PFDavg 1.0512E-2 (expected 1.0512E-2, deviation 0.000 %)  SIL 1  RRF 95
PASS BM-04  PFDavg 2.558E-5 (expected 2.558E-5, deviation 0.003 %)  SIL 4  RRF 39094
PASS BM-05  PFDavg 2.421E-4 (expected 2.421E-4, deviation 0.006 %)  SIL 3  RRF 4131
PASS BM-06  PFDavg 4.587E-4 (expected 4.587E-4, deviation 0.004 %)  SIL 3  RRF 2180
PASS BM-07  PFDavg 2.883E-4 (expected 2.883E-4, deviation 0.015 %)  SIL 3  RRF 3469
PASS BM-08  PFDavg 5.303E-4 (expected 5.303E-4, deviation 0.008 %)  SIL 3  RRF 1886
PASS BM-09  PFDavg 1.000E-2 (expected 1.000E-2, deviation 0.000 %)  SIL 1  RRF 100
PASS BM-10  PFDavg 1.000E-3 (expected 1.000E-3, deviation 0.000 %)  SIL 2  RRF 1000
PASS BM-11  PFDavg 1.000E-4 (expected 1.000E-4, deviation 0.000 %)  SIL 3  RRF 10000
PASS BM-12  PFDavg 2.210E-4 (expected 2.210E-4, deviation 0.003 %)  SIL 3  RRF 4525
12 of 12 formula cases pass
PASS reference-cases.json: 28 cases
```

followed by the table of reference cases. Exit code 0 means everything passed, 1 means at least one failure.

## The cases

### Formula cases (recomputed by the checker)

The table shows PFDavg to four significant digits for reading. `cases/formula-cases.json` and `.csv` hold the exact value (ten significant digits where the result does not end).

| Id | Case | Voting | PFDavg | SIL | RRF |
|---|---|---|---|---|---|
| BM-01 | 1oo1, perfect proof test | 1oo1 | 4.380E-3 | SIL 2 | 228 |
| BM-02 | 1oo1, proof test interval 4380 h | 1oo1 | 2.190E-3 | SIL 2 | 457 |
| BM-03 | 1oo1, imperfect proof test (coverage 0.9, mission 131400 h) | 1oo1 | 1.0512E-2 | SIL 1 | 95 |
| BM-04 | 1oo2, beta 0 | 1oo2 | 2.558E-5 | SIL 4 | 39094 |
| BM-05 | 1oo2, beta 0.05 | 1oo2 | 2.421E-4 | SIL 3 | 4131 |
| BM-06 | 1oo2, beta 0.10 | 1oo2 | 4.587E-4 | SIL 3 | 2180 |
| BM-07 | 2oo3, beta 0.05 | 2oo3 | 2.883E-4 | SIL 3 | 3469 |
| BM-08 | 1oo2, beta 0.05, proof test interval 17520 h | 1oo2 | 5.303E-4 | SIL 3 | 1886 |
| BM-09 | 1oo1, band edge: PFDavg exactly 1E-2 (SIL 1 lower limit, inclusive) | 1oo1 | 1.000E-2 | SIL 1 | 100 |
| BM-10 | 1oo1, band edge: PFDavg exactly 1E-3 (SIL 2 lower limit, inclusive) | 1oo1 | 1.000E-3 | SIL 2 | 1000 |
| BM-11 | 1oo1, band edge: PFDavg exactly 1E-4 (SIL 3 lower limit, inclusive) | 1oo1 | 1.000E-4 | SIL 3 | 10000 |
| BM-12 | Series of three subsystems | series | 2.210E-4 | SIL 3 | 4525 |

TI = 8760 h and lambda_DU = 1E-6 per hour unless the case says otherwise. BM-09 to BM-11 sit exactly on a SIL band
limit (see `docs/formulas.md`). BM-12 adds three subsystem PFDavg values of 1.879E-4, 2.653E-5 and 6.563E-6 and gives
their shares (85.0 %, 12.0 %, 3.0 %).

### Reference cases (data to compare against)

| Id | Voting | Expected | Source type |
|---|---|---|---|
| REF-pfd-1oo1-du1000-dd1000-b0 | 1oo1 | PFDavg 0.004396 | standard-reference |
| REF-pfd-1oo2-du1000-dd1000-b0.1 | 1oo2 | PFDavg 0.000460509 | standard-reference |
| REF-pfd-1oo2-du500-dd2000-b0.02 | 1oo2 | PFDavg 5.04826e-05 | standard-reference |
| REF-pfd-2oo3-du1000-dd1000-b0.05 | 2oo3 | PFDavg 0.00028969 | standard-reference |
| REF-pfd-1oo3-du2000-dd1000-b0.02 | 1oo3 | PFDavg 0.000176961 | standard-reference |
| REF-pfh-1oo1-du1000-dd0-b0 | 1oo1 | PFH per hour 1e-06 | standard-reference |
| REF-pfh-1oo2-du2000-dd0-b0.02 | 1oo2 | PFH per hour 7.37139e-08 | standard-reference |
| REF-pfh-1oo2-du1000-dd1000-b0.1 | 1oo2 | PFH per hour 2.07122e-07 | standard-reference |
| REF-pfh-2oo3-du2000-dd0-b0.02 | 2oo3 | PFH per hour 1.41142e-07 | standard-reference |
| REF-pfh-2oo3-du1000-dd2000-b0.02 | 2oo3 | PFH per hour 8.53776e-08 | standard-reference |
| REF-pfh-1oo3-du3000-dd1000-b0.05 | 1oo3 | PFH per hour 2.01787e-07 | standard-reference |
| REF-1oo2d-pfd-du25-dd120-sd0-b0.05 | 1oo2D | PFDavg 5.53555e-06 | standard-reference |
| REF-1oo2d-pfh-du25-dd120-sd0-b0.05 | 1oo2D | PFH per hour 7.25499e-09 | standard-reference |
| REF-1oo2d-pfd-du500-dd2000-sd300-b0.02 | 1oo2D | PFDavg 4.53274e-05 | standard-reference |
| REF-1oo2d-pfh-du500-dd2000-sd300-b0.02 | 1oo2D | PFH per hour 5.21294e-08 | standard-reference |
| REF-1oo2d-pfd-du1000-dd5000-sd1000-b0.1 | 1oo2D | PFDavg 0.000445904 | standard-reference |
| REF-1oo2d-pfh-du1000-dd5000-sd1000-b0.1 | 1oo2D | PFH per hour 6.073e-07 | standard-reference |
| REF-imperfect-proof-test-1oo1-ti8760h-20y | 1oo1 | PFDavg 0.0127092 | hand-calculation |
| REF-imperfect-proof-test-1oo1-ti720h-25y | 1oo1 | PFDavg 0.0112812 | hand-calculation |
| REF-imperfect-proof-test-1oo1-ti168h-20y | 1oo1 | PFDavg 0.0088428 | hand-calculation |
| REF-imperfect-proof-test-1oo1-ti24h-10y | 1oo1 | PFDavg 0.004398 | hand-calculation |
| REF-mrt-72h-1oo1 | 1oo1 | PFDavg 0.004468 | hand-calculation |
| REF-beta-d-1oo2-pfd | 1oo2 | PFDavg 0.000462687 | hand-calculation |
| REF-beta-d-1oo2-pfh | 1oo2 | PFH per hour 1.47557e-07 | hand-calculation |
| REF-partial-stroke-test-1oo1 | 1oo1 | PFDavg 0.0103162 | hand-calculation |
| REF-route1h-1oo2-legs13 | 1oo2 | combined SIL 4 | hand-calculation |
| REF-route1h-2oo3-legs311 | 2oo3 | combined SIL 2 | hand-calculation |
| REF-route1h-2oo2-legs23 | 2oo2 | combined SIL 2 | hand-calculation |

Field meanings, units and tolerances are in `docs/reference-cases.md`.

## Check your own tool

1. Enter the inputs of a case (`cases/formula-cases.csv` or `.json`) into your tool, with the settings that match
   `docs/formulas.md` (low demand, lambda_DU only).
2. Save your results as a CSV with the columns `id,value` and optionally `sil`, `rrf`.
3. Run `python check/check.py --compare my-results.csv`.

You get PASS or FAIL per case, with the deviation. A PFDavg is accepted within the case's relative tolerance, the SIL band
must match exactly (lower limit inclusive, upper limit exclusive) and the RRF is the nearest whole number.

## Disagree with a number?

Please open an issue. Say which tool and version, the case id, the inputs, your output and the settings you used
(see `CONTRIBUTING.md`). A well-founded disagreement improves the reference.

## About

Maintained by [SILProof](https://silproof.com). No SILProof engine code is included in this repository, and no other
product is compared here. Code is MIT licensed (`LICENSE`); cases and documents are CC BY 4.0 (`LICENSE-DATA`).

## Disclaimer

Reference material for checking calculations, not a substitute for a competent functional safety assessment. Results
and the use of any tool need review by a competent engineer against the applicable edition of the standards and the
project's own procedures. Passing these cases does not certify a tool or a safety function. The standards themselves are
not reproduced here; read them for the requirements.
