"""Checks of the two level estimators in grrr_releases where the level is one of the values
themselves: weibull_threshold and empirical_quantile_threshold.

A year is flagged when its value reaches the level. Where the level is a value of the record,
the year that holds that value must reach it, and so must every year tied with it. The
interpolation goes through a logarithm and back, which does not return a number exactly, so
before the fix that year reached the level or missed it by rounding. Each check is one way that
showed, or one thing the fix must leave alone:

- on a plotting position ((n + 1) / k for a whole k) the level is the k-th largest value, and
  exactly k years reach it. This is the 5-year level of a 44-year record, and Nepal's CERF
  record, where the year on the position was dropped;
- the same for single-precision values, which is what the country pull compares;
- between two tied values the level is that value, and both tied years reach it;
- off a plotting position, with no ties, the level is the plain interpolation, unchanged;
- asked for the level as written, it is the plain interpolation everywhere: that is what the
  Somalia repository computes, and it is kept for reproducing that repository's numbers;
- the empirical quantile has the same fault and the same cure: where 1 - 1/rp falls on a
  value of the record, as the 3-year level of a 16-year record does, the level is that value.
  This was one GRDC station in Nigeria, for one model and not the other;
- a level that falls among zeros is the floor of 0.001, and a zero year does not reach it;
- a return period longer than the record gives no level.

    uv run tests/weibull_threshold_ranks.py            # the function in scripts/
    uv run tests/weibull_threshold_ranks.py <path>     # another copy of grrr_releases.py
"""

import importlib.util
import sys
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

SRC = (
    Path(sys.argv[1])
    if len(sys.argv) > 1
    else Path(__file__).parents[1] / "scripts" / "grrr_releases.py"
)
sys.path.insert(0, str(SRC.parent))
spec = importlib.util.spec_from_file_location("grrr_releases_under_test", SRC)
G = importlib.util.module_from_spec(spec)
spec.loader.exec_module(G)
W = G.weibull_threshold

RNG = np.random.default_rng(7)


def sample(n: int) -> np.ndarray:
    """n positive values of the size of river flows. Not drawn as the exponential of something:
    such a number comes back exactly from a logarithm and its inverse, and would hide the fault."""
    return RNG.uniform(1.0, 20000.0, n) ** 1.1


# (years in the record, return period, k): the period falls on the k-th plotting position
ON_RANK = [(44, 5, 9), (14, 5, 3), (24, 5, 5), (19, 2, 10), (19, 5, 4), (19, 10, 2), (25, 2, 13)]


def plain(am, rp):
    """The estimator as it is written down: log-log interpolation of the plotting positions."""
    a = np.sort(np.asarray(am, dtype=float))[::-1]
    rps = (len(a) + 1) / np.arange(1, len(a) + 1)
    return float(
        np.exp(np.interp(np.log(rp), np.log(rps[::-1]), np.log(np.maximum(a[::-1], 1e-3))))
    )


def t_on_a_plotting_position_the_kth_largest_year_reaches_the_level():
    for n, rp, k in ON_RANK:
        for _ in range(400):
            am = sample(n)
            thr = W(am, rp)
            kth = np.sort(am)[::-1][k - 1]
            assert thr == kth, (
                f"n={n} rp={rp}: level {thr!r} is not the {k}th largest value {kth!r}"
            )
            assert int((am >= thr).sum()) == k, (
                f"n={n} rp={rp}: {int((am >= thr).sum())} years reach the level, not {k}"
            )


def t_the_same_for_single_precision_values():
    # compared as the country pull compares them: single-precision annual maxima against a
    # double-precision array of levels, which is a comparison in double precision
    for n, rp, k in ON_RANK:
        for _ in range(400):
            am = sample(n).astype(np.float32)
            reached = int((am >= np.array([W(am, rp)])).sum())
            assert reached == k, f"n={n} rp={rp}: {reached} years reach the level, not {k}"


def t_nepal_cerf_2014_reaches_its_level():
    # the fourteen years 2006 to 2019 of CERF flood funding for Nepal: three allocations
    am = np.zeros(14)
    am[[2, 8, 11]] = [3643598.0, 1870201.0, 4787881.0]
    thr = W(am, 5)
    assert thr == 1870201.0, f"the level is {thr!r}, not the third largest amount"
    assert int((am >= thr).sum()) == 3, f"{int((am >= thr).sum())} years reach the level, not 3"


def t_between_two_tied_values_both_years_reach_the_level():
    for _ in range(400):
        n = 23  # 24 / 5 = 4.8: the level lies between the 4th and 5th largest
        am = sample(n)
        order = np.argsort(am)[::-1]
        am[order[4]] = am[order[3]]  # tie them
        thr = W(am, 5)
        assert thr == am[order[3]], f"level {thr!r} is not the tied value {am[order[3]]!r}"
        assert int((am >= thr).sum()) == 5, f"{int((am >= thr).sum())} years reach the level, not 5"


def t_off_a_plotting_position_the_level_is_the_plain_interpolation():
    for n, rp in [
        (44, 2),
        (44, 10),
        (20, 5),
        (23, 5),
        (21, 4),
        (17, 4),
    ]:  # (n + 1) / rp is not whole
        for _ in range(400):
            am = sample(n)
            assert W(am, rp) == plain(am, rp), f"n={n} rp={rp}: the level moved"


def t_as_written_is_the_plain_interpolation_everywhere():
    # the level as the Somalia repository computes it, kept for reproducing its numbers
    for n, rp, _ in ON_RANK:
        for _ in range(100):
            am = sample(n)
            assert W(am, rp, as_written=True) == plain(am, rp), (
                f"n={n} rp={rp}: not the plain level"
            )


def t_a_quantile_level_on_a_value_is_that_value():
    # (years, return period, years that reach the level): (n - 1) * (1 - 1 / rp) is whole
    for n, rp, k in [(16, 3, 6), (16, 5, 4), (37, 3, 13), (36, 5, 8), (21, 5, 5), (17, 4, 5)]:
        for _ in range(400):
            am = pd.Series(sample(n).astype(np.float32))
            thr = G.empirical_quantile_threshold(am, rp)
            reached = int((am.astype(float) >= thr).sum())
            assert reached == k, f"n={n} rp={rp}: {reached} years reach the level, not {k}"


def t_a_level_among_zeros_is_the_floor_and_a_zero_year_does_not_reach_it():
    am = np.zeros(17)
    am[[3, 9]] = [3122132.0, 9000394.0]
    thr = W(am, 4)
    assert thr == 1e-3, f"the level is {thr!r}, not the floor"
    assert int((am >= thr).sum()) == 2, "a zero year reached the floor"


def t_a_period_longer_than_the_record_gives_no_level():
    assert np.isnan(W(sample(9), 20))


TESTS = [v for k, v in sorted(globals().items()) if k.startswith("t_")]
failed = 0
for t in TESTS:
    try:
        t()
        print(f"ok    {t.__name__[2:].replace('_', ' ')}")
    except Exception as e:  # noqa: BLE001  every failure is reported by name, then the run exits 1
        failed += 1
        last = traceback.extract_tb(e.__traceback__)[-1]
        print(
            f"FAIL  {t.__name__[2:].replace('_', ' ')}: {type(e).__name__}: {str(e)[:230]} (line {last.lineno})"
        )
print(f"{len(TESTS) - failed} of {len(TESTS)} passed")
sys.exit(1 if failed else 0)
