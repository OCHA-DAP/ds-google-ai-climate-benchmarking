"""The model each framework's design was scored on (the incumbent), as daily reanalysis series.

The benchmark's headline comparison is incumbent against GRRR November 2026. GRRR 2023 (the
earlier Flood Hub model) is the incumbent for Nigeria 2026 and for the Gu windows of the
Somalia mechanism; Somalia's Deyr windows and every other model-based flood framework in the
portfolio ran on GloFAS, and Niger on the ABN gauge alone. Which model a framework ran on is
a fact about the framework: it is recorded with its source in reference/frameworks.toml
(`runs_on`), and the labels below are only the short names tables and figures print. Sources
of the series, all read from the team's own copies:

- Bangladesh 2025: GloFAS v4 reanalysis at Bahadurabad, the spoke's station-extracted per-year
  files on the shared drive (`public/processed/bgd/glofas/bgd_cems-glofas-historical_v4_<year>_*
  _processed.nc`, 1979-2022). The framework was calibrated on v3.1 and runs on v4; a v3 file
  (`bgd_cems-glofas-historical_v3.nc`) is also there and not used here.
- Nepal 2025: GloFAS v4 reanalysis at Chatara / Chisapani
  (`public/processed/npl/glofas/npl_cems-glofas-historical_v4.nc`, 1979-2023).
- Chad 2025: GloFAS v4 reanalysis at N'Djamena, dev blob
  `pa-aa-tcd-flooding/processed/glofas/glofas_reanalysis_ndjamena.parquet` (1979-2024).
- Somalia: GloFAS v5 reanalysis per SWALIM station, dev blob
  `ds-aa-som-floods/processed/discharge_daily_glofas_v5.parquet` (1999-2023).

Every loader raises when the file, variable or station is missing; none returns a partial series.

Years after the spoke copy's end come from the extension `scripts/fetch_glofas_recent.py`
fetched from the Copernicus Early Warning Data Store at the same cells, kept on the project
blob (`processed/glofas_recent/glofas_recent.parquet`) and read through cache/. Each loader
appends its rows and raises if a gap would be left between the spoke record and the fetched
years, or if the fetched years do not hold one value a day (the days the store did not
serve, `STORE_GAPS`, apart). The extension is required: a loader that cannot read it raises, because
a series that silently ended at the spoke copy would blank the last years of the ledger
without a trace.
"""

from __future__ import annotations

import glob
import os
from pathlib import Path

import ocha_stratus as stratus
import pandas as pd
import xarray as xr
from paths import PROJECT_PREFIX

import cache

# framework -> label used in tables and figures for the incumbent column
INCUMBENT = {
    "Nigeria 2026": "GRRR 2023",
    "Somalia": "GRRR 2023 in Gu, GloFAS v5 in Deyr",
    "Nepal 2025 (Chatara)": "GloFAS v4",
    "Chad 2025": "GloFAS v4",
    "Bangladesh 2025 (Bahadurabad)": "GloFAS v4",
    "Niger 2025": "ABN gauge",
}


def _root() -> Path:
    return Path(os.environ["AA_DATA_DIR"])


RECENT_BLOB = f"{PROJECT_PREFIX}/processed/glofas_recent/glofas_recent.parquet"

# Days the store did not serve when the years were fetched (November 2026), in each series'
# own day stamp. The GloFAS v4 consolidated files hold no value for the 24 hours of
# 31 December 2024: the 2024 file ends one stamp early and the 2025 file starts on the next
# one (the team mirror of the same product lacks it too, impact_eval/pull.py). Bangladesh
# keeps the end-of-window stamp, so there the day is 1 January 2025. Chad's fetched years
# start after it, and its spoke copy has the day; v5 (Somalia) has it. These are the only
# days a fetched series may lack: any other hole raises.
STORE_GAPS = {
    "Nepal 2025 (Chatara)": ("2024-12-31",),
    "Bangladesh 2025 (Bahadurabad)": ("2025-01-01",),
}


def daily_problem(days: pd.DatetimeIndex, framework: str) -> str | None:
    """What stops a sorted run of days from holding each day once, or None when nothing does.
    A day the store did not serve for the framework (STORE_GAPS) is not a problem."""
    days = days.normalize()
    if days.has_duplicates:
        again = days[days.duplicated()]
        return f"{len(again)} day(s) repeated, first {again[0].date()}"
    lacking = pd.date_range(days[0], days[-1], freq="D").difference(days)
    lacking = lacking.difference(pd.DatetimeIndex(STORE_GAPS.get(framework, ())))
    if len(lacking):
        return (
            f"{len(lacking)} day(s) missing between {days[0].date()} and {days[-1].date()}, "
            f"first {lacking[0].date()}"
        )
    return None


def _extend(s: pd.Series, framework: str, station: str) -> pd.Series:
    """Append the EWDS-fetched years for this station to the spoke series."""
    r = pd.read_parquet(cache.blob(RECENT_BLOB))
    r = r[(r.framework == framework) & (r.station == station)]
    if r.empty:
        raise KeyError(f"the EWDS extension has no rows for {framework} / {station}")
    r = r.set_index(pd.to_datetime(r["date"]).dt.normalize())["q"].sort_index()
    r = r[r.index > s.index.max()]
    if r.empty:
        return s
    if (r.index.min() - s.index.max()).days > 1:
        raise ValueError(
            f"{framework}/{station}: spoke record ends {s.index.max().date()}, fetched years start "
            f"{r.index.min().date()}; fetch the missing years first"
        )
    problem = daily_problem(r.index, framework)
    if problem:
        raise ValueError(
            f"{framework}/{station}: the fetched years do not hold one value a day ({problem}); "
            "run fetch_glofas_recent.py for the missing years"
        )
    return pd.concat([s, r]).rename("q")


def glofas_bgd_bahadurabad() -> pd.Series:
    files = sorted(
        glob.glob(
            str(
                _root()
                / "public/processed/bgd/glofas/bgd_cems-glofas-historical_v4_[0-9]*_processed.nc"
            )
        )
    )
    if len(files) < 40:
        raise FileNotFoundError(
            f"expected ~44 yearly GloFAS v4 files for Bangladesh, found {len(files)}"
        )
    parts = []
    for f in files:
        ds = xr.open_dataset(f)
        if "Bahadurabad" not in ds.data_vars:
            raise KeyError(f"{f}: no Bahadurabad variable")
        parts.append(ds["Bahadurabad"].to_series())
    s = pd.concat(parts).sort_index()
    s.index = pd.to_datetime(s.index).normalize()
    if s.index.duplicated().any() or s.isna().any():
        raise ValueError("Bangladesh GloFAS v4: duplicated days or NaN in the concatenated series")
    return _extend(s.rename("q"), "Bangladesh 2025 (Bahadurabad)", "Bahadurabad")


def glofas_npl(station: str) -> pd.Series:
    ds = xr.open_dataset(_root() / "public/processed/npl/glofas/npl_cems-glofas-historical_v4.nc")
    if station not in ds.data_vars:
        raise KeyError(f"Nepal GloFAS v4 file has {list(ds.data_vars)}, not {station}")
    s = ds[station].to_series().dropna()
    s.index = pd.to_datetime(s.index).normalize()
    return _extend(
        s[~s.index.duplicated()].sort_index().rename("q"), "Nepal 2025 (Chatara)", station
    )


def glofas_tcd_ndjamena() -> pd.Series:
    df = stratus.load_parquet_from_blob(
        "pa-aa-tcd-flooding/processed/glofas/glofas_reanalysis_ndjamena.parquet", stage="dev"
    )
    tcol = "time" if "time" in df.columns else "valid_time"
    s = df.set_index(pd.to_datetime(df[tcol]).dt.normalize())["dis24"].sort_index()
    return _extend(s[~s.index.duplicated()].rename("q"), "Chad 2025", "ndjamena")


def glofas_som(station: str) -> pd.Series:
    df = stratus.load_parquet_from_blob(
        "ds-aa-som-floods/processed/discharge_daily_glofas_v5.parquet", stage="dev"
    )
    sub = df[df.station == station]
    if sub.empty:
        raise KeyError(f"Somalia GloFAS v5 parquet has no station {station!r}")
    s = sub.set_index(pd.to_datetime(sub["date"]).dt.normalize())["discharge"].sort_index()
    return _extend(s[~s.index.duplicated()].dropna().rename("q"), "Somalia", station)
