"""Station audit: is each framework gauge compared at the same river reach in both models?

Evaluation 1 scores GRR 2026 against the model each framework runs on at the framework's own
gauges. That is only legitimate if the Google sub-basin and the GloFAS cell sit on the same
reach as the gauge. This script makes that a test, one row and one map per station:

- the reference point: the gauge's own coordinates (DHM, DRE, FFWC, ABN, GRDC, SWALIM); for
  Nigeria's Flood Hub gauges, which are virtual, the basin outlet itself (no independent check
  of location is possible, only of drainage area);
- the reference area: the largest GloFAS v4 upstream area within 0.1 degree of the reference
  point, from the mirror's cell index (an independent drainage model of the same gauge);
- the Google basin in use (`outputs/stations_mapped.csv`, or the Nigeria rescore mapping) with
  its HydroBASINS UP_AREA, and every outlet within RADIUS_KM as a candidate;
- the recommended basin: the candidate whose UP_AREA is closest in log ratio to the reference
  area (the rule `impact_eval/points.py` already uses for the 61-country run);
- a verdict: `ok` when the basin in use is the recommended one and its area is within
  TOL_OK of the reference; `check` when within TOL_CHECK; `fail` when a candidate matches the
  reference clearly better (a tributary joins between the outlet and the gauge) or the area is
  further off than TOL_CHECK.

The map shows the GloFAS river network (cells drawn as segments to their downstream cell,
weight by upstream area), the HydroBASINS polygon of the basin in use and of the recommended
one where they differ, every candidate outlet, the gauge and the incumbent GloFAS cell.

Inputs: the release's outlet file and return periods (GCS, anonymous); the HydroBASINS level-12
attribute table (blob, container `global`); HydroBASINS level-12 polygons (local shapefiles,
`--hybas-dir`, from https://www.hydrosheds.org/products/hydrobasins); the mirror cell index
(`glofas_mirror.load_index()`, two minutes; cache it with `--cells`); GRDC station coordinates
for Nigeria (blob, `ds-aa-nga-flooding/raw/grdc/GRDC-Daily.nc`); SWALIM station coordinates
(blob, `ds-aa-som-floods/raw/swalim/Search Data  SNRFA.csv`).

Outputs: outputs/audit/stations_audit.csv and outputs/audit/stations/<station>.png.

    uv run scripts/audit_stations.py --hybas-dir ~/Documents/global_gis DIR2 --cells CACHE.parquet
"""

from __future__ import annotations

import argparse
import io
import re
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
import pyogrio
import xarray as xr

matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "impact_eval"))
import common
import glofas_mirror as gm
from fetch_glofas_recent import POINTS as INCUMBENT_CELLS
from grrr_2026_11 import open_release
from rescore_nga import MAPPING as NGA_GRDC
from stations import STATIONS

OUT = Path("outputs/audit")
RADIUS_KM = 25.0  # sub-basin outlets on a large river are 10 to 30 km apart
TOL_OK, TOL_CHECK = 0.10, 0.25  # |log ratio| of Google area to reference area
BETTER = 0.05  # a candidate must beat the basin in use by this much in |log ratio| to count
NET_MIN_KM2 = 300.0  # smallest GloFAS cell drawn on the map
HALF_DEG = 0.5  # map half-width

HYBAS_BLOB = "hydrobasins/v1c/processed/lev12_attributes.parquet"
GRDC_BLOB = "ds-aa-nga-flooding/raw/grdc/GRDC-Daily.nc"
SWALIM_BLOB = "ds-aa-som-floods/raw/swalim/Search Data  SNRFA.csv"

# the cell the incumbent GloFAS series was taken from, by station key in stations.py naming
INCUMBENT = {}
for _v, _y, _pts in INCUMBENT_CELLS.values():
    for _k, _ll in _pts.items():
        INCUMBENT[_k.lower().replace("_", " ")] = _ll


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    d = (
        np.sin((p2 - p1) / 2) ** 2
        + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0 * np.arcsin(np.sqrt(d))


def swalim_coords() -> dict[str, tuple[float, float]]:
    """SWALIM station coordinates. The file's Latitude column holds the longitude and its
    Longitude column the latitude (Luuq is at 3.79 N, 42.54 E); swapped here, and checked."""
    raw = common._client().get_blob_client(SWALIM_BLOB).download_blob().readall()
    df = pd.read_csv(io.BytesIO(raw))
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
    raw = common._client().get_blob_client(GRDC_BLOB).download_blob().readall()
    p = OUT / "_grdc_daily.nc"
    p.write_bytes(raw)
    ds = xr.open_dataset(p, engine="netcdf4")
    df = ds[["geo_x", "geo_y"]].to_dataframe().reset_index()
    return {int(r.id): (float(r.geo_y), float(r.geo_x)) for r in df.itertuples()}


def reference_stations() -> list[dict]:
    """One row per gauge: name, framework, hybas id in use, reference point, incumbent cell."""
    mapped = pd.read_csv("outputs/stations_mapped.csv").set_index("station")
    sw = swalim_coords()
    rows, seen = [], set()
    for s in STATIONS:
        key = re.sub(r" \((Gu|Deyr)\)$", "", s.name)
        if key in seen:
            continue
        seen.add(key)
        hb = int(mapped.loc[s.name, "subhybas"].replace("subhybas_", ""))
        if s.iso3 == "SOM":
            lat, lon = sw[key.lower()]
            ref_kind = "SWALIM gauge"
        elif s.lat is not None:
            lat, lon = s.lat, s.lon
            ref_kind = "gauge coordinates (stations.py)"
        else:
            lat, lon = (
                float(mapped.loc[s.name, "outlet_lat"]),
                float(mapped.loc[s.name, "outlet_lon"]),
            )
            ref_kind = "virtual Flood Hub gauge: outlet itself"
        inc = INCUMBENT.get(key.lower().split(" (")[0]) or INCUMBENT.get(key.lower().split(" ")[0])
        if key.startswith("N'Djamena"):
            inc = INCUMBENT["ndjamena"]
        rows.append(
            {
                "station": key,
                "framework": s.framework,
                "iso3": s.iso3,
                "hybas_in_use": hb,
                "ref_lat": lat,
                "ref_lon": lon,
                "ref_kind": ref_kind,
                "incumbent_cell": inc,
                "source": "stations_mapped.csv",
            }
        )
    gc = grdc_coords()
    for gid, name, hb, note in NGA_GRDC:
        lat, lon = gc[gid]
        rows.append(
            {
                "station": f"{name} GRDC {gid}" + (f" ({note})" if note else ""),
                "framework": "Nigeria 2026 gauge test",
                "iso3": "NGA",
                "hybas_in_use": int(hb.replace("hybas_", "")),
                "ref_lat": lat,
                "ref_lon": lon,
                "ref_kind": "GRDC catalogue",
                "incumbent_cell": None,
                "source": "rescore_nga.MAPPING",
            }
        )
    return rows


def glofas_reference(
    idx: pd.DataFrame, lat: float, lon: float, match_km2: float | None = None
) -> tuple[float, float, float]:
    """The GloFAS cell that stands for the gauge: the largest upstream area within 0.1 degree of
    the point, or, for a virtual gauge (`match_km2`), the cell whose area is closest to the
    Google basin's, which only tests that a GloFAS reach of that size exists at the outlet."""
    box = (np.abs(idx.lat.values - lat) <= 0.1) & (np.abs(idx.lon.values - lon) <= 0.1)
    if not box.any():
        raise LookupError(f"no GloFAS land cell within 0.1 degree of ({lat}, {lon})")
    sub = idx[box]
    up = sub.uparea_km2.values
    i = int(np.argmax(up)) if match_km2 is None else int(np.argmin(np.abs(np.log(up / match_km2))))
    r = sub.iloc[i]
    return float(r.lat), float(r.lon), float(r.uparea_km2)


def verdict(ratio_use: float, ratio_rec: float, in_radius: bool) -> tuple[str, bool]:
    """(verdict, a materially better candidate exists). A neighbour basin a hair closer to the
    reference is not a different reach; only an improvement of more than BETTER in log ratio
    (a tributary joining between outlet and gauge) counts."""
    a, b = abs(np.log(ratio_use)), abs(np.log(ratio_rec))
    better = a - b > BETTER
    if a > TOL_CHECK or (better and a > TOL_OK) or (not in_radius and a > TOL_OK):
        return "fail", better
    if a > TOL_OK or better or not in_radius:
        return "check", better
    return "ok", better


def recommend(cand: pd.DataFrame) -> pd.Series:
    """The candidate whose area is closest to the reference; ties within BETTER go to the nearest."""
    a = np.abs(np.log(cand.ratio.values))
    tied = cand[a <= a.min() + BETTER]
    return tied.iloc[int(np.argmin(tied.dist_km.values))]


def polygons(hybas_dirs: list[Path], region: str, ids: list[int]):
    shp = next((f for d in hybas_dirs for f in d.rglob(f"hybas_{region}_lev12_v1c.shp")), None)
    if shp is None:
        raise FileNotFoundError(f"hybas_{region}_lev12_v1c.shp not under {hybas_dirs}")
    where = "HYBAS_ID IN (" + ",".join(str(i) for i in ids) + ")"
    g = pyogrio.read_dataframe(shp, where=where, columns=["HYBAS_ID"])
    missing = set(ids) - set(g.HYBAS_ID.astype("int64"))
    if missing:
        raise LookupError(f"{shp.name}: no polygon for {sorted(missing)}")
    return g.set_index(g.HYBAS_ID.astype("int64"))


def draw(row: dict, cand: pd.DataFrame, idx: pd.DataFrame, polys, path: Path) -> None:
    lat0, lon0 = row["ref_lat"], row["ref_lon"]
    box = (np.abs(idx.lat.values - lat0) <= HALF_DEG) & (np.abs(idx.lon.values - lon0) <= HALF_DEG)
    net = idx[box & (idx.uparea_km2.values >= NET_MIN_KM2)]
    down = idx.loc[idx.index.intersection(net.downstream_cell.values)]
    fig, ax = plt.subplots(figsize=(8.5, 8.5), dpi=130)
    for hb, color, label in [
        (row["hybas_recommended"], "#e39a60", "recommended basin"),
        (row["hybas_in_use"], "#0f6e8c", "basin in use"),
    ]:
        if hb in polys.index and (hb == row["hybas_in_use"] or hb != row["hybas_in_use"]):
            polys.loc[[hb]].plot(
                ax=ax, facecolor=color, alpha=0.18, edgecolor=color, linewidth=1.2, label=label
            )
    # river network: a segment from each cell to its downstream cell
    dn = net.downstream_cell.values
    ok = np.isin(dn, down.index.values)
    seg_lat = np.c_[net.lat.values[ok], down.lat.reindex(dn[ok]).values]
    seg_lon = np.c_[net.lon.values[ok], down.lon.reindex(dn[ok]).values]
    lw = 0.3 + 1.4 * (np.log10(net.uparea_km2.values[ok]) - np.log10(NET_MIN_KM2)) / 4
    for la, lo, w in zip(seg_lat, seg_lon, lw, strict=True):
        ax.plot(lo, la, color="#5b8fa8", linewidth=w, solid_capstyle="round", zorder=2)
    ax.scatter(
        cand.longitude,
        cand.latitude,
        s=14,
        color="#9aa7b0",
        zorder=4,
        label=f"outlets within {RADIUS_KM:.0f} km",
    )
    use = cand[cand.hybas == row["hybas_in_use"]]
    rec = cand[cand.hybas == row["hybas_recommended"]]
    ax.scatter(
        use.longitude, use.latitude, s=90, color="#0f6e8c", zorder=6, label="Google outlet in use"
    )
    if row["hybas_recommended"] != row["hybas_in_use"]:
        ax.scatter(
            rec.longitude,
            rec.latitude,
            s=90,
            facecolor="none",
            edgecolor="#e39a60",
            linewidth=2,
            zorder=6,
            label="recommended outlet",
        )
    ax.scatter(
        [lon0],
        [lat0],
        marker="^",
        s=120,
        color="#182026",
        zorder=7,
        label=f"reference point: {row['ref_kind']}",
    )
    ax.scatter(
        [row["glofas_lon"]],
        [row["glofas_lat"]],
        marker="s",
        s=60,
        color="#2a7a3b",
        zorder=7,
        label="GloFAS reference cell",
    )
    if row["incumbent_cell"]:
        ax.scatter(
            [row["incumbent_cell"][1]],
            [row["incumbent_cell"][0]],
            marker="s",
            s=60,
            facecolor="none",
            edgecolor="#7b4fa0",
            linewidth=2,
            zorder=7,
            label="incumbent GloFAS cell",
        )
    ax.set_xlim(lon0 - HALF_DEG, lon0 + HALF_DEG)
    ax.set_ylim(lat0 - HALF_DEG, lat0 + HALF_DEG)
    ax.set_aspect(1 / np.cos(np.radians(lat0)))
    ax.set_title(
        f"{row['station']} ({row['framework']}): {row['verdict'].upper()}\n"
        f"Google basin in use {row['hybas_in_use']}: {row['google_up_area_km2']:,.0f} km2, {row['outlet_dist_km']:.1f} km from the reference point; "
        f"GloFAS reference {row['glofas_up_area_km2']:,.0f} km2 (ratio {row['area_ratio']:.2f})\n"
        + (
            f"recommended {row['hybas_recommended']}: {row['rec_up_area_km2']:,.0f} km2 (ratio {row['rec_ratio']:.2f}), {row['rec_dist_km']:.1f} km"
            if row["hybas_recommended"] != row["hybas_in_use"]
            else "no candidate matches the reference area better"
        ),
        fontsize=9,
        loc="left",
    )
    ax.legend(loc="lower left", fontsize=7.5, framealpha=0.9)
    ax.set_xlabel("lon")
    ax.set_ylabel("lat")
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--hybas-dir",
        type=Path,
        nargs="+",
        required=True,
        help="folder(s) holding hybas_<region>_lev12_v1c.shp (searched recursively)",
    )
    p.add_argument(
        "--cells", type=Path, help="parquet cache of glofas_mirror.load_index(); written if absent"
    )
    a = p.parse_args()
    (OUT / "stations").mkdir(parents=True, exist_ok=True)

    if a.cells and a.cells.exists():
        idx = pd.read_parquet(a.cells)
    else:
        idx = gm.load_index()
        if a.cells:
            idx.to_parquet(a.cells)
    idx = idx.set_index("cell", drop=False)

    _, _, rp, outlets = open_release()
    out = outlets.to_dataframe().reset_index()
    out = out[out.gauge_id.isin(rp.index)].reset_index(drop=True)
    out["hybas"] = out.gauge_id.str.replace("subhybas_", "").astype("int64")
    hy = common.blob_read_parquet(HYBAS_BLOB, container="global").set_index("HYBAS_ID")
    out = out.join(hy[["UP_AREA", "region"]], on="hybas")
    out["rp2"] = rp.loc[out.gauge_id, 2.0].values

    rows = []
    for st in reference_stations():
        virtual = st["ref_kind"].startswith("virtual")
        use_row = out[out.hybas == st["hybas_in_use"]]
        if use_row.empty or np.isnan(use_row.UP_AREA.iloc[0]):
            raise LookupError(
                f"{st['station']}: basin in use {st['hybas_in_use']} is not in the release or has no UP_AREA"
            )
        use_row = use_row.iloc[0]
        glat, glon, gup = glofas_reference(
            idx, st["ref_lat"], st["ref_lon"], float(use_row.UP_AREA) if virtual else None
        )
        d = haversine_km(st["ref_lat"], st["ref_lon"], out.latitude.values, out.longitude.values)
        cand = out[d <= RADIUS_KM].assign(dist_km=d[d <= RADIUS_KM]).dropna(subset=["UP_AREA"])
        if cand.empty:
            raise LookupError(
                f"{st['station']}: no outlet with UP_AREA within {RADIUS_KM} km of the reference point"
            )
        cand = cand.assign(ratio=cand.UP_AREA / gup)
        in_radius = st["hybas_in_use"] in cand.hybas.values
        use_dist = float(
            haversine_km(st["ref_lat"], st["ref_lon"], use_row.latitude, use_row.longitude)
        )
        use_ratio = float(use_row.UP_AREA / gup)
        rec = recommend(cand)
        v, better = verdict(use_ratio, float(rec.ratio), in_radius)
        if not better and in_radius:
            rec = cand[cand.hybas == st["hybas_in_use"]].iloc[0]  # the basin in use stands
        st.update(
            glofas_lat=glat,
            glofas_lon=glon,
            glofas_up_area_km2=gup,
            in_radius=in_radius,
            outlet_dist_km=use_dist,
            google_up_area_km2=float(use_row.UP_AREA),
            google_rp2=float(use_row.rp2),
            area_ratio=use_ratio,
            hybas_recommended=int(rec.hybas),
            rec_up_area_km2=float(rec.UP_AREA),
            rec_ratio=float(rec.ratio),
            rec_dist_km=float(rec.dist_km),
            rec_rp2=float(rec.rp2),
            n_candidates=len(cand),
            verdict=v,
        )
        ids = sorted({st["hybas_in_use"], st["hybas_recommended"]})
        polys = polygons(a.hybas_dir, str(use_row.region), ids)
        slug = re.sub(r"[^a-z0-9]+", "_", st["station"].lower()).strip("_")
        if not in_radius:
            cand = pd.concat([cand, use_row.to_frame().T.assign(dist_km=use_dist, ratio=use_ratio)])
        draw(st, cand, idx, polys, OUT / "stations" / f"{slug}.png")
        st["map"] = f"stations/{slug}.png"
        rows.append(st)
        print(
            f"{st['verdict']:5s} {st['station']:42s} use {st['google_up_area_km2']:>12,.0f} ref {gup:>12,.0f} ratio {use_ratio:.2f} dist {use_dist:4.1f} km"
            + (
                f"  -> {st['hybas_recommended']} {st['rec_up_area_km2']:,.0f} km2 ratio {st['rec_ratio']:.2f} at {st['rec_dist_km']:.1f} km"
                if st["hybas_recommended"] != st["hybas_in_use"]
                else ""
            )
        )

    df = pd.DataFrame(rows)
    df["incumbent_cell"] = df.incumbent_cell.map(lambda t: f"{t[0]},{t[1]}" if t else "")
    df.to_csv(OUT / "stations_audit.csv", index=False)
    print(
        f"\n{OUT / 'stations_audit.csv'}: {len(df)} stations; verdicts {df.verdict.value_counts().to_dict()}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
