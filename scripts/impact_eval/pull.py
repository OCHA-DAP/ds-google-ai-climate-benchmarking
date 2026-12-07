"""Stage 3: both reanalyses at the kept points, reduced per country to annual maxima, Weibull
levels and flags (point_year) and per-point agreement statistics (agreement).

Reads the Google reanalysis straight from the public bucket in its 128-basin chunks and
GloFAS from the team mirror by inner chunk; nothing is copied out, both stores serve a
point's history in under a second. One country at a time, points in store order in batches,
each batch two array reads that zarr fetches concurrently.

Time: Google labels day T the window [T, T+1d]; GloFAS stamps the window end, so GloFAS stamp
T+1 is paired with Google day T. Both are cut to YEARS (1981-2024). GloFAS stamp 2025-01-01
(Google day 2024-12-31) is not in the mirror (the consolidated product ends at the 2024-12-31
stamp), so 2024 has 365 valid GloFAS days; a year needs MIN_DAYS_PER_YEAR valid days for an
annual maximum. Any other NaN on a GloFAS land cell is an error. A Google series with NaN
days is recorded (valid_days_google) and the point is marked incomplete when a year falls
under the minimum; scoring excludes incomplete points and reports how many.

Per point and model: annual maximum per calendar year; Weibull level at each RP from the
valid annual maxima (`grrr_releases.weibull_threshold`, the Somalia framework's estimator);
flag = annual maximum reaches the level. Agreement: Spearman of the daily series after the
shift, Spearman of the annual maxima, per RP Cohen's kappa of the yearly flags with the
both / Google-only / GloFAS-only counts, and the ratio Google/GloFAS of the levels.

Outputs, per country, resumable (a country whose blob file exists is skipped unless --force):
    global/impact_eval/point_year/<iso3>.parquet   also outputs/impact_eval/point_year/
    global/impact_eval/agreement/<iso3>.parquet    also outputs/impact_eval/agreement/

Usage:
    uv run scripts/impact_eval/pull.py --countries NPL SOM        # the dry run
    uv run scripts/impact_eval/pull.py                            # every country in countries.csv
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import zarr
from scipy.stats import rankdata

from common import (
    MIN_DAYS_PER_YEAR,
    OUT,
    RPS,
    YEARS,
    blob_exists,
    blob_name,
    blob_write_parquet,
    env,
    require,
    sync_from_blob,
)
import glofas_mirror as gm

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grrr_2026_11 import ANON, REANALYSIS  # noqa: E402
from grrr_releases import weibull_threshold  # noqa: E402

MIN_YEARS = 30  # valid annual maxima needed to fit a level; fewer marks the point incomplete
ONE = np.timedelta64(1, "D")


def open_stores():
    """Both stores read-only, with request timeouts: a read that hangs after a dropped
    connection (a laptop that slept) must fail into read_retry rather than wait forever."""
    from zarr.storage import FsspecStore

    g = zarr.open_group(REANALYSIS, mode="r", storage_options={**ANON, "timeout": 120})
    store = FsspecStore.from_url(
        f"abfs://{gm.STORE_PATH}",
        storage_options={"account_name": gm.ACCOUNT, "sas_token": env("DSCI_AZ_BLOB_DEV_SAS"), "connection_timeout": 60, "read_timeout": 300},
    )
    r = zarr.open_group(store, mode="r")
    return g["streamflow"], g["time"][:], r["q"], r["time"][:]


def windows(gtime: np.ndarray, ftime: np.ndarray) -> tuple[slice, slice, np.ndarray]:
    """Index slices of the Google and GloFAS time axes covering YEARS, and the day's year."""
    gdates = np.datetime64("1980-12-31") + gtime.astype("timedelta64[D]")
    fdates = np.datetime64("1979-01-01") + ftime.astype("timedelta64[D]")
    d0, d1 = np.datetime64(f"{YEARS[0]}-01-01"), np.datetime64(f"{YEARS[1]}-12-31")
    g0, g1 = int(np.searchsorted(gdates, d0)), int(np.searchsorted(gdates, d1)) + 1
    f0, f1 = int(np.searchsorted(fdates, d0 + ONE)), int(np.searchsorted(fdates, d1 + ONE)) + 1
    days = gdates[g0:g1]
    if not (gdates[g0] == d0 and gdates[g1 - 1] == d1 and fdates[f0] == d0 + ONE and fdates[f1 - 1] == d1 + ONE):
        raise ValueError("time axes do not contain the evaluation window as expected")
    if g1 - g0 != f1 - f0 or not (np.diff(days) == np.timedelta64(1, "D")).all():
        raise ValueError("the two windows differ in length or a day is missing")
    years = days.astype("datetime64[Y]").astype(int) + 1970
    return slice(g0, g1), slice(f0, f1), years


def annual_max(x: np.ndarray, years: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(n_points, n_years) maxima and valid-day counts per calendar year."""
    starts = np.flatnonzero(np.r_[True, years[1:] != years[:-1]])
    ok = np.isfinite(x)
    cnt = np.add.reduceat(ok.astype(np.int32), starts, axis=1)
    am = np.maximum.reduceat(np.where(ok, x, -np.inf), starts, axis=1)
    am = np.where(cnt >= MIN_DAYS_PER_YEAR, am, np.nan).astype(np.float32)
    return am, cnt


def levels(am: np.ndarray) -> np.ndarray:
    """(n_points, len(RPS)) Weibull levels from each point's valid annual maxima."""
    out = np.full((am.shape[0], len(RPS)), np.nan)
    for i, row in enumerate(am):
        v = row[np.isfinite(row)]
        if len(v) >= MIN_YEARS:
            out[i] = [weibull_threshold(v, rp) for rp in RPS]
    return out


def from_annual_maxima(am_g: np.ndarray, am_f: np.ndarray) -> tuple[dict, dict, np.ndarray]:
    """Everything that follows from the annual maxima alone: the flag columns per point-year,
    the level, ratio and agreement columns per point, and whether the point is complete.
    `process` uses it on a fresh read; `reflag` on the annual maxima a pull stored."""
    lv_g, lv_f = levels(am_g), levels(am_f)

    def flags(am, lv):
        both = np.isfinite(am)[:, :, None] & np.isfinite(lv)[:, None, :]
        return np.where(both, (am[:, :, None] >= lv[:, None, :]).astype(float), np.nan)

    fl_g, fl_f = flags(am_g, lv_g), flags(am_f, lv_f)
    py_cols, ag_cols = {}, {}
    for k, rp in enumerate(RPS):
        py_cols[f"flag_google_rp{rp}"] = fl_g[:, :, k].ravel()
        py_cols[f"flag_glofas_rp{rp}"] = fl_f[:, :, k].ravel()
        ag_cols[f"level_google_rp{rp}"] = lv_g[:, k]
        ag_cols[f"level_glofas_rp{rp}"] = lv_f[:, k]
        with np.errstate(invalid="ignore", divide="ignore"):
            ag_cols[f"ratio_rp{rp}"] = lv_g[:, k] / lv_f[:, k]
        for name, v in kappa_counts(fl_g[:, :, k], fl_f[:, :, k]).items():
            ag_cols[f"{name}_rp{rp}"] = v
    complete = np.isfinite(lv_g).all(axis=1) & np.isfinite(lv_f).all(axis=1)
    return py_cols, ag_cols, complete


def row_spearman(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Spearman per row over the columns where both are finite."""
    out = np.full(a.shape[0], np.nan)
    both = np.isfinite(a) & np.isfinite(b)
    full = both.all(axis=1)

    def pearson(x, y):
        x = x - x.mean(axis=1, keepdims=True)
        y = y - y.mean(axis=1, keepdims=True)
        den = np.sqrt((x * x).sum(axis=1) * (y * y).sum(axis=1))
        with np.errstate(invalid="ignore", divide="ignore"):
            return (x * y).sum(axis=1) / den

    if full.any():
        out[full] = pearson(rankdata(a[full], axis=1), rankdata(b[full], axis=1))
    for i in np.flatnonzero(~full):
        m = both[i]
        if m.sum() >= 2:
            out[i] = pearson(rankdata(a[i, m])[None], rankdata(b[i, m])[None])[0]
    return out


def kappa_counts(fg: np.ndarray, ff: np.ndarray) -> dict[str, np.ndarray]:
    """Per row: Cohen's kappa of two boolean year vectors (NaN rows ignored) and the counts."""
    ok = np.isfinite(fg) & np.isfinite(ff)
    g, f = (fg > 0) & ok, (ff > 0) & ok
    n = ok.sum(axis=1)
    both, go, fo = (g & f).sum(axis=1), (g & ~f).sum(axis=1), (~g & f).sum(axis=1)
    neither = n - both - go - fo
    with np.errstate(invalid="ignore", divide="ignore"):
        po = (both + neither) / n
        pg, pf = (both + go) / n, (both + fo) / n
        pe = pg * pf + (1 - pg) * (1 - pf)
        kappa = (po - pe) / (1 - pe)
    return {"kappa": kappa, "both": both, "google_only": go, "glofas_only": fo}


def read_retry(fn, what: str, tries: int = 4) -> np.ndarray:
    """A batch read, retried on the errors a dropped connection raises through zarr's async
    stack (an ExceptionGroup from its task group, or an OSError/TimeoutError). Each failure is
    printed with its type so a persistent fault is visible; the last one is re-raised. The
    first 61-country run died on Paraguay in an Azure partial-shard read after 45 countries."""
    for attempt in range(1, tries + 1):
        try:
            return np.asarray(fn()).astype(np.float32)
        except (ExceptionGroup, OSError, TimeoutError) as e:
            inner = e.exceptions[0] if isinstance(e, ExceptionGroup) else e
            print(f"  read failed ({what}, attempt {attempt}/{tries}): {type(inner).__name__}: {str(inner)[:200]}", flush=True)
            if attempt == tries:
                raise RuntimeError(f"{what}: read failed {tries} times, last error {type(inner).__name__}") from e
            time.sleep(10 * attempt)


def process(iso3: str, pts: pd.DataFrame, g_arr, f_arr, gsl, fsl, years, batch: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    yrs = np.arange(YEARS[0], YEARS[1] + 1)
    py_rows, ag_rows = [], []
    t0 = time.time()
    for b0 in range(0, len(pts), batch):
        sub = pts.iloc[b0 : b0 + batch]
        g = read_retry(lambda: g_arr.oindex[sub.gauge_idx.values, gsl], f"{iso3} google batch {b0}")
        f = read_retry(lambda: f_arr.oindex[sub.cell.values, fsl], f"{iso3} glofas batch {b0}")
        if g.shape != f.shape or g.shape[0] != len(sub):
            raise ValueError(f"{iso3}: read shapes differ, google {g.shape} glofas {f.shape} for {len(sub)} points")
        fnan = ~np.isfinite(f)
        allowed = np.zeros(f.shape[1], bool)
        allowed[-1] = True  # GloFAS stamp 2025-01-01, not in the mirror
        if (fnan & ~allowed).any():
            bad = np.flatnonzero((fnan & ~allowed).any(axis=1))
            raise ValueError(f"{iso3}: NaN on GloFAS land cells {sub.cell.values[bad][:5]} outside the known gap")
        am_g, cnt_g = annual_max(g, years)
        am_f, cnt_f = annual_max(f, years)
        py_cols, ag_cols, complete = from_annual_maxima(am_g, am_f)

        n, ny = len(sub), len(yrs)
        py = pd.DataFrame(
            {
                "gauge_id": np.repeat(sub.gauge_id.values, ny),
                "iso3": iso3,
                "year": np.tile(yrs, n),
                "amax_google": am_g.ravel(),
                "amax_glofas": am_f.ravel(),
                "valid_days_google": cnt_g.ravel(),
                "valid_days_glofas": cnt_f.ravel(),
            }
        )
        for c, v in py_cols.items():
            py[c] = v
        py_rows.append(py)

        ag = pd.DataFrame(
            {
                "gauge_id": sub.gauge_id.values,
                "iso3": iso3,
                "cell": sub.cell.values,
                "uparea_glofas_km2": sub.uparea_glofas_km2.values,
                "uparea_hybas_km2": sub.uparea_hybas_km2.values,
                "complete": complete,
                "valid_days_google": np.isfinite(g).sum(axis=1),
                "valid_days_glofas": np.isfinite(f).sum(axis=1),
                "n_years_google": np.isfinite(am_g).sum(axis=1),
                "n_years_glofas": np.isfinite(am_f).sum(axis=1),
                "rho_daily": row_spearman(g, f),
                "rho_amax": row_spearman(am_g, am_f),
                "mean_google": np.nanmean(g, axis=1),
                "mean_glofas": np.nanmean(f, axis=1),
            }
        )
        for c, v in ag_cols.items():
            ag[c] = v
        ag_rows.append(ag)
        print(f"  {iso3}: {min(b0 + batch, len(pts)):,}/{len(pts):,} points, {time.time() - t0:.0f}s", flush=True)
    return pd.concat(py_rows, ignore_index=True), pd.concat(ag_rows, ignore_index=True)


def reflag(iso3: str) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """A country's two files with every column that follows from the annual maxima rebuilt
    from the annual maxima the files hold. Nothing is read from the two stores, so the columns
    that come from the daily series are kept as they are. For a change to the level estimator
    or the flag rule: about a minute a country where a pull is about ninety for all of them.

    Returns the two tables and the number of point-year flags the rebuild changed."""
    py = pd.read_parquet(require(OUT / "point_year" / f"{iso3}.parquet", "pull the country first"))
    ag = pd.read_parquet(require(OUT / "agreement" / f"{iso3}.parquet", "pull the country first"))
    yrs = np.arange(YEARS[0], YEARS[1] + 1)
    n, ny = len(ag), len(yrs)
    ids = py.gauge_id.to_numpy(dtype=object)
    if (
        len(py) != n * ny
        or not (ids.reshape(n, ny) == ag.gauge_id.to_numpy(dtype=object)[:, None]).all()
        or not (py.year.to_numpy().reshape(n, ny) == yrs).all()
    ):
        raise ValueError(f"{iso3}: point_year is not the point-by-year table of its agreement file")
    am_g = py.amax_google.to_numpy().reshape(n, ny)
    am_f = py.amax_glofas.to_numpy().reshape(n, ny)
    if am_g.dtype != np.float32 or am_f.dtype != np.float32:
        raise ValueError(f"{iso3}: stored annual maxima are {am_g.dtype}, a pull computes on float32")
    py_cols, ag_cols, complete = from_annual_maxima(am_g, am_f)
    changed = 0
    for c, v in py_cols.items():
        old = py[c].values
        if not (np.isnan(old) == np.isnan(v)).all():
            raise ValueError(f"{iso3}: {c} would gain or lose a missing value")
        changed += int((np.nan_to_num(old) != np.nan_to_num(v)).sum())
        py[c] = v
    for c, v in ag_cols.items():
        if c not in ag.columns:
            raise ValueError(f"{iso3}: the agreement file has no column {c}")
        ag[c] = v
    if not (ag["complete"].values == complete).all():
        raise ValueError(f"{iso3}: a point's completeness would change")
    return py, ag, changed


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--countries", nargs="*", help="iso3 codes; default every country in countries.csv")
    p.add_argument(
        "--reflag",
        action="store_true",
        help="rebuild levels, flags and flag agreement from the annual maxima already pulled; reads no daily data",
    )
    p.add_argument("--batch", type=int, default=1500)
    p.add_argument("--concurrency", type=int, default=16, help="zarr chunk fetches in flight")
    p.add_argument("--force", action="store_true", help="recompute countries whose blob files exist")
    a = p.parse_args()
    zarr.config.set({"async.concurrency": a.concurrency})

    pts = pd.read_parquet(require(OUT / "points.parquet", "run points.py first"))
    pts = pts[pts.keep].sort_values(["iso3", "gauge_idx"])
    isos = a.countries or sorted(pd.read_csv(OUT / "countries.csv").iso3)
    unknown = [i for i in isos if i not in set(pts.iso3)]
    if unknown:
        print(f"no kept points, nothing to pull: {unknown}")
    (OUT / "point_year").mkdir(parents=True, exist_ok=True)
    (OUT / "agreement").mkdir(parents=True, exist_ok=True)

    if a.reflag:
        for iso3 in isos:
            if iso3 in unknown:
                continue
            py, ag = sync_from_blob("point_year", [iso3]), sync_from_blob("agreement", [iso3])
            if not (py and ag):
                raise FileNotFoundError(f"{iso3}: not pulled yet, nothing to rebuild")
            py, ag, changed = reflag(iso3)
            py.to_parquet(OUT / "point_year" / f"{iso3}.parquet", index=False)
            ag.to_parquet(OUT / "agreement" / f"{iso3}.parquet", index=False)
            blob_write_parquet(py, blob_name("point_year", f"{iso3}.parquet"))
            blob_write_parquet(ag, blob_name("agreement", f"{iso3}.parquet"))
            print(f"{iso3}: {len(ag):,} points, {changed:,} point-year flags changed -> blob", flush=True)
        return 0

    g_arr, gtime, f_arr, ftime = open_stores()
    gsl, fsl, years = windows(gtime, ftime)
    for iso3 in isos:
        if iso3 in unknown:
            continue
        names = (blob_name("point_year", f"{iso3}.parquet"), blob_name("agreement", f"{iso3}.parquet"))
        if not a.force and all(blob_exists(n) for n in names):
            print(f"{iso3}: done already, skipping (use --force to redo)")
            continue
        sub = pts[pts.iso3 == iso3]
        print(f"{iso3}: {len(sub):,} points")
        py, ag = process(iso3, sub, g_arr, f_arr, gsl, fsl, years, a.batch)
        py.to_parquet(OUT / "point_year" / f"{iso3}.parquet", index=False)
        ag.to_parquet(OUT / "agreement" / f"{iso3}.parquet", index=False)
        blob_write_parquet(py, names[0])
        blob_write_parquet(ag, names[1])
        inc = int((~ag.complete).sum())
        print(
            f"{iso3}: {len(ag):,} points, {inc} incomplete; median daily rho {ag.rho_daily.median():.2f}, "
            f"amax rho {ag.rho_amax.median():.2f}, kappa rp5 {ag.kappa_rp5.median():.2f} -> blob",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
