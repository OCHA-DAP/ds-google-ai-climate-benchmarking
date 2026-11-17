"""Map every trigger station in `stations.py` to a sub-basin of the November 2026 release.

Two cases:

- The station already has a Flood Hub gauge id (`hybas_<id>`). The release keys its basins
  `subhybas_<id>` on the same HydroBASINS numbering, so the mapping is the identity. Verified
  4 Nov 2026 for all 31 ids used in the Nigeria, Somalia and Nepal work. The script checks
  presence and raises if an id is missing.
- The station is a real gauge with coordinates only (N'Djamena, Bahadurabad, Mawa, Niamey,
  Akokoro). The reference is the GloFAS v4 upstream area at the gauge (the largest cell within
  0.1 degree, from the mirror's cell index); among the outlets within RADIUS_KM the one whose
  HydroBASINS upstream area is closest to it in log ratio is taken, ties within TIE broken by
  distance. The earlier rule, the largest basin within 10 km, picked the Chari above the Logone
  confluence at N'Djamena (515k km2 against the gauge's 603k) because the combined reach's
  outlet is 15 km away. These rows are flagged `needs_check` and are verified, with maps, by
  `scripts/audit_stations.py`.

Writes outputs/stations_mapped.csv.

    uv run scripts/map_stations.py --cells CACHE.parquet   # cache of glofas_mirror.load_index()
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "impact_eval"))
import common
import glofas_mirror as gm
from grrr_2026_11 import open_release
from stations import STATIONS

RADIUS_KM = 25.0  # sub-basin outlets on a large river are 10 to 30 km apart
TIE = 0.05  # candidates within this |log ratio| of the best are tied; the nearest wins
HYBAS_BLOB = "hydrobasins/v1c/processed/lev12_attributes.parquet"  # container `global`


def glofas_up_area(idx: pd.DataFrame, lat: float, lon: float) -> float:
    """Largest GloFAS upstream area within 0.1 degree of the point, km2."""
    box = (np.abs(idx.lat.values - lat) <= 0.1) & (np.abs(idx.lon.values - lon) <= 0.1)
    if not box.any():
        raise LookupError(f"no GloFAS land cell within 0.1 degree of ({lat}, {lon})")
    return float(idx.uparea_km2.values[box].max())


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    d = (
        np.sin((p2 - p1) / 2) ** 2
        + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * r * np.arcsin(np.sqrt(d))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--cells", type=Path, help="parquet cache of glofas_mirror.load_index(); written if absent"
    )
    a = p.parse_args()
    if a.cells and a.cells.exists():
        idx = pd.read_parquet(a.cells)
    else:
        idx = gm.load_index()
        if a.cells:
            idx.to_parquet(a.cells)
    _, _, return_periods, outlets = open_release()
    out = outlets.to_dataframe().reset_index()
    out = out[out.gauge_id.isin(return_periods.index)]  # only basins with predictions
    hy = common.blob_read_parquet(HYBAS_BLOB, container="global").set_index("HYBAS_ID")
    out["up_area"] = hy.UP_AREA.reindex(
        out.gauge_id.str.replace("subhybas_", "").astype("int64").values
    ).values
    rows = []
    for s in STATIONS:
        if s.hybas_id:
            gid = "sub" + s.hybas_id
            if gid not in return_periods.index:
                raise KeyError(f"{s.name}: {gid} is not in the release")
            loc = out[out.gauge_id == gid]
            rows.append(
                {
                    "station": s.name,
                    "framework": s.framework,
                    "iso3": s.iso3,
                    "subhybas": gid,
                    "method": "identity",
                    "distance_km": 0.0,
                    "outlet_lat": float(loc.latitude.iloc[0]) if len(loc) else np.nan,
                    "outlet_lon": float(loc.longitude.iloc[0]) if len(loc) else np.nan,
                    "needs_check": False,
                }
            )
        else:
            d = haversine_km(s.lat, s.lon, out.latitude.values, out.longitude.values)
            near = np.flatnonzero((d <= RADIUS_KM) & np.isfinite(out.up_area.values))
            if len(near) == 0:
                raise LookupError(
                    f"{s.name}: no outlet with an upstream area within {RADIUS_KM} km of ({s.lat}, {s.lon})"
                )
            ref = glofas_up_area(idx, s.lat, s.lon)
            off = np.abs(np.log(out.up_area.values[near] / ref))
            tied = near[off <= off.min() + TIE]
            i = int(tied[np.argmin(d[tied])])
            gid = out.gauge_id.iloc[i]
            rows.append(
                {
                    "station": s.name,
                    "framework": s.framework,
                    "iso3": s.iso3,
                    "subhybas": gid,
                    "method": f"area_match_within_{RADIUS_KM:g}km",
                    "distance_km": float(d[i]),
                    "outlet_lat": float(out.latitude.iloc[i]),
                    "outlet_lon": float(out.longitude.iloc[i]),
                    "needs_check": True,
                }
            )
        rows[-1]["rp2_m3s"] = float(return_periods.loc[rows[-1]["subhybas"], 2.0])
        rows[-1]["rp5_m3s"] = float(return_periods.loc[rows[-1]["subhybas"], 5.0])
        rows[-1]["known_rp2_m3s"] = s.known_rp2
        rows[-1]["season_months"] = "".join(
            str(m) if m < 10 else chr(55 + m) for m in s.season_months
        )
    df = pd.DataFrame(rows)
    Path("outputs").mkdir(exist_ok=True)
    df.to_csv("outputs/stations_mapped.csv", index=False)
    pd.set_option("display.width", 200)
    print(
        df[
            [
                "station",
                "framework",
                "subhybas",
                "method",
                "distance_km",
                "rp2_m3s",
                "known_rp2_m3s",
                "needs_check",
            ]
        ].to_string(index=False)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
