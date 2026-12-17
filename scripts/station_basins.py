"""The basin each station is scored on, read from results/stations/stations.csv.

That table is written by `map_stations.py` and is the only place a basin id is recorded.
Every scoring script asks here, so a basin cannot be changed in one script and not another.
"""

from __future__ import annotations

import sys
from functools import cache
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from paths import RESULTS

TABLE = RESULTS / "stations" / "stations.csv"


@cache
def _table() -> pd.DataFrame:
    if not TABLE.exists():
        raise FileNotFoundError(f"{TABLE} missing: run scripts/map_stations.py first")
    return pd.read_csv(TABLE)


def used(station: str) -> str:
    """`hybas_<id>` of the basin the station is scored on."""
    t = _table()
    r = t[(t.station == station) & (t.role == "used")]
    if len(r) != 1:
        raise KeyError(f"{station!r}: {len(r)} rows with role 'used' in {TABLE.name}")
    return f"hybas_{int(r.hybas.iloc[0])}"


def listed(station: str) -> list[tuple[str, str, str]]:
    """Every basin written down for the station as (hybas id, role, label): the one used first,
    then the ones recorded elsewhere, which are scored beside it."""
    t = _table()
    r = t[t.station == station]
    if r.empty or (r.role == "used").sum() != 1:
        raise KeyError(f"{station!r} is not in {TABLE.name} with exactly one basin used")
    r = pd.concat([r[r.role == "used"], r[r.role != "used"]])
    return [(f"hybas_{int(x.hybas)}", x.role, x.label) for x in r.itertuples()]


def of_framework(framework: str) -> list[str]:
    """Station names of a framework, in table order."""
    t = _table()
    names = list(dict.fromkeys(t[t.framework == framework].station))
    if not names:
        raise KeyError(f"no station of framework {framework!r} in {TABLE.name}")
    return names
