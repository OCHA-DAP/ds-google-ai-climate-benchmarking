"""Stage 2: match every Google outlet in the CERF countries to a GloFAS cell; keep or drop.

Inputs
    check_grrr_coverage.basins_by_country                      every outlet joined to a country (pinned Natural Earth), has_prediction
    outputs/impact_eval/countries.csv                          stage 1
    global/glofas/v4/reanalysis/cells.parquet                  the mirror's cell index (row-major, land only)
    global/hydrobasins/v1c/processed/lev12_attributes.parquet  hydrobasins.py: UP_AREA per HYBAS_ID

Rule (spec, "Points", amended 11 Nov 2026): the GloFAS cell is the land cell within RADIUS_KM
of the outlet whose upstream area is closest (in log ratio) to the sub-basin's HydroBASINS
UP_AREA, ties by distance. The spec's first rule, the largest cell within the radius, is the
right one for a gauge but not for a sub-basin outlet: on the first run it pulled 18,637
outlets on rivers of 1,000 km2 and more onto a bigger neighbouring river and then dropped
them as mismatched. The pair is kept when the cell drains at least UPAREA_MIN_KM2 and the
two models' drainage areas agree within a factor AREA_TOL. When several outlets land on
one cell, the one whose HydroBASINS area is closest to the cell's keeps it; the rest are
dropped as `cell_taken`, so a kept point is one river cell in both models. Every drop has a
reason and the counts are printed per country, because a mismatched pair would poison every
statistic downstream without a trace.

Outputs
    outputs/impact_eval/points.parquet  (also global/impact_eval/points.parquet)
    outputs/impact_eval/points_summary.csv   per country: outlets, kept, drops by reason

Usage:
    uv run scripts/impact_eval/points.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import zarr
from common import (
    AREA_TOL,
    OUT,
    RADIUS_KM,
    RESULTS_DIR,
    UPAREA_MIN_KM2,
    blob_name,
    blob_write_parquet,
    publish_table,
    require,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import provenance
from check_grrr_coverage import basins_by_country
from grrr_2026_11 import ANON, REANALYSIS
from paths import CACHE

import cache

RES = 0.05
WIN = 3  # cells each way in row; 10 km is 1.8 cells of latitude, the window is cut by haversine


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0 * np.arcsin(np.sqrt(a))


def snap(outlets: pd.DataFrame, cells: pd.DataFrame, target_km2: np.ndarray) -> pd.DataFrame:
    """For each outlet the land cell within RADIUS_KM whose upstream area is closest to
    target_km2 (log ratio, ties by distance), or cell -1 when no land cell is in range."""
    lat0 = float(np.round((cells.lat.values + cells.row.values * RES)[0], 3))
    lon0 = float(np.round((cells.lon.values - cells.col.values * RES)[0], 3))
    r_chk = np.round((lat0 - cells.lat.values) / RES).astype(int)
    c_chk = np.round((cells.lon.values - lon0) / RES).astype(int)
    if not ((r_chk == cells.row.values).all() and (c_chk == cells.col.values).all()):
        raise ValueError(
            "cells.parquet rows/cols do not follow the 0.05 degree grid from the derived origin"
        )
    ncol = int(cells.col.max()) + 1
    key = cells.row.values.astype(np.int64) * ncol + cells.col.values
    order = np.argsort(key)
    keys = key[order]
    up, cid = cells.uparea_km2.values, cells.cell.values
    clat, clon = cells.lat.values, cells.lon.values

    olat, olon = outlets.latitude.values, outlets.longitude.values
    rows = np.round((lat0 - olat) / RES).astype(int)
    cols = np.round((olon - lon0) / RES).astype(int)
    wcol = int(np.ceil(WIN / max(np.cos(np.radians(np.abs(olat).max())), 0.2)))
    best = np.full(len(outlets), -1, dtype=np.int64)
    best_up = np.full(len(outlets), np.nan)
    best_d = np.full(len(outlets), np.nan)
    best_off = np.full(len(outlets), np.inf)
    ltarget = np.log(target_km2)
    for dr in range(-WIN, WIN + 1):
        for dc in range(-wcol, wcol + 1):
            k = (rows + dr).astype(np.int64) * ncol + ((cols + dc) % ncol)
            pos = np.clip(np.searchsorted(keys, k), 0, len(keys) - 1)
            hit = keys[pos] == k
            j = order[pos]
            d = haversine_km(olat, olon, clat[j], clon[j])
            off = np.abs(np.log(np.maximum(up[j], 1e-3)) - ltarget)
            ok = hit & (d <= RADIUS_KM) & ((off < best_off) | ((off == best_off) & (d < best_d)))
            best = np.where(ok, cid[j], best)
            best_up = np.where(ok, up[j], best_up)
            best_d = np.where(ok, d, best_d)
            best_off = np.where(ok, off, best_off)
    return pd.DataFrame({"cell": best, "uparea_glofas_km2": best_up, "distance_km": best_d})


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    co = pd.read_csv(require(OUT / "countries.csv", "run countries.py first"))
    # joined here, not read from a file another stage left behind, so the points always follow
    # the current outlet-to-country rule
    bc = basins_by_country(CACHE)
    out = (
        bc[bc.iso.isin(co.iso3) & bc.has_prediction]
        .drop(columns=["has_prediction"])
        .reset_index(drop=True)
    )
    out = out.rename(columns={"iso": "iso3"})
    print(f"{len(out):,} outlets with predictions in {out.iso3.nunique()} of {len(co)} countries")
    missing = sorted(set(co.iso3) - set(out.iso3))
    if missing:
        print(f"countries with no Google outlet joined: {missing}")

    # store index of every outlet, from the store itself rather than the csv's row order
    gid = zarr.open_group(REANALYSIS, mode="r", storage_options=ANON)["gauge_id"][:]
    idx = pd.Series(np.arange(len(gid)), index=gid)
    if not out.gauge_id.isin(idx.index).all():
        raise KeyError("outlets not in the reanalysis store's gauge_id axis")
    out["gauge_idx"] = idx.loc[out.gauge_id].values

    hy = cache.hybas_attributes()
    hid = out.gauge_id.str.replace("subhybas_", "", regex=False).astype("int64")
    if not hid.isin(hy.index).all():
        n = (~hid.isin(hy.index)).sum()
        raise KeyError(
            f"{n} outlets have no HydroBASINS level-12 row (regions missing from the attribute table?)"
        )
    out["uparea_hybas_km2"] = hy.UP_AREA.loc[hid].values

    cells = cache.cells_index()
    s = snap(out, cells, out.uparea_hybas_km2.values)
    out = pd.concat([out, s], axis=1)
    cell_rc = cells.set_index("cell")
    hit = out.cell >= 0
    out["cell_lat"] = np.where(
        hit, cell_rc.lat.reindex(out.cell.where(hit, cells.cell.iloc[0])).values, np.nan
    )
    out["cell_lon"] = np.where(
        hit, cell_rc.lon.reindex(out.cell.where(hit, cells.cell.iloc[0])).values, np.nan
    )

    ratio = out.uparea_glofas_km2 / out.uparea_hybas_km2
    out["area_ratio"] = ratio
    reason = pd.Series(pd.NA, index=out.index, dtype="string")
    reason[out.cell < 0] = "no_cell_within_radius"
    reason[reason.isna() & (out.uparea_glofas_km2 < UPAREA_MIN_KM2)] = "uparea_below_min"
    reason[reason.isna() & ((ratio > AREA_TOL) | (ratio < 1 / AREA_TOL))] = "area_mismatch"
    # one outlet per cell: the one whose area agrees best keeps it
    cand = out[reason.isna()].assign(off=np.abs(np.log(ratio[reason.isna()])))
    keeper = cand.sort_values(["cell", "off", "gauge_id"]).drop_duplicates("cell").index
    taken = cand.index.difference(keeper)
    reason[taken] = "cell_taken"
    out["drop_reason"] = reason
    out["keep"] = reason.isna()
    if out.keep.sum() == 0:
        raise ValueError("no point kept anywhere: the matching rule or an input is broken")
    if out[out.keep].cell.duplicated().any():
        raise AssertionError("a kept cell repeats")

    out = out.sort_values(["iso3", "gauge_idx"]).reset_index(drop=True)
    out.to_parquet(OUT / "points.parquet", index=False)
    blob_write_parquet(out, blob_name("points.parquet"))

    summ = (
        out.assign(status=out.drop_reason.fillna("kept"))
        .pivot_table(
            index="iso3", columns="status", values="gauge_id", aggfunc="size", fill_value=0
        )
        .reset_index()
    )
    summ.insert(1, "outlets", out.groupby("iso3").size().reindex(summ.iso3).values)
    summ.columns.name = None
    publish_table(summ, "points_summary.csv")
    provenance.write_table(
        summ,
        f"{RESULTS_DIR}/points_summary.csv",
        script=__file__,
        inputs={
            "release": "distributed_model_2026_11 (outlets joined to countries by check_grrr_coverage.py)",
            "glofas_cells": "global/glofas/v4/reanalysis/cells.parquet",
            "hydrobasins": "HydroBASINS v1c level 12 attributes",
            "radius_km": RADIUS_KM,
            "uparea_min_km2": UPAREA_MIN_KM2,
            "area_tolerance_factor": AREA_TOL,
        },
    )
    tot = out.drop_reason.fillna("kept").value_counts()
    print(tot.to_string())
    print(
        f"kept {out.keep.sum():,} of {len(out):,} outlets -> {OUT / 'points.parquet'} and global/{blob_name('points.parquet')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
