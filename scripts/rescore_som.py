"""Somalia, station-skill layer: GRRR reanalysis against the SWALIM gauges, same code on both releases.

Reproduces the three published tables of `ds-aa-som-floods` (2023 bucket) and re-runs them on
the November 2026 release:

- `som_ms_pair_metrics` (notebook 06): best-lag Spearman of the model's daily discharge against
  the river's reference gauge level (Luuq for the Juba, Belet Weyne for the Shabelle), per
  season, lags -10..30, 1998-2023, at least 60 paired days. Also reported against the station's
  own gauge, which is the question the benchmark asks. The gauge is shifted by calendar days.
  The spoke shifts it by rows of a record that has gaps, which pairs a model day with a
  reading from another date across each gap; that convention is computed too, for the 2023
  bucket only (`daily_rho_ref_rowshift`), so the published table can be reproduced, and is
  used for nothing else. The two differ by under 0.01 here. `lag_ref_at_bound` marks a best
  lag that sits on the edge of the range searched, where the true lag may lie beyond it.
- `som_ms_peak_correlations`: Spearman of seasonal maxima, model vs gauge.
- `som_model_gauge_scores` (notebook 02): episode POD and FAR. Gauge episodes = days at or above
  the station's post-2000 Weibull RP3 level (annual maxima, years >= 2000), grouped with a
  14-day recession gap; model episodes the same on the model's RP3/RP4/RP5 discharge; an
  episode counts as hit when another overlaps it within 7 days; joint window 2002-01-01 to
  2023-12-23. The baseline took Google's RP3/4/5 from the Flood Hub API thresholds; this script
  derives them by Weibull on the reanalysis over the same window (`derived`) and, for 2026,
  also reads the release's shipped table (`shipped`). The difference is reported, not hidden.
- The same episode counts split by the rainy season an episode starts in (`episodes_by_season`:
  March to August is Gu and its recession, September to February is Deyr and its recession).
  The adopted mechanism gives each season's windows one model, so `gauge_tests.py` needs each
  model's hits and false alarms by season. The two halves add up to the annual row.

Seasons follow the repo: Gu = Mar-May, Deyr = Oct-Dec (the proxy check used Apr-Jun for Gu).

`--release glofas_v5` runs the same code on the proposal's other incumbent leg, the GloFAS v5
reanalysis per station from the spoke's blob (1999-2023); it has no shipped return-period table,
so only the `derived` convention is scored.

The Google basin of each gauge is the one the spoke's constants record, read from
results/stations/stations.csv.

`--release published` scores nothing: it copies the spoke's own published tables for the
Google leg (`som_ms_pair_metrics` and `som_model_gauge_scores`) for the seven gauges, so the
site can show the published number beside each rerun without anyone retyping it. The spoke
may rewrite those tables, so they are read from a dated copy under this project's blob prefix
(`PUBLISHED_COPY`); `--snapshot-published` takes a new copy of the spoke's tables as they are
today.

Usage:
    uv run scripts/rescore_som.py --release 2023
    uv run scripts/rescore_som.py --release 2026
    uv run scripts/rescore_som.py --release glofas_v5
    uv run scripts/rescore_som.py --release published
    uv run scripts/rescore_som.py --snapshot-published   # only to move to a newer copy
Writes results/rescore/som_<release>.csv (one row per station, season, metric block).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import ocha_stratus as stratus
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).parent))
import provenance
import station_basins
from grrr_releases import BASES, reanalysis, shipped_return_periods, weibull_threshold
from incumbents import glofas_som
from paths import CACHE, PROJECT_PREFIX

import cache

STAGE = "dev"
PREFIX = "ds-aa-som-floods/raw/swalim"
_FILES = {  # station: (river, SWALIM file)   -- from ds-aa-som-floods constants
    "dollow": ("juba", "snrfa_level_data_JB009 - Dollow.csv"),
    "luuq": ("juba", "snrfa_level_data_JB001 - Luuq.csv"),
    "bardheere": ("juba", "snrfa_level_data_JB002 - Bardheere.csv"),
    "bualle": ("juba", "snrfa_level_data_JB010 - Bualle.csv"),
    "belet_weyne": ("shabelle", "snrfa_level_data_SH001 - Belet Weyne.csv"),
    "bulo_burti": ("shabelle", "snrfa_level_data_SH002 - Bulo Burti.csv"),
    "jowhar": ("shabelle", "snrfa_level_data_SH004 - Jowhar.csv"),
}
# station: (river, SWALIM file, Google basin); the basin is the one results/stations/stations.csv uses
GAUGES = {
    st: (river, f, station_basins.used(st.replace("_", " ").title()))
    for st, (river, f) in _FILES.items()
}
REFERENCE = {"juba": "luuq", "shabelle": "belet_weyne"}
SEASONS = {"gu": [3, 4, 5], "deyr": [10, 11, 12]}
YEARS = (1998, 2023)
MIN_LAG, MAX_LAG, MIN_OBS = -10, 30, 60
WINDOW = (pd.Timestamp("2002-01-01"), pd.Timestamp("2023-12-23"))
GAP_DAYS, TOL_DAYS = 14, 7


def load_level(fname: str) -> pd.Series:
    df = stratus.load_csv_from_blob(f"{PREFIX}/{fname}", stage=STAGE)
    if len(df) == 0:
        raise ValueError(f"{fname}: header-only file, no readings")
    fmt = "%d/%m/%Y" if df["date"].str.contains("/", na=False).any() else "%Y-%m-%d"
    df["date"] = pd.to_datetime(df["date"], format=fmt)
    s = df.drop_duplicates("date").set_index("date")["level(m)"].sort_index().dropna()
    return s.rename("level")


def best_lag_corr(model: pd.Series, bench: pd.Series, months: list[int], by_rows: bool = False):
    """(rho, lag in days, paired days) at the lag with the strongest rank correlation; a
    positive lag pairs a model day with the gauge that many days later. The gauge is put on a
    daily calendar first, so a lag is a number of days whatever gaps its record has.
    `by_rows` shifts the record as it is stored instead, gaps and all: the spoke's convention,
    for reproducing its table. (nan, None, 0) when no lag has MIN_OBS paired days."""
    m = model[model.index.month.isin(months)]
    m = m[(m.index.year >= YEARS[0]) & (m.index.year <= YEARS[1])]
    b = bench if by_rows else bench.asfreq("D")
    best = (float("nan"), None, 0)
    for lag in range(MIN_LAG, MAX_LAG + 1):
        j = pd.concat([m, b.shift(-lag)], axis=1, join="inner").dropna()
        if len(j) < MIN_OBS:
            continue
        r, _ = stats.spearmanr(j.iloc[:, 0], j.iloc[:, 1])
        if best[1] is None or abs(r) > abs(best[0]):
            best = (float(r), lag, len(j))
    return best


def seasonal_max(s: pd.Series, months: list[int]) -> pd.Series:
    sub = s[s.index.month.isin(months)]
    sub = sub[(sub.index.year >= YEARS[0]) & (sub.index.year <= YEARS[1])]
    return sub.groupby(sub.index.year).max().dropna()


def episodes(mask: pd.Series, gap_days: int = GAP_DAYS) -> list[tuple]:
    days = mask.index[mask]
    if not len(days):
        return []
    out, s, p = [], days[0], days[0]
    for d in days[1:]:
        if (d - p).days > gap_days:
            out.append((s, p))
            s = d
        p = d
    out.append((s, p))
    return out


def hits(a: list[tuple], b: list[tuple], tol: int = TOL_DAYS) -> int:
    t = pd.Timedelta(days=tol)
    return sum(any(bs <= e + t and be >= s - t for bs, be in b) for s, e in a)


# the rainy season an episode belongs to, by the month it starts in
HALF_YEARS = {"gu": (3, 4, 5, 6, 7, 8), "deyr": (9, 10, 11, 12, 1, 2)}


def rp_interp(rp2: float, rp5: float, target: float) -> float:
    """Notebook 02's interpolation between published RP2 and RP5 on the Gumbel reduced variate."""
    yT = lambda T: -np.log(-np.log(1 - 1 / T))
    return rp2 + (rp5 - rp2) * (yT(target) - yT(2)) / (yT(5) - yT(2))


SPOKE_TABLES = "ds-aa-som-floods/processed/workflow"  # the spoke's own; it may rewrite them
TABLES = ("som_ms_pair_metrics", "som_model_gauge_scores")
# this project's copy of those two tables, named for the day the spoke last wrote them
PUBLISHED_COPY = f"{PROJECT_PREFIX}/raw/som_spoke_tables/2026-08-27"


def _spoke_dates() -> dict[str, str]:
    cc = stratus.get_container_client("projects", STAGE)
    return {
        n: cc.get_blob_client(f"{SPOKE_TABLES}/{n}.parquet")
        .get_blob_properties()
        .last_modified.date()
        .isoformat()
        for n in TABLES
    }


def snapshot_published() -> int:
    """Copy the spoke's two tables as they are today to a folder under this project's prefix
    named for the later of their two write dates. An existing copy is never overwritten: the
    same date with different bytes raises."""
    cc = stratus.get_container_client("projects", STAGE)
    folder = f"{PROJECT_PREFIX}/raw/som_spoke_tables/{max(_spoke_dates().values())}"
    for n in TABLES:
        raw = cc.get_blob_client(f"{SPOKE_TABLES}/{n}.parquet").download_blob().readall()
        dest = cc.get_blob_client(f"{folder}/{n}.parquet")
        if dest.exists():
            if dest.download_blob().readall() != raw:
                raise ValueError(
                    f"{folder}/{n}.parquet exists and differs from the spoke's table of the same date"
                )
            print(f"already copied: {folder}/{n}.parquet")
            continue
        tmp = CACHE / "tmp" / f"{n}.parquet"
        tmp.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_bytes(raw)
        cache.blob_upload(tmp, f"{folder}/{n}.parquet")
        tmp.unlink()
        print(f"copied: {folder}/{n}.parquet")
    if folder != PUBLISHED_COPY:
        print(f"the spoke's tables are newer than PUBLISHED_COPY; to use them set it to {folder!r}")
    return 0


def published() -> int:
    """The spoke's published numbers for the Google leg at the seven gauges, from this project's
    dated copy of the spoke's two tables."""
    try:
        files = {n: cache.blob(f"{PUBLISHED_COPY}/{n}.parquet") for n in TABLES}
    except FileNotFoundError as e:
        raise FileNotFoundError(
            f"{e}; take the copy with `rescore_som.py --snapshot-published`"
        ) from e
    pair, score = (pd.read_parquet(files[n]) for n in TABLES)
    newer = {n: d for n, d in _spoke_dates().items() if d > PUBLISHED_COPY.rsplit("/", 1)[1]}
    if newer:
        print(
            f"note: the spoke has rewritten {sorted(newer)} since this copy ({newer}); the "
            "published values below are the copy's. `--snapshot-published` takes a new one.",
            file=sys.stderr,
        )
    g = pair[pair.source.isin(["google_grrr", "google"]) & pair.station.isin(GAUGES)]
    e = score[(score.source == "google") & score.station.isin(GAUGES) & (score.rp == "rp3")]
    if g.groupby(["station", "season"]).ngroups != 2 * len(GAUGES) or len(g) != 2 * len(GAUGES):
        raise ValueError(
            f"som_ms_pair_metrics: expected one Google row per gauge and season, found {len(g)}"
        )
    if len(e) != len(GAUGES) or set(e.obs_threshold) != {"rp3_post2000"}:
        raise ValueError(
            f"som_model_gauge_scores: expected one Google RP3 row per gauge, found {len(e)}"
        )
    rows = [
        {
            "block": "correlation",
            "station": r.station,
            "season": r.season,
            "daily_rho_ref": r.daily_rho,
            "best_lag_ref": r.best_lag,
            "peak_rho": r.peak_rho,
        }
        for r in g.itertuples()
    ] + [
        {
            "block": "episodes",
            "station": r.station,
            "season": "annual",
            "model_rp": 3,
            "obs_episodes": r.obs_episodes,
            "model_episodes": r.model_episodes,
            "POD": r.POD,
            "FAR": r.FAR,
        }
        for r in e.itertuples()
    ]
    provenance.write_table(
        pd.DataFrame(rows),
        "rescore/som_published.csv",
        script=__file__,
        inputs={
            "spoke_tables": f"projects/{PUBLISHED_COPY}/ ({', '.join(TABLES)})",
            "copied_from": f"projects/{SPOKE_TABLES}/",
        },
    )
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--release", choices=["2023", "2026", "glofas_v5", "published"])
    g.add_argument(
        "--snapshot-published",
        action="store_true",
        help="copy the spoke's two published tables, as they are today, to a dated folder",
    )
    a = p.parse_args(argv)
    if a.snapshot_published:
        return snapshot_published()
    if a.release == "published":
        return published()

    levels = {st: load_level(f) for st, (_, f, _) in GAUGES.items()}
    shipped = {}
    if a.release == "glofas_v5":
        models = {st: glofas_som(st) for st in GAUGES}
    else:
        models = {st: reanalysis(a.release, hid) for st, (_, _, hid) in GAUGES.items()}
        for st, (_, _, hid) in GAUGES.items():
            try:
                shipped[st] = shipped_return_periods(a.release, hid)
            except (KeyError, ValueError) as e:
                print(f"note: no shipped return periods for {st}: {e}", file=sys.stderr)

    rows = []
    for st, (river, _, _hid) in GAUGES.items():
        q = models[st]
        own = levels[st]
        ref = levels[REFERENCE[river]]
        # post-2000 RP3 on the gauge, annual maxima of years >= 2000 (notebook 02)
        am_obs = (
            own[own.index.year >= 2000]
            .groupby(own[own.index.year >= 2000].index.year)
            .max()
            .dropna()
        )
        rp3_obs = weibull_threshold(am_obs.values, 3) if len(am_obs) >= 8 else float("nan")
        # the same level as the Somalia repository computes it, for reproducing its table only
        rp3_obs_spoke = (
            weibull_threshold(am_obs.values, 3, as_written=True)
            if len(am_obs) >= 8
            else float("nan")
        )
        for season, months in SEASONS.items():
            r_ref, lag_ref, n_ref = best_lag_corr(q, ref, months)
            r_own, lag_own, n_own = best_lag_corr(q, own, months)
            pm, po = seasonal_max(q, months), seasonal_max(own, months)
            j = pd.concat([pm, po], axis=1, join="inner").dropna()
            peak_rho = (
                float(stats.spearmanr(j.iloc[:, 0], j.iloc[:, 1])[0])
                if len(j) >= 8
                else float("nan")
            )
            if lag_ref is None or lag_own is None:
                raise ValueError(
                    f"{st} {season}: no lag from {MIN_LAG} to {MAX_LAG} days has {MIN_OBS} paired days"
                )
            row_shift = {}
            if a.release == "2023":  # the spoke's convention, for the reproduction check only
                r_rows, lag_rows, _ = best_lag_corr(q, ref, months, by_rows=True)
                row_shift = {"daily_rho_ref_rowshift": r_rows, "best_lag_ref_rowshift": lag_rows}
            rows.append(
                {
                    "release": a.release,
                    "river": river,
                    "station": st,
                    "season": season,
                    "block": "correlation",
                    "daily_rho_ref": r_ref,
                    "best_lag_ref": lag_ref,
                    "lag_ref_at_bound": int(lag_ref in (MIN_LAG, MAX_LAG)),
                    **row_shift,
                    "n_ref": n_ref,
                    "daily_rho_own": r_own,
                    "best_lag_own": lag_own,
                    "lag_own_at_bound": int(lag_own in (MIN_LAG, MAX_LAG)),
                    "n_own": n_own,
                    "peak_rho_own": peak_rho,
                    "n_seasons": len(j),
                }
            )
        # episode scores, annual, joint window
        jw = pd.concat([q, own], axis=1, join="inner").loc[WINDOW[0] : WINDOW[1]].dropna()
        if len(jw) < 1000 or np.isnan(rp3_obs):
            print(
                f"note: {st}: {len(jw)} joint days, rp3_obs={rp3_obs}; episode scores skipped",
                file=sys.stderr,
            )
            continue
        obs_eps = episodes(jw["level"] >= rp3_obs)
        obs_eps_spoke = episodes(jw["level"] >= rp3_obs_spoke)
        am_q = jw["q"].groupby(jw.index.year).max()
        for conv in ["derived", "shipped"]:
            if conv == "shipped" and st not in shipped:
                continue
            for T in [3, 4, 5]:
                if conv == "derived":
                    thr = weibull_threshold(am_q.values, T)
                    thr_spoke = weibull_threshold(am_q.values, T, as_written=True)
                else:
                    sp = shipped[st]
                    thr = sp[float(T)] if float(T) in sp else rp_interp(sp[2.0], sp[5.0], T)
                    thr_spoke = thr
                mod_eps = episodes(jw["q"] >= thr)
                # the same counts on the repository's levels (decision 0009): a day exactly on a
                # level reaches it or not by rounding there
                mod_eps_spoke = episodes(jw["q"] >= thr_spoke)
                hit_spoke = hits(obs_eps_spoke, mod_eps_spoke)
                fa_spoke = len(mod_eps_spoke) - hits(mod_eps_spoke, obs_eps_spoke)
                n_hit = hits(obs_eps, mod_eps)  # observed episodes a model episode overlaps
                n_fa = len(mod_eps) - hits(
                    mod_eps, obs_eps
                )  # model episodes no observed one overlaps
                pod = n_hit / len(obs_eps) if obs_eps else float("nan")
                far = n_fa / len(mod_eps) if mod_eps else float("nan")
                rows.append(
                    {
                        "release": a.release,
                        "river": river,
                        "station": st,
                        "season": "annual",
                        "block": "episodes",
                        "rp_convention": conv,
                        "model_rp": T,
                        "threshold_m3s": thr,
                        "obs_rp3_level_m": rp3_obs,
                        "obs_episodes": len(obs_eps),
                        "model_episodes": len(mod_eps),
                        "hits": n_hit,
                        "false_alarms": n_fa,
                        "POD": pod,
                        "FAR": far,
                        "n_joint_days": len(jw),
                        "obs_episodes_spoke": len(obs_eps_spoke),
                        "model_episodes_spoke": len(mod_eps_spoke),
                        "POD_spoke": hit_spoke / len(obs_eps_spoke)
                        if obs_eps_spoke
                        else float("nan"),
                        "FAR_spoke": fa_spoke / len(mod_eps_spoke)
                        if mod_eps_spoke
                        else float("nan"),
                    }
                )
                for half, months in HALF_YEARS.items():
                    obs_h = [e for e in obs_eps if e[0].month in months]
                    mod_h = [e for e in mod_eps if e[0].month in months]
                    rows.append(
                        {
                            "release": a.release,
                            "river": river,
                            "station": st,
                            "season": half,
                            "block": "episodes_by_season",
                            "rp_convention": conv,
                            "model_rp": T,
                            "threshold_m3s": thr,
                            "obs_rp3_level_m": rp3_obs,
                            "obs_episodes": len(obs_h),
                            "model_episodes": len(mod_h),
                            # an observed episode is caught by a model episode of either half
                            "hits": hits(obs_h, mod_eps),
                            "false_alarms": len(mod_h) - hits(mod_h, obs_eps),
                            "n_joint_days": len(jw),
                        }
                    )
    df = pd.DataFrame(rows)
    provenance.write_table(
        df,
        f"rescore/som_{a.release}.csv",
        script=__file__,
        inputs={
            "model": "projects/ds-aa-som-floods/processed/discharge_daily_glofas_v5.parquet plus the EWDS extension"
            if a.release == "glofas_v5"
            else BASES[a.release],
            "stations": "results/stations/stations.csv",
            "swalim": f"projects/{PREFIX}",
            "years": f"{YEARS[0]}-{YEARS[1]}",
            "episode_window": f"{WINDOW[0].date()} to {WINDOW[1].date()}",
            "seasons": SEASONS,
        },
    )
    pd.set_option("display.width", 250)
    c = df[df.block == "correlation"]
    print(
        c[
            [
                "station",
                "season",
                "daily_rho_ref",
                "best_lag_ref",
                "daily_rho_own",
                "best_lag_own",
                "peak_rho_own",
                "n_seasons",
            ]
        ]
        .round(3)
        .to_string(index=False)
    )
    e = df[(df.block == "episodes") & (df.model_rp == 3)]
    print(
        e[
            [
                "station",
                "rp_convention",
                "threshold_m3s",
                "obs_episodes",
                "model_episodes",
                "POD",
                "FAR",
            ]
        ]
        .round(2)
        .to_string(index=False)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
