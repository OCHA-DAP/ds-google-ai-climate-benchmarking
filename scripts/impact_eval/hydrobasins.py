"""HydroBASINS level 12 attribute table, the drainage area behind every Google sub-basin id.

Google's `subhybas_<id>` is the HydroBASINS v1c level-12 HYBAS_ID; the release's outlet file
carries lat/lon only, so the upstream area (UP_AREA, km², everything draining to the
sub-basin outlet) comes from the HydroBASINS attribute table. The team blob holds HydroBASINS
only at levels 3 and 4 (Pakistan and Nigeria work), so level 12 is built once from the
HydroSHEDS standard zips and published beside them:

    global/hydrobasins/v1c/processed/lev12_attributes.parquet   (container `global`: reusable across projects)
        HYBAS_ID, NEXT_DOWN, MAIN_BAS, SUB_AREA, UP_AREA, PFAF_ID, region

Usage:
    uv run scripts/impact_eval/hydrobasins.py --zips DIR   # DIR holds hybas_<region>_lev12_v1c.zip
    uv run scripts/impact_eval/hydrobasins.py --check      # read the blob copy and print its shape
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import pyogrio

from common import OUT, blob_read_parquet, blob_write_parquet

BLOB = "hydrobasins/v1c/processed/lev12_attributes.parquet"  # container `global`
COLS = ["HYBAS_ID", "NEXT_DOWN", "MAIN_BAS", "SUB_AREA", "UP_AREA", "PFAF_ID"]
REGIONS = ["af", "ar", "as", "au", "eu", "gr", "na", "sa", "si"]


def build(zips: Path) -> pd.DataFrame:
    parts = []
    for z in sorted(zips.glob("hybas_*_lev12_v1c.zip")):
        region = z.name.split("_")[1]
        df = pyogrio.read_dataframe(f"zip://{z}!{z.stem}.shp", read_geometry=False, columns=COLS)
        if df.empty or df.HYBAS_ID.isna().any():
            raise ValueError(f"{z.name}: empty table or null HYBAS_ID")
        df["region"] = region
        parts.append(df)
        print(f"{z.name}: {len(df):,} basins, UP_AREA {df.UP_AREA.min():.1f}..{df.UP_AREA.max():,.0f} km2")
    if not parts:
        raise FileNotFoundError(f"no hybas_*_lev12_v1c.zip in {zips}")
    out = pd.concat(parts, ignore_index=True)
    out["HYBAS_ID"] = out.HYBAS_ID.astype("int64")
    if out.HYBAS_ID.duplicated().any():
        raise ValueError("HYBAS_ID repeats across regions")
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--zips", type=Path)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    if a.check:
        df = blob_read_parquet(BLOB, container="global")
        print(f"{BLOB}: {len(df):,} basins, regions {sorted(df.region.unique())}")
        return 0
    if a.zips is None:
        p.error("--zips DIR or --check")
    df = build(a.zips)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT / "hydrobasins_lev12_attributes.parquet", index=False)
    blob_write_parquet(df, BLOB, container="global")
    print(f"{len(df):,} basins -> global/{BLOB}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
