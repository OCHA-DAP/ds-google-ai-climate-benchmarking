"""Stage 6: the kept points of each country, compact enough to draw.

One file per country with a kept point, results/impact_eval/points/<iso3>.csv, one row per
point: the GloFAS cell's column and row on the 0.05 degree grid, the river-size class
(1: 1,000 to 5,000 km2, 2: 5,000 to 50,000, 3: over 50,000, by the cell's upstream area) and
the daily Spearman correlation between the two models at the point, times 100 and rounded
down. grid.json gives
the grid origin, so a cell's centre is (lat0 - row * res, lon0 + col * res).

The site draws a map per country from these: where the points are, and where the two models
do not move together (a low correlation on a large river is the sign of a mismatched pair).

Usage:
    uv run scripts/impact_eval/point_maps.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from common import OUT, RESULTS_DIR, require

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import provenance

import cache

RES = 0.05
EDGES = [1000, 5000, 50000, np.inf]


def main() -> int:
    pts = pd.read_parquet(require(OUT / "points.parquet", "run points.py"))
    ag = pd.read_parquet(require(OUT / "agreement_points.parquet", "run agreement.py"))
    k = pts[pts.keep].merge(
        ag[["gauge_id", "rho_daily", "complete"]], on="gauge_id", how="left", validate="1:1"
    )
    if k.rho_daily.isna().any():
        raise ValueError(
            f"{int(k.rho_daily.isna().sum())} kept points have no agreement row; rerun pull.py and agreement.py"
        )
    cells = cache.cells_index().set_index("cell")
    lat0 = float(np.round((cells.lat.values + cells.row.values * RES)[0], 3))
    lon0 = float(np.round((cells.lon.values - cells.col.values * RES)[0], 3))
    k["col"] = cells.col.reindex(k.cell).values
    k["row"] = cells.row.reindex(k.cell).values
    k["size"] = pd.cut(k.uparea_glofas_km2, EDGES, labels=[1, 2, 3], right=False).astype(int)
    # floored, not rounded, so that "under 0.3" means the same here as in agreement.py
    k["rho"] = np.floor(k.rho_daily * 100).astype(int)
    inputs = {
        "points": "outputs/impact_eval/points.parquet (points.py)",
        "agreement": "outputs/impact_eval/agreement_points.parquet (agreement.py)",
        "size_classes_km2": EDGES[:-1],
    }
    n = 0
    for iso, d in k.groupby("iso3"):
        d = d.sort_values(["row", "col"])
        provenance.write_table(
            d[["col", "row", "size", "rho"]],
            f"{RESULTS_DIR}/points/{iso}.csv",
            script=__file__,
            inputs=inputs,
        )
        n += len(d)
    provenance.write_json(
        {"lat0": lat0, "lon0": lon0, "res": RES},
        f"{RESULTS_DIR}/points/grid.json",
        script=__file__,
        inputs=inputs,
    )
    print(f"{n:,} kept points in {k.iso3.nunique()} countries -> results/{RESULTS_DIR}/points/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
