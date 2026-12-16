"""Question 1 without a trigger level: how closely each model follows the framework's gauge.

For every gauge of the Question 1 gauge tests (N'Djamena; the seven SWALIM gauges in Deyr;
Chatara; Bahadurabad), Google's 2026 model and the GloFAS the mechanism runs on (v4, or v5 for
Somalia's Deyr windows) are each set against the measured river level, in the flood season:

  peak_rho     rank correlation of the model's highest flow of the season with the gauge's
               highest level of the season, across seasons. This is what a trigger leans on.
               90% interval from drawing the seasons again 1,000 times, seed 1.
  peak_diff    Google's peak_rho minus GloFAS's, on the same draws.
  daily_rho    rank correlation of daily flow with daily level on the days of the counted
               seasons, at the shift between -10 and +45 days where it is highest (a positive
               shift: the model runs that many days ahead of the gauge). Both models are read on
               the days both have. At least 60 paired days. Somalia's Appendix A numbers are
               from rescore_som.py, over 1998 to 2023 with shifts of -10 to +30 days, so they
               differ slightly from these.
  trend_rho    rank correlation of the season's peak with the year, for the gauge and for
               each model.
  drift_rho    rank correlation of the year with the gauge's rank among its seasons minus the
               model's. Near zero when the gauge and the model rank the seasons alike from
               start to end; far from zero when the gauge drifts away from the model, by a
               slow trend or by one step. A gauge that drifts from both models has a record
               that is probably not the same measurement throughout (a moved gauge, a new
               datum, a riverbed that changed), and its flood years bunch at one end. It is
               reported beside the other numbers, not used to drop anything.

Rank correlations only. Every gauge here records water level, not discharge: level and flow are
tied by a rating curve that is not a straight line, so a linear correlation, R² or a
discharge score (NSE, KGE) would partly measure the curve. Each model is also compared with its
own flood level, so a model that runs high or low throughout is not penalised by the trigger,
and a rank measure does not penalise it either. Decision 0014.

A season counts when the gauge has a reading on at least 80% of its days and both models have
every day. Bangladesh's FFWC file holds only days above the danger level before 2016, so its
earlier seasons do not count, and fewer than MIN_SEASONS seasons give no peak correlation.

Output: results/rescore/gauge_skill.csv

Usage:
    uv run scripts/gauge_skill.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).parent))
import provenance
import station_basins
from grrr_releases import reanalysis
from incumbents import glofas_bgd_bahadurabad, glofas_npl, glofas_som, glofas_tcd_ndjamena
from rescore_bgd import load_ffwc_bahadurabad
from rescore_som import GAUGES as SOM_GAUGES
from rescore_som import load_level
from rescore_tcd import load_dre_tp
from year_ledger import DHM_FILE

COVER = 0.8  # share of a season's days the gauge must have read
MIN_SEASONS = 8
MIN_DAYS = 60
SHIFTS = range(-10, 46)
BOOT, SEED = 1000, 1


def _nepal_level() -> pd.Series:
    d = pd.read_csv(Path(os.environ["AA_DATA_DIR"]) / DHM_FILE, parse_dates=["date"])
    return d.set_index("date")["Chatara"].dropna().rename("level")


def stations() -> list[dict]:
    """One entry per gauge: the framework, the season, the gauge's level and the two models."""
    out = [
        {
            "framework": "Chad 2025",
            "station": "N'Djamena",
            "months": [8, 9, 10, 11],
            "gauge": load_dre_tp(),
            "incumbent": "GloFAS v4",
            "google": reanalysis("2026", station_basins.used("N'Djamena (Chari)")),
            "glofas": glofas_tcd_ndjamena(),
        },
        {
            "framework": "Nepal 2025",
            "station": "Chatara",
            "months": [6, 7, 8, 9],
            "gauge": _nepal_level(),
            "incumbent": "GloFAS v4",
            "google": reanalysis("2026", station_basins.used("Chatara (Koshi)")),
            "glofas": glofas_npl("Chatara"),
        },
        {
            "framework": "Bangladesh 2025",
            "station": "Bahadurabad",
            "months": [6, 7, 8, 9],
            "gauge": load_ffwc_bahadurabad(),
            "incumbent": "GloFAS v4",
            "google": reanalysis("2026", station_basins.used("Bahadurabad (Jamuna)")),
            "glofas": glofas_bgd_bahadurabad(),
        },
    ]
    for st, (_river, fname, hybas) in SOM_GAUGES.items():
        out.append(
            {
                "framework": "Somalia, Deyr",
                "station": st.replace("_", " ").title(),
                "months": [10, 11, 12],
                "gauge": load_level(fname),
                "incumbent": "GloFAS v5",
                "google": reanalysis("2026", hybas),
                "glofas": glofas_som(st),
            }
        )
    return out


def season_peaks(s: pd.Series, months: list[int], need: float) -> pd.Series:
    """Highest value of each season with at least `need` of its days present."""
    x = s[s.index.month.isin(months)]
    days = pd.Series(1, index=x.index).groupby(x.index.year).size()
    ok = [
        y
        for y in days.index
        if days[y] >= need * sum(pd.Period(f"{y}-{m:02d}").days_in_month for m in months)
    ]
    return x.groupby(x.index.year).max().loc[ok]


def best_shift(
    gauge: pd.Series, model: pd.Series, months: list[int], years: list[int]
) -> tuple[float, int, int]:
    """(rho, shift, paired days) at the shift where daily rank correlation is highest, over the
    gauge's days in the counted seasons only."""
    g = gauge[gauge.index.month.isin(months) & gauge.index.year.isin(years)]
    best = (np.nan, 0, 0)
    for k in SHIFTS:
        m = model.copy()
        m.index = m.index + pd.Timedelta(days=k)  # model's day t-k set against gauge's day t
        j = pd.concat([g, m], axis=1, join="inner").dropna()
        if len(j) < MIN_DAYS:
            continue
        r = stats.spearmanr(j.iloc[:, 0], j.iloc[:, 1]).statistic
        if np.isnan(best[0]) or r > best[0]:
            best = (float(r), k, len(j))
    return best


def _rho(a: np.ndarray, b: np.ndarray) -> float:
    if np.ptp(a) == 0 or np.ptp(b) == 0:
        return np.nan
    return float(stats.spearmanr(a, b).statistic)


def score(st: dict, rng) -> list[dict]:
    months = st["months"]
    gp = season_peaks(st["gauge"], months, COVER)
    mp = {k: season_peaks(st[k], months, 1.0) for k in ("google", "glofas")}
    years = sorted(set(gp.index) & set(mp["google"].index) & set(mp["glofas"].index))
    base = {"framework": st["framework"], "station": st["station"], "months": "-".join(map(str, months))}
    n = len(years)
    rows = [
        {
            **base,
            "series": "gauge",
            "label": "gauge level",
            "n_seasons": n,
            "first_year": years[0] if years else None,
            "last_year": years[-1] if years else None,
            "trend_rho": _rho(np.array(years), gp.loc[years].values) if n >= MIN_SEASONS else np.nan,
        }
    ]
    g = gp.loc[years].values
    common = st["google"].index.intersection(st["glofas"].index)
    draws = rng.integers(0, n, size=(BOOT, n)) if n >= MIN_SEASONS else None
    reps = {}
    for key, label in (("google", "Google 2026"), ("glofas", st["incumbent"])):
        m = mp[key].loc[years].values
        r = {**base, "series": key, "label": label, "n_seasons": n}
        if n >= MIN_SEASONS:
            r["peak_rho"] = _rho(g, m)
            reps[key] = np.array([_rho(g[i], m[i]) for i in draws])
            r["peak_rho_lo"], r["peak_rho_hi"] = np.nanpercentile(reps[key], [5, 95])
            r["trend_rho"] = _rho(np.array(years), m)
            # drift: the gauge's rank among its seasons minus the model's, against the year
            gap = stats.rankdata(g) - stats.rankdata(m)
            r["drift_rho"] = _rho(np.array(years), gap)
        # the days both models have, so the two are scored on the same days of the same seasons
        rho, shift, nd = best_shift(st["gauge"], st[key].loc[common], months, years)
        r.update({"daily_rho": rho, "daily_shift": shift, "n_days": nd})
        rows.append(r)
    if reps:
        d = reps["google"] - reps["glofas"]
        rows[1]["peak_diff"] = rows[1]["peak_rho"] - rows[2]["peak_rho"]
        rows[1]["peak_diff_lo"], rows[1]["peak_diff_hi"] = np.nanpercentile(d, [5, 95])
    return rows


def main() -> int:
    rng = np.random.default_rng(SEED)
    rows = []
    for st in stations():
        rows += score(st, rng)
        r = rows[-2:]
        print(
            f"{st['framework']:16s} {st['station']:12s} seasons={r[0]['n_seasons']:>3} "
            f"peak G/I={r[0].get('peak_rho', np.nan):.2f}/{r[1].get('peak_rho', np.nan):.2f} "
            f"daily G/I={r[0]['daily_rho']:.2f}/{r[1]['daily_rho']:.2f} "
            f"drift G/I={r[0].get('drift_rho', np.nan):.2f}/{r[1].get('drift_rho', np.nan):.2f}"
        )
    df = pd.DataFrame(rows)
    provenance.write_table(
        df,
        "rescore/gauge_skill.csv",
        script=__file__,
        inputs={
            "gauges": "DRE N'Djamena (blob), DHM Chatara ($AA_DATA_DIR), FFWC Bahadurabad ($AA_DATA_DIR), SWALIM (blob)",
            "models": "GRRR 2026 reanalysis; GloFAS v4 (Chad, Nepal, Bangladesh) and v5 (Somalia) as in incumbents.py",
            "season_cover": COVER,
            "min_seasons": MIN_SEASONS,
            "shifts_days": f"{SHIFTS.start} to {SHIFTS.stop - 1}",
            "bootstrap": f"{BOOT} draws of seasons, seed {SEED}",
        },
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
