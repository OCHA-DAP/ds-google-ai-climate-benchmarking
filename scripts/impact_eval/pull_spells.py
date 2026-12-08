"""Stage 3b: when each point was in flood. Both reanalyses at the kept, complete points, reduced
to spells: unbroken runs of days at or above the point's own Weibull level, per model and
return period.

`pull.py` keeps one number per point and year, the annual maximum, so the country test can say
that a model flagged a year and not when in the year. This pass reads the same daily series
through the same code (`pull.open_stores`, `pull.windows`, `pull.read_retry`) and keeps the
dates. The levels are not refitted: they are the ones `pull.py` wrote to the agreement files.

Check, per point, model, return period and calendar year: the point has a day at or above its
level in the year if and only if the stored flag of that point-year is 1. A mismatch means the
two pulls did not read the same data, and the country stops with an error.

Output, per country, resumable (a country whose blob file exists is skipped unless --force):
    global/impact_eval/spells/<iso3>.parquet     also outputs/impact_eval/spells/
    one row per spell: gauge_id, iso3, model (google | glofas), rp, start, end (dates, inclusive)
A country with no spell at all still writes its (empty) file: no file means not pulled.

Usage:
    uv run scripts/impact_eval/pull_spells.py --countries NPL SOM
    uv run scripts/impact_eval/pull_spells.py
"""

from __future__ import annotations

import argparse
import time

import numpy as np
import pandas as pd
import zarr
from common import (
    OUT,
    RPS,
    YEARS,
    blob_exists,
    blob_name,
    blob_write_parquet,
    require,
    sync_from_blob,
)
from pull import open_stores, read_retry, windows

COLUMNS = ["gauge_id", "iso3", "model", "rp", "start", "end"]


def spells(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Row, first day index and last day index (inclusive) of every run of True in each row."""
    pad = np.zeros((mask.shape[0], 1), bool)
    d = np.diff(np.concatenate([pad, mask, pad], axis=1).astype(np.int8), axis=1)
    r0, c0 = np.nonzero(d == 1)
    r1, c1 = np.nonzero(d == -1)
    if not (r0 == r1).all():
        raise ValueError("spell starts and ends do not pair up")
    return r0, c0, c1 - 1


def check_against_flags(iso3: str, model: str, rp: int, mask, years, flags: np.ndarray) -> None:
    """A day at or above the level in a calendar year, if and only if the stored flag is 1."""
    starts = np.flatnonzero(np.r_[True, years[1:] != years[:-1]])
    any_day = np.logical_or.reduceat(mask, starts, axis=1)
    known = np.isfinite(flags)
    bad = known & (any_day != (flags > 0))
    if bad.any():
        raise ValueError(
            f"{iso3} {model} rp{rp}: {int(bad.sum()):,} point-years where the daily series and the "
            "stored flag disagree; this pull did not read what pull.py read"
        )


def process(
    iso3: str, pts: pd.DataFrame, g_arr, f_arr, gsl, fsl, years, days, batch: int
) -> pd.DataFrame:
    py = pd.read_parquet(require(OUT / "point_year" / f"{iso3}.parquet", "pull the country first"))
    ag = pd.read_parquet(require(OUT / "agreement" / f"{iso3}.parquet", "pull the country first"))
    ag = ag[ag.complete].set_index("gauge_id")
    pts = pts[pts.gauge_id.isin(ag.index)]
    ny = YEARS[1] - YEARS[0] + 1
    py = py[py.gauge_id.isin(ag.index)].sort_values(["gauge_id", "year"])
    if len(py) != len(pts) * ny:
        raise ValueError(
            f"{iso3}: point_year has {len(py):,} rows for {len(pts):,} complete points"
        )
    py = py.set_index("gauge_id")
    out, t0 = [], time.time()
    for b0 in range(0, len(pts), batch):
        sub = pts.iloc[b0 : b0 + batch]
        series = {
            "google": read_retry(
                lambda: g_arr.oindex[sub.gauge_idx.values, gsl], f"{iso3} google batch {b0}"
            ),
            "glofas": read_retry(
                lambda: f_arr.oindex[sub.cell.values, fsl], f"{iso3} glofas batch {b0}"
            ),
        }
        ids = sub.gauge_id.values
        pyb = py.loc[ids]
        for model, x in series.items():
            if x.shape != (len(sub), len(days)):
                raise ValueError(f"{iso3} {model}: read shape {x.shape} for {len(sub)} points")
            for rp in RPS:
                level = ag.loc[ids, f"level_{model}_rp{rp}"].to_numpy()
                with np.errstate(invalid="ignore"):
                    mask = x >= level[:, None]  # a missing day compares False
                flags = pyb[f"flag_{model}_rp{rp}"].to_numpy().reshape(len(sub), ny)
                check_against_flags(iso3, model, rp, mask, years, flags)
                r, c0, c1 = spells(mask)
                out.append(
                    pd.DataFrame(
                        {
                            "gauge_id": ids[r],
                            "iso3": iso3,
                            "model": model,
                            "rp": rp,
                            "start": days[c0],
                            "end": days[c1],
                        }
                    )
                )
        print(
            f"  {iso3}: {min(b0 + batch, len(pts)):,}/{len(pts):,} points, {time.time() - t0:.0f}s",
            flush=True,
        )
    if not out:
        return pd.DataFrame(columns=COLUMNS)
    return pd.concat(out, ignore_index=True)[COLUMNS]


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--countries", nargs="*", help="iso3 codes; default every country in countries.csv"
    )
    p.add_argument("--batch", type=int, default=1500)
    p.add_argument("--concurrency", type=int, default=16, help="zarr chunk fetches in flight")
    p.add_argument(
        "--force", action="store_true", help="recompute countries whose blob file exists"
    )
    a = p.parse_args()
    zarr.config.set({"async.concurrency": a.concurrency})

    pts = pd.read_parquet(require(OUT / "points.parquet", "run points.py first"))
    pts = pts[pts.keep].sort_values(["iso3", "gauge_idx"])
    isos = a.countries or sorted(pd.read_csv(OUT / "countries.csv").iso3)
    isos = [i for i in isos if i in set(pts.iso3)]
    (OUT / "spells").mkdir(parents=True, exist_ok=True)

    g_arr, gtime, f_arr, ftime = open_stores()
    gsl, fsl, years = windows(gtime, ftime)
    days = np.arange(np.datetime64(f"{YEARS[0]}-01-01"), np.datetime64(f"{YEARS[1] + 1}-01-01"))
    if len(days) != len(years):
        raise ValueError("the day axis and the evaluation window differ in length")
    for iso3 in isos:
        name = blob_name("spells", f"{iso3}.parquet")
        if not a.force and blob_exists(name):
            print(f"{iso3}: done already, skipping (use --force to redo)")
            continue
        for kind in ("point_year", "agreement"):
            if not sync_from_blob(kind, [iso3]):
                raise FileNotFoundError(
                    f"{iso3}: no {kind} file locally or on the blob; run pull.py first"
                )
        sp = process(iso3, pts[pts.iso3 == iso3], g_arr, f_arr, gsl, fsl, years, days, a.batch)
        sp.to_parquet(OUT / "spells" / f"{iso3}.parquet", index=False)
        blob_write_parquet(sp, name)
        n5 = sp[sp.rp == 5].groupby("model").size().to_dict()
        print(f"{iso3}: {len(sp):,} spells, at 5 years {n5} -> blob", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
