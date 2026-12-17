"""Stage 2b: the GAUL 2015 admin units each kept point lies in.

EM-DAT says where a flood was by listing admin units with their GAUL 2015 codes (`adm1_code`
or `adm2_code` in its Admin Units field). To ask whether a model's rivers were in flood in the
place a flood was recorded, each river point needs the same codes. FAO serves the GAUL 2015
boundaries from a public WFS, and its level 2 layer carries both codes, so one layer places a
point at both levels. The team's own boundaries (FieldMaps, by pcode) would need EM-DAT's unit
names matched to them; the codes match GAUL exactly.

    --fetch   store a dated copy on the project blob: for each country of the test, the level 2
              units that meet the bounding box of its kept points (raw/gaul2015/<date>/<iso3>.parquet),
              and the code list of the whole layer without shapes (raw/gaul2015/<date>/codes.csv).
              Then set GAUL_DATE to that date.
    default   read the dated copy and write, for every kept point, the unit it lies in:
              outputs/impact_eval/points_admin.parquet, also processed/impact_eval/summary/ on the blob.

A request that returns fewer features than it matched raises. The fetch is resumable: a
country whose file of the day is on the blob is skipped unless --force. An upload that times
out is tried three times and then raises. A point that lies in no unit
(off a coast, in a lake) keeps empty codes and is counted in the printed summary.

The shapes are FAO's and stay on the project blob. Nothing here is written to results/.

Usage:
    uv run scripts/impact_eval/admin_units.py --fetch
    uv run scripts/impact_eval/admin_units.py
    uv run scripts/impact_eval/admin_units.py --countries NPL SOM   # a named subset
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import tempfile
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
from common import OUT, PROJECT_PREFIX, blob_exists, kept_points, publish_table, require

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import CACHE

import cache

WFS = "https://data.apps.fao.org/map/gsrv/gsrv1/gaul/wfs"
LAYER = "gaul:g2015_2014_2"
GAUL_DATE = "2026-12-08"  # the dated copy every script reads
MARGIN = 0.01  # degrees added to a country's bounding box
CODES = ["adm0_code", "adm1_code", "adm2_code"]


def blob_path(name: str, date: str = GAUL_DATE) -> str:
    return f"{PROJECT_PREFIX}/raw/gaul2015/{date}/{name}"


def _get(**params) -> tuple[bytes, dict]:
    """One GetFeature request, whole or not at all."""
    import requests

    r = requests.get(
        WFS,
        params={
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": LAYER,
            "outputFormat": "application/json",
            **params,
        },
        headers={"User-Agent": "data-client"},
        timeout=1800,
    )
    r.raise_for_status()
    j = r.json()
    if not (j["numberReturned"] == j["numberMatched"] == len(j["features"])):
        raise ValueError(
            f"WFS returned {j['numberReturned']} of {j['numberMatched']} features for {params}; "
            "the server cut the answer short"
        )
    return r.content, j


def _upload(f: Path, name: str, tries: int = 3) -> None:
    """Put a file on the project blob and keep the cache copy in step, as `cache.blob_upload`
    does, with a write timeout long enough for a large file on a shared connection. India's
    units did not go up in three tries at the client's default of 20 seconds a write, while a
    pull was using the same line. A timed-out write is retried and printed each time."""
    import ocha_stratus as stratus
    from azure.core.exceptions import ServiceResponseError

    client = stratus.get_container_client("projects", "dev", write=True).get_blob_client(name)
    for attempt in range(1, tries + 1):
        try:
            with open(f, "rb") as fh:
                client.upload_blob(fh, overwrite=True, connection_timeout=900, read_timeout=900)
            break
        except ServiceResponseError as e:
            print(
                f"  upload of {name} failed (attempt {attempt}/{tries}): {str(e)[:160]}", flush=True
            )
            if attempt == tries:
                raise
            time.sleep(15 * attempt)
    local = CACHE / "blob" / "projects" / name
    local.parent.mkdir(parents=True, exist_ok=True)
    local.write_bytes(f.read_bytes())


def fetch(pts: pd.DataFrame, force: bool = False) -> str:
    today = dt.date.today().isoformat()
    with tempfile.TemporaryDirectory() as d:
        _, j = _get(propertyName=",".join(CODES))
        codes = pd.DataFrame([f["properties"] for f in j["features"]])[CODES].astype(int)
        f = Path(d) / "codes.csv"
        codes.drop_duplicates().sort_values(CODES).to_csv(f, index=False)
        _upload(f, blob_path("codes.csv", today))
        print(f"{len(codes):,} level 2 units in the layer", flush=True)
        for iso3, p in pts.groupby("iso3"):
            name = blob_path(f"{iso3}.parquet", today)
            if not force and blob_exists(name):
                print(f"{iso3}: stored already, skipping (use --force to fetch again)", flush=True)
                continue
            box = (
                p.longitude.min() - MARGIN,
                p.latitude.min() - MARGIN,
                p.longitude.max() + MARGIN,
                p.latitude.max() + MARGIN,
            )
            cql = "BBOX(wkb_geometry,{:.4f},{:.4f},{:.4f},{:.4f},'EPSG:4326')".format(*box)
            content, j = _get(srsName="EPSG:4326", CQL_FILTER=cql)
            units = gpd.GeoDataFrame.from_features(j["features"], crs=4326)[[*CODES, "geometry"]]
            if units.geometry.isna().any() or units[CODES].isna().any().any():
                raise ValueError(f"{iso3}: a unit came back with no shape or no code")
            f = Path(d) / f"{iso3}.parquet"
            units.astype(dict.fromkeys(CODES, int)).to_parquet(f, index=False)
            _upload(f, name)
            print(
                f"{iso3}: {len(units):,} units, {len(content) / 1e6:.1f} MB fetched, "
                f"{f.stat().st_size / 1e6:.1f} MB stored",
                flush=True,
            )
    return today


def place(iso3: str, p: pd.DataFrame) -> pd.DataFrame:
    """gauge_id, iso3 and the GAUL codes of the unit each point lies in (empty where none)."""
    units = gpd.read_parquet(cache.blob(blob_path(f"{iso3}.parquet")))[[*CODES, "geometry"]]
    if units.crs is None or units.crs.to_epsg() != 4326:
        raise ValueError(f"{iso3}: the stored units are not in EPSG:4326")
    g = gpd.GeoDataFrame(
        p[["gauge_id", "iso3"]], geometry=gpd.points_from_xy(p.longitude, p.latitude), crs=4326
    )
    j = gpd.sjoin(g, units, predicate="within", how="left")
    if j.gauge_id.duplicated().any():
        raise ValueError(
            f"{iso3}: {int(j.gauge_id.duplicated().sum())} points lie in more than one level 2 unit"
        )
    out = pd.DataFrame(j[["gauge_id", "iso3", *CODES]])
    for c in CODES:
        out[c] = out[c].astype("Int64")
    return out


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--fetch", action="store_true", help="store today's copy of the units on the blob"
    )
    p.add_argument(
        "--force", action="store_true", help="with --fetch, fetch countries stored already"
    )
    p.add_argument(
        "--countries",
        nargs="*",
        help="fetch or place this subset only; the table then holds these countries and no others",
    )
    a = p.parse_args()
    pts = pd.read_parquet(require(OUT / "points.parquet", "run points.py first"))
    pts = pts[pts.keep]
    if set(pts.gauge_id) != set(kept_points().gauge_id):
        raise ValueError("points.parquet and kept_points() disagree")
    if a.countries:
        unknown = sorted(set(a.countries) - set(pts.iso3))
        if unknown:
            raise ValueError(f"no kept points in {unknown}")
        pts = pts[pts.iso3.isin(a.countries)]
        print(f"subset: {sorted(a.countries)}")
    if a.fetch:
        today = fetch(pts, a.force)
        print(f'stored under {blob_path("", today)}; set GAUL_DATE = "{today}" to use it')
        return 0
    out = pd.concat([place(iso3, d) for iso3, d in pts.groupby("iso3")], ignore_index=True)
    none = out.adm2_code.isna()
    by = out[none].groupby("iso3").size().sort_values(ascending=False)
    print(
        f"{len(out):,} points, {int(none.sum()):,} in no unit ({none.mean():.2%}); "
        f"most: {by.head(5).to_dict()}"
    )
    publish_table(out, "points_admin.parquet")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
