"""Give every station its Google sub-basin, check it, and write down what a map needs.

For each station in `stations.py` the rule in `basins.py` is applied at the station's
reference point (docs/decisions/0005):

- "framework" stations keep the framework's own basin. Where the framework also has a GloFAS
  cell there (Somalia), the basin's drainage area is checked against the cell's, and the rule
  is run from the cell to see whether it lands on the same basin. Where it has none (Nigeria's
  virtual gauges), the only check possible is that a GloFAS reach of that size exists at the
  outlet.
- "cell" stations get the basin their GloFAS cell falls in, accepted when the two drainage
  areas agree within 10 percent, otherwise the adjacent basin whose area matches.
- "gauge" stations get the basin the gauge falls in, checked the same way against the largest
  GloFAS upstream area within 0.1 degree of the gauge.

Basins recorded elsewhere for a station (a spoke repository, a notebook) are checked against
the same reference and written as extra rows, `role` = "recorded", with how they sit on the
river network relative to the basin used.

A gauge's coordinates are only as good as their rounding (the GRDC file gives arc-minutes,
about 1.5 km). Where a gauge lies within PRECISION_KM of a confluence that brings in at least
MATERIAL of the basin's area, and the reach above the confluence would also pass the area
check, neither location nor area can tell which side the gauge is on: the verdict is `check`
and `reason` says so (Yidere Bode at the Sokoto confluence).

Writes, through provenance.py:

    results/stations/stations.csv        one row per station and basin; `role` = "used" is the
                                         basin every other script scores
    results/stations/maps/<slug>.json    what the site draws for each station: river network,
                                         polygons, outlets, the reference point
    results/stations/grdc_flows.csv      observed mean flow at the Nigerian GRDC stations, over
                                         each record and over days common to the stations
                                         around the Niger-Benue confluence: the evidence that
                                         Lokoja carries the combined flow

    uv run scripts/map_stations.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).parent))
import basins
import provenance
from stations import STATIONS, Station

import cache

GRDC_BLOB = "ds-aa-nga-flooding/raw/grdc/GRDC-Daily.nc"
SWALIM_BLOB = "ds-aa-som-floods/raw/swalim/Search Data  SNRFA.csv"
NET_MIN_KM2 = 300.0  # smallest GloFAS cell drawn on a map
HALF_DEG = 0.5  # map half-width, widened when a drawn outlet lies outside it
SIMPLIFY_DEG = 0.002  # polygon simplification for the map, about 200 m
PRECISION_KM = 2.0  # how far a gauge's stated position can be from where it is
MATERIAL = 0.05  # a joining tributary matters when it brings at least this share of the area
# stations whose common-day mean flows are compared: Lokoja against the Niger above the Benue
# confluence (Baro), the Benue (Umaisha, Makurdi) and the Niger below it (Onitsha)
FLOW_SETS = {
    "Lokoja, Baro, Umaisha": (1834101, 1834015, 1835025),
    "Lokoja, Baro, Makurdi": (1834101, 1834015, 1835020),
    "Lokoja, Onitsha": (1834101, 1834020),
}


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def swalim_coords() -> dict[str, tuple[float, float]]:
    """SWALIM station coordinates. The file's Latitude column holds the longitude and its
    Longitude column the latitude (Luuq is at 3.79 N, 42.54 E); swapped here, and checked."""
    df = pd.read_csv(cache.blob(SWALIM_BLOB))
    out = {}
    for r in df.itertuples():
        lat, lon = float(r.Longitude), float(r.Latitude)
        if not (-2 < lat < 12 and 40 < lon < 52):
            raise ValueError(
                f"SWALIM {r._3}: ({lat}, {lon}) is not in Somalia; column order changed?"
            )
        out[str(r._3).lower()] = (lat, lon)
    return out


def grdc_coords() -> dict[int, tuple[float, float]]:
    ds = xr.open_dataset(cache.blob(GRDC_BLOB), engine="netcdf4")
    df = ds[["geo_x", "geo_y"]].to_dataframe().reset_index()
    return {int(r.id): (float(r.geo_y), float(r.geo_x)) for r in df.itertuples()}


def gauge_of(s: Station, sw: dict, gr: dict) -> tuple[float, float] | None:
    if s.grdc_id is not None:
        if s.grdc_id not in gr:
            raise KeyError(f"{s.name}: GRDC {s.grdc_id} is not in the GRDC file")
        return gr[s.grdc_id]
    if s.swalim is not None:
        if s.swalim not in sw:
            raise KeyError(f"{s.name}: no SWALIM station named {s.swalim!r}")
        return sw[s.swalim]
    return s.gauge


def verdict_of(ratio: float) -> str:
    off = abs(np.log(ratio))
    return "ok" if off <= basins.TOL else ("check" if off <= basins.TOL_CHECK else "fail")


def relation(net: basins.Network, other: int, used: int) -> str:
    """How a recorded basin sits on the network relative to the basin used."""
    if other == used:
        return "the basin used"
    a = net.attrs
    km2 = lambda b: f"{a.UP_AREA[b]:,.0f} km2"
    if int(a.NEXT_DOWN.get(other, 0)) == used:
        rest = [b for b in net.upstream_of(used) if b != other]
        add = (
            "; the basin used also takes in " + ", ".join(f"{b} ({km2(b)})" for b in rest)
            if rest
            else ""
        )
        return f"flows into the basin used{add}"
    if int(a.NEXT_DOWN.get(used, 0)) == other:
        rest = [b for b in net.upstream_of(other) if b != used]
        add = "; it also takes in " + ", ".join(f"{b} ({km2(b)})" for b in rest) if rest else ""
        return f"the basin used flows into it{add}"
    # walk down from each to see whether one is upstream of the other within 30 polygons
    for start, end, text in (
        (other, used, "upstream of the basin used"),
        (used, other, "downstream of the basin used"),
    ):
        b, steps = start, 0
        while b and steps < 30:
            b = int(a.NEXT_DOWN.get(b, 0))
            steps += 1
            if b == end:
                return f"{text}, {steps} polygons away"
    return "on a different branch of the network"


def head(net: basins.Network, hybas: int, lat: float, lon: float) -> dict:
    """What joins at the head of a basin: the polygons that flow straight into it, how far the
    reference point is from their outlets, and the share of the basin's area that arrives by
    any inflow other than the largest (the tributary side of a confluence at the head)."""
    ups = [b for b in net.upstream_of(hybas) if np.isfinite(net.attrs.UP_AREA.get(b, np.nan))]
    if not ups:
        return {
            "head_inflows": "",
            "head_km": np.nan,
            "joins_share": 0.0,
            "main_inflow_km2": np.nan,
        }
    area = net.attrs.UP_AREA.loc[ups].sort_values(ascending=False)
    total = float(net.attrs.UP_AREA[hybas])
    parts, dists = [], []
    for b, a in area.items():
        if b in net.outlets.index:
            o = net.outlets.loc[b]
            d = float(basins.haversine_km(lat, lon, o.latitude, o.longitude))
            dists.append(d)
            parts.append(f"{b} ({a:,.0f} km2, outlet {d:.1f} km away)")
        else:
            parts.append(f"{b} ({a:,.0f} km2, not in the release)")
    return {
        "head_inflows": "; ".join(parts),
        "head_km": min(dists) if dists else np.nan,
        "joins_share": float((area.iloc[1:].sum()) / total),
        "main_inflow_km2": float(area.iloc[0]),
    }


def grdc_flows(grdc_ids: dict[int, str]) -> pd.DataFrame:
    """Mean observed flow per GRDC station over its record, and over the days common to each
    set in FLOW_SETS. Observed against observed, so it does not depend on either model."""
    ds = xr.open_dataset(cache.blob(GRDC_BLOB), engine="netcdf4")
    q = ds["runoff_mean"].to_pandas()
    q = q.where(q > -900)
    river = dict(zip(ds.id.values.tolist(), ds.river_name.values.tolist(), strict=True))
    rows = []
    for gid, name in grdc_ids.items():
        s = q[gid].dropna()
        if s.empty:
            raise ValueError(f"GRDC {gid} ({name}) has no readings")
        rows.append(
            {
                "comparison": "own record",
                "station": name,
                "grdc_id": gid,
                "river": river[gid].title(),
                "n_days": len(s),
                "start": s.index.min().date().isoformat(),
                "end": s.index.max().date().isoformat(),
                "mean_m3s": float(s.mean()),
            }
        )
    for label, ids in FLOW_SETS.items():
        j = q[list(ids)].dropna()
        if len(j) < 365:
            raise ValueError(f"{label}: only {len(j)} common days")
        for gid in ids:
            rows.append(
                {
                    "comparison": label,
                    "station": grdc_ids[gid],
                    "grdc_id": gid,
                    "river": river[gid].title(),
                    "n_days": len(j),
                    "start": j.index.min().date().isoformat(),
                    "end": j.index.max().date().isoformat(),
                    "mean_m3s": float(j[gid].mean()),
                }
            )
    return pd.DataFrame(rows)


def map_data(
    net: basins.Network, st: dict, rows: list[dict], cand: pd.DataFrame, box: float | None
) -> dict:
    """Everything the site needs to draw the station, rounded to keep the file small."""
    lat0, lon0 = st["ref_lat"], st["ref_lon"]
    pts = [(r["outlet_lat"], r["outlet_lon"]) for r in rows]
    half = max(
        HALF_DEG,
        *(abs(la - lat0) + 0.08 for la, _ in pts),
        *(abs(lo - lon0) + 0.08 for _, lo in pts),
    )
    c = net.cells
    inbox = c[(np.abs(c.lat.values - lat0) <= half) & (np.abs(c.lon.values - lon0) <= half)]
    netc = inbox[inbox.uparea_km2 >= NET_MIN_KM2]
    down = c.set_index("cell").reindex(netc.downstream_cell.values)
    seg = [
        [
            round(float(a), 4),
            round(float(b), 4),
            round(float(d), 4),
            round(float(e), 4),
            round(float(k)),
        ]
        for a, b, d, e, k in zip(
            netc.lon, netc.lat, down.lon, down.lat, netc.uparea_km2, strict=True
        )
        if np.isfinite(d)
    ]
    ids = sorted({r["hybas"] for r in rows} | {st["containing"]})
    polys = net.polygons(ids)
    shapes = {}
    for hid, geom in polys.geometry.items():
        g = geom.simplify(SIMPLIFY_DEG, preserve_topology=True)
        parts = list(g.geoms) if g.geom_type == "MultiPolygon" else [g]
        shapes[str(hid)] = [
            [[round(x, 4), round(y, 4)] for x, y in p.exterior.coords] for p in parts
        ]
    near = cand[(np.abs(cand.latitude - lat0) <= half) & (np.abs(cand.longitude - lon0) <= half)]
    return {
        "station": st["station"],
        "center": [round(lat0, 4), round(lon0, 4)],
        "half_deg": round(half, 3),
        "network": seg,
        "polygons": shapes,
        "outlets": [
            [
                round(float(o.longitude), 4),
                round(float(o.latitude), 4),
                int(o.hybas),
                round(float(o.UP_AREA)),
            ]
            for o in near.itertuples()
        ],
        "search_box_deg": box,
    }


def main() -> int:
    net = basins.Network()
    sw, gr = swalim_coords(), grdc_coords()
    out_rows, maps = [], {}
    for s in STATIONS:
        gauge = gauge_of(s, sw, gr)
        cell = net.cell_at(*s.cell) if s.cell else None
        box = None
        # the reference point and its drainage area
        if cell is not None:
            ref_lat, ref_lon, ref_km2 = float(cell.lat), float(cell.lon), float(cell.uparea_km2)
            ref_kind, ref_src = "the framework's GloFAS cell", "the cell's own upstream area"
        elif gauge is not None:
            big = net.largest_cell_near(*gauge)
            ref_lat, ref_lon, ref_km2 = gauge[0], gauge[1], float(big.uparea_km2)
            ref_kind = "gauge"
            ref_src = (
                f"largest GloFAS upstream area within {basins.GAUGE_BOX_DEG} degree of the gauge"
            )
            box = basins.GAUGE_BOX_DEG
        else:  # a framework basin with no location of its own: take the outlet, and ask only
            # whether a GloFAS reach of the basin's size exists there
            hid = int(s.recorded[0][0].replace("hybas_", ""))
            o = net.outlets.loc[hid]
            near = net.cell_closest_in_area(float(o.latitude), float(o.longitude), float(o.UP_AREA))
            ref_lat, ref_lon, ref_km2 = (
                float(o.latitude),
                float(o.longitude),
                float(near.uparea_km2),
            )
            ref_kind = "none: a virtual gauge, the basin outlet stands in"
            ref_src = f"GloFAS cell within {basins.GAUGE_BOX_DEG} degree of the outlet closest in area to the basin"
            box = basins.GAUGE_BOX_DEG

        m = net.match(ref_lat, ref_lon, ref_km2)
        cand = m["candidates"]
        if s.basis == "framework":
            used = int(s.recorded[0][0].replace("hybas_", ""))
            if used not in net.outlets.index:
                raise KeyError(f"{s.name}: the framework's basin {used} is not in the release")
            method = "the framework's own basin"
        else:
            used, method = m["basin"], m["method"]
        base = {
            "station": s.name,
            "framework": s.framework,
            "iso3": s.iso3,
            "basis": s.basis,
            "ref_kind": ref_kind,
            "ref_lat": ref_lat,
            "ref_lon": ref_lon,
            "ref_km2": ref_km2,
            "ref_km2_source": ref_src,
            "containing": m["containing"],
            "containing_km2": m["containing_km2"],
            "rule_basin": m["basin"],
            "gauge_lat": gauge[0] if gauge else np.nan,
            "gauge_lon": gauge[1] if gauge else np.nan,
            "gauge_source": s.gauge_source or ("SWALIM station file" if s.swalim else ""),
            "cell_lat": float(cell.lat) if cell is not None else np.nan,
            "cell_lon": float(cell.lon) if cell is not None else np.nan,
            "cell_km2": float(cell.uparea_km2) if cell is not None else np.nan,
        }
        listed = [(used, "used", method)] + [
            (int(h.replace("hybas_", "")), "recorded", who)
            for h, who in s.recorded
            if int(h.replace("hybas_", "")) != used
        ]
        rows = []
        for hid, role, label in listed:
            if hid not in net.outlets.index:
                raise KeyError(f"{s.name}: basin {hid} ({label}) is not in the release")
            o = net.outlets.loc[hid]
            if not np.isfinite(o.UP_AREA):
                raise ValueError(f"{s.name}: basin {hid} has no HydroBASINS upstream area")
            ratio = float(o.UP_AREA / ref_km2)
            v, reason = verdict_of(ratio), ""
            h = head(net, hid, ref_lat, ref_lon)
            if (
                role == "used"
                and v == "ok"
                and ref_kind == "gauge"
                and h["joins_share"] >= MATERIAL
                and h["head_km"] <= PRECISION_KM
                and abs(np.log(h["main_inflow_km2"] / ref_km2)) <= basins.TOL
            ):
                v = "check"
                reason = (
                    f"the gauge's stated position is {h['head_km']:.1f} km from a confluence that brings in "
                    f"{100 * h['joins_share']:.0f}% of the basin's area, inside the precision of its coordinates; "
                    f"the reach above the confluence ({h['main_inflow_km2']:,.0f} km2) also passes the area check"
                )
            elif v != "ok":
                reason = f"drainage area {100 * (ratio - 1):+.0f}% against the reference"
            rows.append(
                {
                    **base,
                    "role": role,
                    "label": label,
                    "hybas": hid,
                    "subhybas": f"subhybas_{hid}",
                    "basin_km2": float(o.UP_AREA),
                    "ratio": ratio,
                    "verdict": v,
                    "reason": reason,
                    **h,
                    "same_as_rule": hid == m["basin"],
                    "recorded_as_used": any(
                        int(h.replace("hybas_", "")) == used for h, _ in s.recorded
                    ),
                    "relation": relation(net, hid, used),
                    "outlet_lat": float(o.latitude),
                    "outlet_lon": float(o.longitude),
                    "outlet_km": float(
                        basins.haversine_km(ref_lat, ref_lon, o.latitude, o.longitude)
                    ),
                    "rp2_m3s": float(o.rp2),
                    "rp5_m3s": float(o.rp5),
                }
            )
        out_rows += rows
        # every drawn outlet must be in the candidate table the map lists
        extra = net.outlets.loc[[r["hybas"] for r in rows if r["hybas"] not in cand.index]]
        maps[slug(s.name)] = map_data(net, rows[0], rows, pd.concat([cand, extra]), box)
        u = rows[0]
        print(
            f"{u['verdict']:5s} {s.name:32s} {u['hybas']} {u['basin_km2']:>12,.0f} km2  ref {ref_km2:>12,.0f}  "
            f"ratio {u['ratio']:.3f}  {method}"
            + "".join(
                f"\n        recorded {r['hybas']} {r['basin_km2']:>12,.0f} ratio {r['ratio']:.3f} {r['verdict']}: {r['relation']}"
                for r in rows[1:]
            ),
            flush=True,
        )

    df = pd.DataFrame(out_rows)
    inputs = {
        "release": "distributed_model_2026_11 (outlets, return periods)",
        "hydrobasins": "HydroBASINS v1c level 12 (attributes on the blob, polygons from HydroSHEDS)",
        "glofas_cells": "global/glofas/v4/reanalysis/cells.parquet",
        "grdc": f"projects/{GRDC_BLOB}",
        "swalim": f"projects/{SWALIM_BLOB}",
        "tolerance": basins.TOL,
        "radius_km": basins.RADIUS_KM,
        "gauge_box_deg": basins.GAUGE_BOX_DEG,
    }
    provenance.write_table(df, "stations/stations.csv", script=__file__, inputs=inputs)
    for k, v in maps.items():
        provenance.write_json(v, f"stations/maps/{k}.json", script=__file__, inputs=inputs)
    flows = grdc_flows({s.grdc_id: s.name.split(" (GRDC")[0] for s in STATIONS if s.grdc_id})
    provenance.write_table(
        flows, "stations/grdc_flows.csv", script=__file__, inputs={"grdc": f"projects/{GRDC_BLOB}"}
    )
    used = df[df.role == "used"]
    print(
        f"\n{len(used)} stations; verdicts {used.verdict.value_counts().to_dict()}; "
        f"{int((~used.same_as_rule).sum())} framework basins differ from the rule's choice"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
