"""Nigeria: GRRR reanalysis against GRDC observed discharge, same code on both releases.

This is the benchmark's own observational test. The endorsed Nigeria framework did not use
GRDC: it selected and scored its gauges against FloodScan flood extent. GRDC is the only
observed discharge held for Nigeria, and an exploration notebook in the spoke repository
(`ds-aa-nga-flooding`, branch feat/niger-benue-multistate-monitoring,
`exploration/2026/08_grdc_gauge_compare.ipynb`) had compared the 2023 bucket with it. This
script reproduces that notebook and re-runs it on the November 2026 release:

- GRDC daily discharge from blob (`ds-aa-nga-flooding/raw/grdc/GRDC-Daily.nc`), -999 masked;
- daily Spearman over the overlapping days;
- wet-season (Jul-Nov) annual maxima, years kept only with >= 120 wet-season observations and
  no gap > 14 days in Aug-Oct; stations kept with >= 15 valid years;
- empirical 3-yr and 5-yr thresholds on each side (quantile 1 - 1/RP of the annual maxima);
  years each side flags; hits, misses, false alarms, F1; annual-peak Spearman.
- years limited to 1981-2023, the years both releases cover in full, so they score the same years.

Each station is scored on the basin its GRDC coordinates fall in (results/stations/
stations.csv, `basin_role` = "used") and, as labelled extra rows, on the basin the notebook
used (`basin_role` = "recorded"), so the notebook's numbers can still be reproduced.

Usage:
    uv run scripts/rescore_nga.py --release 2026
Writes results/rescore/nga_<release>.csv.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
import xarray as xr
from scipy import stats

sys.path.insert(0, str(Path(__file__).parent))
import provenance
import station_basins
from grrr_releases import BASES, empirical_quantile_threshold, reanalysis
from stations import STATIONS

import cache

FRAMEWORK = "Nigeria, benchmark gauge test"
GRDC_BLOB = "ds-aa-nga-flooding/raw/grdc/GRDC-Daily.nc"


def mapping() -> list[tuple[int, str, str, str, str]]:
    """(GRDC id, station, hybas id, basin role, label) for every basin listed per station."""
    out = []
    for st in STATIONS:
        if st.framework != FRAMEWORK:
            continue
        name = st.name.split(" (GRDC")[0]
        for hybas, role, label in station_basins.listed(st.name):
            out.append((st.grdc_id, name, hybas, role, label))
    return out


WET = [7, 8, 9, 10, 11]
PEAK = [8, 9, 10]
MIN_WET_OBS, MAX_GAP, MIN_YEARS = 120, 14, 15
RPS = [3, 5]
# the years both releases cover in full (the 2023 bucket runs 1 Jan 1980 to 23 Dec 2023, the
# 2026 release 31 Dec 1980 to 30 Dec 2025), so both are scored on the same years and the
# comparison is paired
COMMON_YEARS = range(1981, 2024)


def load_grdc() -> pd.DataFrame:
    ds = xr.open_dataset(cache.blob(GRDC_BLOB), engine="netcdf4")
    df = (
        ds["runoff_mean"]
        .to_dataframe()
        .reset_index()
        .rename(columns={"time": "date", "id": "grdc_id", "runoff_mean": "obs"})
    )
    df["obs"] = df["obs"].where(df["obs"] > -900)
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    return df.dropna()


def valid_wet_years(obs: pd.Series) -> list[int]:
    out = []
    w = obs[obs.index.month.isin(WET)]
    for y, g in w.groupby(w.index.year):
        if len(g) < MIN_WET_OBS:
            continue
        pk = g[g.index.month.isin(PEAK)]
        if pk.empty:
            continue
        days = pd.date_range(pk.index.min(), pk.index.max())
        present = pd.Series(False, index=days)
        present[pk.index] = True
        runs = (~present).astype(int).groupby(present.cumsum()).sum()
        if runs.max() > MAX_GAP:
            continue
        out.append(int(y))
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--release", choices=["2023", "2026"], required=True)
    a = p.parse_args(argv)
    grdc = load_grdc()
    rows = []
    for gid, station, hid, role, label in mapping():
        obs = grdc[grdc.grdc_id == gid].set_index("date")["obs"].sort_index()
        if obs.empty:
            raise KeyError(f"GRDC {gid} ({station}) has no data in GRDC-Daily.nc")
        q = reanalysis(a.release, hid)
        j = pd.concat([obs, q], axis=1, join="inner").dropna()
        daily_rho = float(stats.spearmanr(j["obs"], j["q"])[0]) if len(j) > 30 else float("nan")
        years = valid_wet_years(obs)
        years = [y for y in years if y in set(q.index.year) and y in COMMON_YEARS]
        row = {
            "release": a.release,
            "grdc_id": gid,
            "station": station,
            "hybas": hid,
            "basin_role": role,
            "basin_label": label,
            "n_days_overlap": len(j),
            "daily_rho": daily_rho,
            "n_valid_years": len(years),
        }
        if len(years) < MIN_YEARS:
            row["excluded"] = f"only {len(years)} valid wet-season years"
            rows.append(row)
            continue
        ow = obs[obs.index.month.isin(WET)]
        qw = q[q.index.month.isin(WET)]
        ann = pd.DataFrame(
            {"obs_max": ow.groupby(ow.index.year).max(), "q_max": qw.groupby(qw.index.year).max()}
        ).loc[years]
        # a release that starts on 31 Dec leaves its first year without a wet season: drop it
        ann = ann.dropna()
        years = [int(y) for y in ann.index]
        row["n_valid_years"] = len(years)
        row["peak_rho"] = float(stats.spearmanr(ann.obs_max, ann.q_max)[0])
        for rp in RPS:
            to = empirical_quantile_threshold(ann.obs_max, rp)
            tq = empirical_quantile_threshold(ann.q_max, rp)
            oe, qe = ann.obs_max >= to, ann.q_max >= tq
            tp, fp, fn = int((oe & qe).sum()), int((~oe & qe).sum()), int((oe & ~qe).sum())
            row[f"obs_years_{rp}yr"] = ",".join(str(y) for y in ann.index[oe])
            row[f"model_years_{rp}yr"] = ",".join(str(y) for y in ann.index[qe])
            row[f"hits_{rp}yr"], row[f"false_alarms_{rp}yr"], row[f"misses_{rp}yr"] = tp, fp, fn
            row[f"f1_{rp}yr"] = 2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else float("nan")
        rows.append(row)
        print(
            f"{station:12s} {hid}  overlap {len(j)} d  daily rho {daily_rho:.3f}  years {len(years)}  peak rho {row['peak_rho']:.2f}  F1 3yr {row['f1_3yr']:.2f}  5yr {row['f1_5yr']:.2f}",
            flush=True,
        )
    df = pd.DataFrame(rows)
    provenance.write_table(
        df,
        f"rescore/nga_{a.release}.csv",
        script=__file__,
        inputs={
            "grrr": BASES[a.release],
            "stations": "results/stations/stations.csv",
            "grdc": f"projects/{GRDC_BLOB}",
            "years": f"{COMMON_YEARS[0]}-{COMMON_YEARS[-1]}",
            "wet_months": WET,
            "min_valid_years": MIN_YEARS,
        },
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
