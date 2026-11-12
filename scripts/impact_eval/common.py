"""Shared parameters, paths and blob helpers for the impact evaluation."""

from __future__ import annotations

import io
import os
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import glofas_mirror as gm  # noqa: E402

# Parameters of the protocol (spec, "Points" and "Scoring"). Every one is a stated default.
YEARS = (1981, 2024)  # both reanalyses cover these calendar years in full
RPS = (2, 5, 10)  # return periods, years
UPAREA_MIN_KM2 = 1000.0  # the river network the mirror page shows
RADIUS_KM = 10.0  # outlet to GloFAS cell search radius, as map_stations.py
AREA_TOL = 2.0  # the two models' drainage areas must agree within this factor
MIN_DAYS_PER_YEAR = 360  # a year with fewer valid days has no annual maximum

OUT = Path("outputs/impact_eval")
BLOB_PREFIX = "impact_eval"  # under the `global` container, beside glofas/


def blob_name(*parts: str) -> str:
    return "/".join((BLOB_PREFIX, *parts))


def blob_exists(name: str) -> bool:
    return gm._container().get_blob_client(name).exists()


def blob_write_parquet(df: pd.DataFrame, name: str) -> None:
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    gm._container(write=True).get_blob_client(name).upload_blob(buf.getvalue(), overwrite=True)


def blob_read_parquet(name: str) -> pd.DataFrame:
    return pd.read_parquet(io.BytesIO(gm._container().get_blob_client(name).download_blob().readall()))


def require(path: Path, hint: str) -> Path:
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: {hint}")
    return path


def env(name: str) -> str:
    v = os.environ.get(name)
    if not v:
        raise OSError(f"{name} is not set")
    return v
