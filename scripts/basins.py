"""Which Google sub-basin stands for a framework's reference point.

The benchmark puts the Google series beside the series a framework runs on, so both must be
on the same reach. The rule (docs/decisions/0006):

1. Start from the sub-basin whose HydroBASINS level-12 polygon contains the reference point:
   the GloFAS cell the framework's series is taken from, or the gauge where the framework has
   no model cell. A polygon's outlet is downstream of everything inside it and tributaries
   join at polygon heads, so the containing polygon carries the flow that passes the point.
2. Check drainage area: the polygon's upstream area (UP_AREA) against the GloFAS v4 upstream
   area at the reference. Within TOL in log ratio the containing polygon stands.
3. Outside TOL, a confluence or a grid offset sits between the two (a 5 km cell centre can
   land in a joining tributary's polygon). The basin is then the one among the polygon's
   network neighbours and the outlets within RADIUS_KM whose area is closest to the
   reference, ties within TIE going to the nearest outlet.

`match` returns the choice with everything needed to audit it. Nothing here decides silently:
the verdict says how far the chosen basin's area is from the reference, and the audit draws it.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyogrio
from shapely.geometry import Point

sys.path.insert(0, str(Path(__file__).parent))
import cache

TOL = 0.10  # |log(basin area / reference area)| accepted without a second look (about 10%)
TOL_CHECK = 0.25  # beyond this the two cannot be the same reach
TIE = 0.05  # candidates this close to the best area match are tied; the nearest outlet wins
RADIUS_KM = 25.0  # sub-basin outlets on a large river are 10 to 30 km apart
GAUGE_BOX_DEG = 0.1  # a gauge has no cell of its own: the reference is the largest cell this close


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    d = (
        np.sin((p2 - p1) / 2) ** 2
        + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0 * np.arcsin(np.sqrt(d))


class Network:
    """The release's outlets, the HydroBASINS attributes and the GloFAS cell index, loaded once."""

    def __init__(self):
        self.outlets = cache.release_outlets().set_index("hybas", drop=False)
        self.attrs = cache.hybas_attributes()
        self.cells = cache.cells_index()
        self._ups: dict[int, list[int]] | None = None

    # ------------------------------------------------------------------ GloFAS side
    def cell_at(self, lat: float, lon: float) -> pd.Series:
        """The land cell whose centre is (lat, lon); raises if the point is not a cell centre."""
        c = self.cells
        hit = c[(np.abs(c.lat.values - lat) < 0.01) & (np.abs(c.lon.values - lon) < 0.01)]
        if len(hit) != 1:
            raise LookupError(
                f"({lat}, {lon}) is not the centre of one GloFAS v4 land cell ({len(hit)} found)"
            )
        return hit.iloc[0]

    def largest_cell_near(
        self, lat: float, lon: float, half_deg: float = GAUGE_BOX_DEG
    ) -> pd.Series:
        """The cell with the largest upstream area within `half_deg` of the point in latitude
        and longitude: on a river, the main-stem cell beside a gauge. A confluence inside the
        box pulls it onto the combined reach, which is why the audit draws the box."""
        c = self.cells
        box = c[(np.abs(c.lat.values - lat) <= half_deg) & (np.abs(c.lon.values - lon) <= half_deg)]
        if box.empty:
            raise LookupError(f"no GloFAS land cell within {half_deg} degree of ({lat}, {lon})")
        return box.loc[box.uparea_km2.idxmax()]

    def cell_closest_in_area(
        self, lat: float, lon: float, km2: float, half_deg: float = GAUGE_BOX_DEG
    ) -> pd.Series:
        """The cell near the point whose upstream area is closest to `km2`: the test that a
        GloFAS reach of that size exists there, for a basin with no independent location."""
        c = self.cells
        box = c[(np.abs(c.lat.values - lat) <= half_deg) & (np.abs(c.lon.values - lon) <= half_deg)]
        if box.empty:
            raise LookupError(f"no GloFAS land cell within {half_deg} degree of ({lat}, {lon})")
        return box.loc[np.abs(np.log(box.uparea_km2 / km2)).idxmin()]

    # ------------------------------------------------------------------ HydroBASINS side
    def region_of(self, lat: float, lon: float) -> str:
        """HydroBASINS region of a point, from the nearest outlet that has attributes."""
        o = self.outlets[self.outlets.region.notna()]
        near = o[(np.abs(o.latitude.values - lat) < 1.0) & (np.abs(o.longitude.values - lon) < 1.0)]
        if near.empty:
            raise LookupError(
                f"no sub-basin outlet with HydroBASINS attributes within 1 degree of ({lat}, {lon})"
            )
        d = haversine_km(lat, lon, near.latitude.values, near.longitude.values)
        return str(near.region.iloc[int(np.argmin(d))])

    def polygons(self, ids: list[int]):
        """Level-12 polygons for the given ids as a GeoDataFrame indexed by HYBAS_ID."""
        out = []
        for region, grp in self.attrs.loc[ids].groupby("region"):
            where = "HYBAS_ID IN (" + ",".join(str(int(i)) for i in grp.index) + ")"
            g = pyogrio.read_dataframe(
                cache.hybas_shapefile(region), where=where, columns=["HYBAS_ID"]
            )
            out.append(g)
        g = pd.concat(out)
        g["HYBAS_ID"] = g.HYBAS_ID.astype("int64")
        missing = {int(i) for i in ids} - set(g.HYBAS_ID)
        if missing:
            raise LookupError(f"no HydroBASINS polygon for {sorted(missing)}")
        return g.set_index("HYBAS_ID")

    def containing(self, lat: float, lon: float) -> int:
        """HYBAS_ID of the level-12 polygon that contains the point."""
        shp = cache.hybas_shapefile(self.region_of(lat, lon))
        e = 0.02
        g = pyogrio.read_dataframe(
            shp, bbox=(lon - e, lat - e, lon + e, lat + e), columns=["HYBAS_ID"]
        )
        pt = Point(lon, lat)
        hit = g[g.contains(pt)]
        if len(hit) == 1:
            return int(hit.HYBAS_ID.iloc[0])
        if len(hit) > 1:
            raise LookupError(f"({lat}, {lon}) is inside {len(hit)} level-12 polygons")
        # on a shared edge, or in a sliver between polygons: the polygon it touches
        d = g.distance(pt)
        if g.empty or d.min() > 1e-4:
            raise LookupError(f"({lat}, {lon}) is inside no HydroBASINS level-12 polygon")
        return int(g.HYBAS_ID.iloc[int(np.argmin(d.values))])

    def upstream_of(self, hybas: int) -> list[int]:
        if self._ups is None:
            nd = self.attrs.NEXT_DOWN
            self._ups = (
                nd[nd != 0].reset_index().groupby("NEXT_DOWN").HYBAS_ID.apply(list).to_dict()
            )
        return self._ups.get(int(hybas), [])

    def neighbours(self, hybas: int) -> set[int]:
        """The polygon itself, the two polygons below it, and everything that flows directly
        into it or into the polygon below it."""
        out = {int(hybas)}
        down = int(self.attrs.NEXT_DOWN.get(hybas, 0))
        if down:
            out.add(down)
            out.update(self.upstream_of(down))
            down2 = int(self.attrs.NEXT_DOWN.get(down, 0))
            if down2:
                out.add(down2)
        out.update(self.upstream_of(hybas))
        return out

    # ------------------------------------------------------------------ the rule
    def candidates(self, lat: float, lon: float, containing: int) -> pd.DataFrame:
        o = self.outlets
        d = haversine_km(lat, lon, o.latitude.values, o.longitude.values)
        ids = set(o.index[d <= RADIUS_KM]) | (self.neighbours(containing) & set(o.index))
        c = o.loc[sorted(ids)].copy()
        c["dist_km"] = haversine_km(lat, lon, c.latitude.values, c.longitude.values)
        c["adjacent"] = c.index.isin(self.neighbours(containing))
        return c.dropna(subset=["UP_AREA"])

    def match(self, lat: float, lon: float, ref_km2: float) -> dict:
        """Apply the rule at a reference point with reference area `ref_km2`."""
        cont = self.containing(lat, lon)
        cand = self.candidates(lat, lon, cont)
        if cand.empty:
            raise LookupError(f"no sub-basin of the release near ({lat}, {lon})")
        cand = cand.assign(off=np.abs(np.log(cand.UP_AREA / ref_km2)))
        cont_in_release = cont in cand.index
        cont_km2 = float(self.attrs.UP_AREA.get(cont, np.nan))
        if cont_in_release and cand.off[cont] <= TOL:
            pick, method = cont, "containing"
        else:
            tied = cand[cand.off <= cand.off.min() + TIE]
            pick = int(tied.dist_km.idxmin())
            method = "adjacent, by area" if bool(cand.adjacent[pick]) else "nearby, by area"
        off = float(cand.off[pick])
        return {
            "containing": cont,
            "containing_km2": cont_km2,
            "containing_in_release": cont_in_release,
            "basin": pick,
            "basin_km2": float(cand.UP_AREA[pick]),
            "ratio": float(cand.UP_AREA[pick] / ref_km2),
            "method": method,
            "verdict": "ok" if off <= TOL else ("check" if off <= TOL_CHECK else "fail"),
            "outlet_km": float(cand.dist_km[pick]),
            "candidates": cand,
        }
