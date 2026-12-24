# Formulas, symbols and conventions

These are the simplified low-demand equations used by the 12 formula cases (`cases/formula-cases.json`). They are
common engineering approximations of the failure-rate model in IEC 61508-6 (Annex B). The standard itself is not
reproduced here; read it for the full model and its conditions.

## Symbols

| Symbol | Meaning | Unit |
|---|---|---|
| lambda_DU | dangerous undetected failure rate of one channel | per hour |
| TI | proof test interval | hours |
| T | mission time (used only with an imperfect proof test) | hours |
| c | proof test coverage, 0 to 1 | - |
| beta | common cause fraction, 0 to 1 | - |
| PFDavg | average probability of failure on demand | - |
| RRF | risk reduction factor, 1 / PFDavg | - |

## Equations (low demand)

| Case | PFDavg |
|---|---|
| 1oo1, perfect proof test | lambda_DU x TI / 2 |
| 1oo1, imperfect proof test | c x lambda_DU x TI / 2 + (1 - c) x lambda_DU x T / 2 |
| 1oo2 | ((1 - beta) x lambda_DU x TI)^2 / 3 + beta x lambda_DU x TI / 2 |
| 2oo3 | ((1 - beta) x lambda_DU x TI)^2 + beta x lambda_DU x TI / 2 |
| Series of subsystems | the sum of the subsystem PFDavg values |

RRF = 1 / PFDavg, given as the nearest whole number (halves round up). The shares of a series are each subsystem's
PFDavg divided by the total.

## Assumptions

- Low demand mode only.
- Dangerous undetected failures only: no diagnostics (lambda_DD), no repair time, no spurious trips.
- Identical channels, one proof test interval, a proof test that finds every undetected failure unless a coverage
  below 1 is given.
- A tool may legitimately differ if it uses the fuller model (diagnostic coverage, repair time, a numerical or Markov
  model). The reference cases in `cases/reference-cases.json` cover those; see `docs/reference-cases.md`.

## SIL bands

| SIL | Low demand: PFDavg band |
|---|---|
| 4 | 1E-5 up to, not including, 1E-4 |
| 3 | 1E-4 up to, not including, 1E-3 |
| 2 | 1E-3 up to, not including, 1E-2 |
| 1 | 1E-2 up to, not including, 1E-1 |

The lower limit of a band is inclusive and the upper limit exclusive, so a PFDavg of exactly 1E-3 is SIL 2.
The checker uses exact fractions (Python `fractions`, no binary floating point), so a result that is exactly on a
limit is decided correctly. Cases BM-09, BM-10 and BM-11 sit exactly on a limit to test this: a tool that computes in
floating point may land a hair below the limit and report the neighbouring, better band.

## Tolerance

The PFDavg of a formula case is accepted within a relative tolerance of 0.1 % of the expected value. The expected
values in the case files are exact (or, where the result does not end, given to ten significant digits), so the tolerance
is for the rounding and the model of the tool being checked, not for the reference. The README and the worked examples
show four significant digits for reading. The SIL band must match exactly and the RRF must equal the expected whole number.
