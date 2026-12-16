"""Stage 6b: one country and year of the country test, point by point, for the method figure.

For the example country and year: every complete point, where it is (as point_maps.py), its
river-size class, and whether each model's highest flow that year reached the point's own
5-year level. The results page draws it as step 1 of the country test. The share of flagged
points must equal the share country_years.py published for that country and year, or the
script stops.

Output: results/impact_eval/method_example.csv

Usage:
    uv run scripts/impact_eval/method_example.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from common import OUT, RESULTS_DIR, require
from point_maps import EDGES
from score import MODELS
from score_timing import RP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import provenance

import cache

ISO3, YEAR = "PAK", 2010


def main() -> int:
    pts = pd.read_parquet(require(OUT / "points.parquet", "run points.py"))
    ag = pd.read_parquet(require(OUT / "agreement_points.parquet", "run agreement.py"))
    py = pd.read_parquet(require(OUT / "point_year" / f"{ISO3}.parquet", "run pull.py"))
    complete = ag.loc[(ag.iso3 == ISO3) & ag.complete, "gauge_id"]
    d = py[(py.year == YEAR) & py.gauge_id.isin(complete)]
    if len(d) != len(complete):
        raise ValueError(f"{ISO3} {YEAR}: {len(d)} point-years for {len(complete)} complete points")
    k = d.merge(pts[pts.keep], on="gauge_id", how="left", validate="1:1", suffixes=("", "_pt"))
    cells = cache.cells_index().set_index("cell")
    k["col"] = cells.col.reindex(k.cell).values
    k["row"] = cells.row.reindex(k.cell).values
    k["size"] = pd.cut(k.uparea_glofas_km2, EDGES, labels=[1, 2, 3], right=False).astype(int)
    cy = pd.read_csv(provenance.RESULTS / RESULTS_DIR / "country_years.csv")
    pub = cy[(cy.iso3 == ISO3) & (cy.year == YEAR)].iloc[0]
    for m in MODELS:
        col = f"flag_{m}_rp{RP}"
        if k[col].isna().any():
            raise ValueError(f"{ISO3} {YEAR}: a complete point with no {m} flag")
        k[f"flag_{m}"] = k[col].astype(int)
        share = round(float(k[f"flag_{m}"].mean()), 4)
        if not np.isclose(share, pub[f"share_{m}"]):
            raise ValueError(f"{ISO3} {YEAR} {m}: share {share}, country_years.csv has {pub[f'share_{m}']}")
    out = k.sort_values(["row", "col"])[["col", "row", "size", "flag_google", "flag_glofas"]]
    provenance.write_table(
        out,
        f"{RESULTS_DIR}/method_example.csv",
        script=__file__,
        inputs={
            "country": ISO3,
            "year": YEAR,
            "point_year": f"outputs/impact_eval/point_year/{ISO3}.parquet (pull.py)",
            "points": "outputs/impact_eval/points.parquet (points.py)",
            "agreement": "outputs/impact_eval/agreement_points.parquet (agreement.py), complete points only",
            "level": f"each point's own {RP}-year level",
        },
    )
    print(f"{ISO3} {YEAR}: {len(out)} points, " + ", ".join(f"{m} {out[f'flag_{m}'].sum()} flagged" for m in MODELS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
