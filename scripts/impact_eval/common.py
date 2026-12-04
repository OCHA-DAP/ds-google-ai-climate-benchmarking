"""Shared parameters, paths and blob helpers for the impact evaluation."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import ocha_stratus as stratus
import pandas as pd

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1])
)  # scripts/: paths, provenance, glofas_mirror

from paths import OUTPUTS

# Parameters of the protocol (spec, "Points" and "Scoring"). Every one is a stated default.
YEARS = (1981, 2024)  # both reanalyses cover these calendar years in full
RPS = (2, 5, 10)  # return periods, years
UPAREA_MIN_KM2 = 1000.0  # the river network the mirror page shows
RADIUS_KM = 10.0  # outlet to GloFAS cell search radius, as map_stations.py
AREA_TOL = 2.0  # the two models' drainage areas must agree within this factor
MIN_DAYS_PER_YEAR = 360  # a year with fewer valid days has no annual maximum

OUT = OUTPUTS / "impact_eval"
RESULTS_DIR = "impact_eval"  # under results/: the summary tables the site reads

# Blob layout follows the team convention {PROJECT_PREFIX}/{raw|processed}/{datasource}/{filename}
# in the `projects` container (dev stage). Only what other projects can reuse goes to `global`
# (the GloFAS mirror, the HydroBASINS table).
PROJECT_PREFIX = "ds-google-ai-climate-benchmarking"
BLOB_PREFIX = f"{PROJECT_PREFIX}/processed/impact_eval"


def blob_name(*parts: str) -> str:
    return "/".join((BLOB_PREFIX, *parts))


def _client(write: bool = False, container: str = "projects"):
    return stratus.get_container_client(container, "dev", write=write)


def blob_exists(name: str, container: str = "projects") -> bool:
    return _client(container=container).get_blob_client(name).exists()


def blob_write_parquet(df: pd.DataFrame, name: str, container: str = "projects") -> None:
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    _client(write=True, container=container).get_blob_client(name).upload_blob(
        buf.getvalue(), overwrite=True
    )


def blob_read_parquet(name: str, container: str = "projects") -> pd.DataFrame:
    return pd.read_parquet(
        io.BytesIO(_client(container=container).get_blob_client(name).download_blob().readall())
    )


def require(path: Path, hint: str) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: {hint}")
    return path


def env(name: str) -> str:
    v = os.environ.get(name)
    if not v:
        raise OSError(f"{name} is not set")
    return v


def blob_write_csv(df: pd.DataFrame, name: str) -> None:
    _client(write=True).get_blob_client(name).upload_blob(
        df.to_csv(index=False).encode(), overwrite=True
    )


def publish_table(df: pd.DataFrame, filename: str) -> None:
    """A derived table goes to outputs/ and to <BLOB_PREFIX>/summary/ on the blob."""
    OUT.mkdir(parents=True, exist_ok=True)
    if filename.endswith(".parquet"):
        df.to_parquet(OUT / filename, index=False)
        blob_write_parquet(df, blob_name("summary", filename))
    else:
        df.to_csv(OUT / filename, index=False)
        blob_write_csv(df, blob_name("summary", filename))


def check_points(iso3: str, got: pd.Series, kept: pd.DataFrame, what: str) -> None:
    """Raise unless a per-country file holds exactly the points the points table keeps for the
    country. The files are pulled once and reused, so without this a change to the matching
    rule, or to which outlets belong to a country, would be scored on the old points."""
    want, have = set(kept.loc[kept.iso3 == iso3, "gauge_id"]), set(got)
    if want != have:
        raise ValueError(
            f"{iso3}: {what} holds {len(have):,} points and the points table keeps {len(want):,} "
            f"({len(want - have):,} not pulled, {len(have - want):,} no longer kept); "
            f"run `impact_eval/pull.py --countries {iso3} --force`"
        )


def kept_points() -> pd.DataFrame:
    """The points the current points table keeps: iso3 and gauge_id."""
    pts = pd.read_parquet(require(OUT / "points.parquet", "run points.py first"))
    return pts.loc[pts.keep, ["iso3", "gauge_id"]]


def sync_from_blob(kind: str, isos: list[str]) -> list[str]:
    """Fill outputs/impact_eval/<kind>/ from the blob for the countries whose file is there;
    returns the isos that have one. Lets score and agreement run on a machine that did not pull."""
    (OUT / kind).mkdir(parents=True, exist_ok=True)
    have = []
    for iso in isos:
        local = OUT / kind / f"{iso}.parquet"
        if local.exists():
            have.append(iso)
            continue
        name = blob_name(kind, f"{iso}.parquet")
        if blob_exists(name):
            blob_read_parquet(name).to_parquet(local, index=False)
            have.append(iso)
    return have
