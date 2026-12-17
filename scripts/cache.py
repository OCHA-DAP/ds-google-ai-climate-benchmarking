"""Local copies of remote inputs, fetched when missing.

Nothing in cache/ is the only copy of anything: every function here names the remote source
it reads and fills the cache from it, so deleting cache/ costs a download and nothing else.
The sources are immutable (a dated Google release, HydroBASINS v1c, the GloFAS v4 cell
index) or dated extracts on the project blob, so a cached file is never stale; delete a file
to fetch it again.

A source that cannot be reached raises. No function returns a partial or empty table.
"""

from __future__ import annotations

import io
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

import ocha_stratus as stratus
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from paths import CACHE

HYDROSHEDS = "https://data.hydrosheds.org/file/hydrobasins/standard/hybas_{region}_lev12_v1c.zip"
HYBAS_ATTRS_BLOB = "hydrobasins/v1c/processed/lev12_attributes.parquet"  # container `global`
REGIONS = ("af", "ar", "as", "au", "eu", "gr", "na", "sa", "si")


def blob(name: str, container: str = "projects") -> Path:
    """A blob from the team's dev storage as a local file, cache/blob/<container>/<name>."""
    path = CACHE / "blob" / container / name
    if not path.exists():
        client = stratus.get_container_client(container, "dev").get_blob_client(name)
        if not client.exists():
            raise FileNotFoundError(f"blob {container}/{name} does not exist (dev storage)")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(client.download_blob().readall())
        tmp.replace(path)
    return path


def blob_upload(
    local: Path, name: str, container: str = "projects", overwrite: bool = False
) -> None:
    """Put a local file on the team's dev storage and keep the cache copy in step."""
    client = stratus.get_container_client(container, "dev", write=True).get_blob_client(name)
    client.upload_blob(local.read_bytes(), overwrite=overwrite)
    path = CACHE / "blob" / container / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(local.read_bytes())


def cells_index() -> pd.DataFrame:
    """The GloFAS v4 mirror's cell index: one row per land cell of the 0.05 degree grid with
    cell, row, col, lat, lon, uparea_km2 and downstream_cell (global/glofas/v4/reanalysis/
    cells.parquet on the blob; 6.2 million rows, two minutes to download)."""
    path = CACHE / "glofas_v4_cells.parquet"
    if not path.exists():
        import glofas_mirror as gm

        idx = gm.load_index()
        if len(idx) < 6_000_000:
            raise ValueError(f"cell index has {len(idx):,} rows, expected about 6.2 million")
        CACHE.mkdir(exist_ok=True)
        idx.to_parquet(path, index=False)
    return pd.read_parquet(path)


def hybas_attributes() -> pd.DataFrame:
    """HydroBASINS level-12 attributes for every region, indexed by HYBAS_ID: NEXT_DOWN,
    MAIN_BAS, SUB_AREA, UP_AREA (km2), PFAF_ID, region. Built by impact_eval/hydrobasins.py."""
    return pd.read_parquet(blob(HYBAS_ATTRS_BLOB, container="global")).set_index("HYBAS_ID")


def hybas_shapefile(region: str) -> Path:
    """Path to hybas_<region>_lev12_v1c.shp. Looked for under $HYBAS_DIR if that is set, then
    in cache/hydrobasins/; downloaded from HydroSHEDS (public, 80 to 120 MB a region) when in
    neither."""
    if region not in REGIONS:
        raise ValueError(f"unknown HydroBASINS region {region!r}; one of {REGIONS}")
    name = f"hybas_{region}_lev12_v1c"
    roots = [CACHE / "hydrobasins"]
    if os.environ.get("HYBAS_DIR"):
        roots.insert(0, Path(os.environ["HYBAS_DIR"]))
    for root in roots:
        hit = next(iter(root.rglob(f"{name}.shp")), None) if root.exists() else None
        if hit:
            return hit
    dest = CACHE / "hydrobasins" / name
    dest.mkdir(parents=True, exist_ok=True)
    url = HYDROSHEDS.format(region=region)
    print(f"downloading {url}", file=sys.stderr, flush=True)
    # HydroSHEDS refuses urllib's default client identifier
    req = urllib.request.Request(url, headers={"User-Agent": "ds-google-ai-climate-benchmarking"})
    with urllib.request.urlopen(req, timeout=300) as r:
        raw = r.read()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        members = [m for m in z.namelist() if Path(m).name.startswith(name) and Path(m).name == m]
        if f"{name}.shp" not in members:
            raise FileNotFoundError(f"{url} holds no {name}.shp; members: {z.namelist()[:8]}")
        z.extractall(dest, members=members)
    return dest / f"{name}.shp"


def release_outlets() -> pd.DataFrame:
    """Every sub-basin of the November 2026 release that carries predictions, one row each:
    gauge_id (`subhybas_<id>`), hybas, latitude and longitude of the outlet (Google's
    unofficial outlet file), HydroBASINS UP_AREA, SUB_AREA, NEXT_DOWN and region, and the
    release's return-period discharges as rp2, rp5, ... (m3/s)."""
    path = CACHE / "grrr_2026_11_outlets.parquet"
    if not path.exists():
        from grrr_2026_11 import open_release

        _, _, rp, outlets = open_release()
        out = outlets.to_dataframe().reset_index()
        out = out[out.gauge_id.isin(rp.index)].reset_index(drop=True)
        if len(out) < 900_000:
            raise ValueError(f"only {len(out):,} outlets carry predictions, expected about 970,000")
        out["hybas"] = out.gauge_id.str.replace("subhybas_", "", regex=False).astype("int64")
        out = out.join(
            hybas_attributes()[["UP_AREA", "SUB_AREA", "NEXT_DOWN", "region"]], on="hybas"
        )
        for c in rp.columns:
            out[f"rp{float(c):g}"] = rp[c].reindex(out.gauge_id).values
        CACHE.mkdir(exist_ok=True)
        out.to_parquet(path, index=False)
    return pd.read_parquet(path)


def emdat_vintage() -> str:
    """When the team's EM-DAT snapshot was last replaced (global/emdat/processed/emdat_all.parquet).
    The snapshot is refreshed by hand, so every script that reads it records this."""
    props = (
        stratus.get_container_client("global", "dev")
        .get_blob_client("emdat/processed/emdat_all.parquet")
        .get_blob_properties()
    )
    return props.last_modified.date().isoformat()
