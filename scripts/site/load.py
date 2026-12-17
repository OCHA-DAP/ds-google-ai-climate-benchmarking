"""Read results/ and reference/ for the site build. Standard library only.

Tables come back as lists of dicts of strings, exactly as the CSV has them; `num` and `integer`
convert a cell and say which file and column a bad value came from. Nothing here fills a
missing value: a missing file, column or number is an error.
"""

from __future__ import annotations

import csv
import json
import math
import sys
import tomllib
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import REFERENCE, RESULTS


@cache
def rows(rel: str) -> tuple[dict[str, str], ...]:
    path = RESULTS / rel
    if not path.exists():
        raise FileNotFoundError(
            f"results/{rel} is missing; `uv run scripts/pipeline.py --list` shows the stage that writes it"
        )
    with open(path, newline="") as f:
        out = tuple(csv.DictReader(f))
    if not out:
        raise ValueError(f"results/{rel} has no rows")
    return out


@cache
def js(rel: str):
    path = RESULTS / rel
    if not path.exists():
        raise FileNotFoundError(f"results/{rel} is missing")
    return json.loads(path.read_text())


@cache
def ref(name: str) -> dict:
    path = REFERENCE / f"{name}.toml"
    if not path.exists():
        raise FileNotFoundError(f"reference/{name}.toml is missing")
    return tomllib.loads(path.read_text())


def manifest() -> dict:
    return js("MANIFEST.json")["files"]


def blank(x) -> bool:
    return x is None or x == "" or (isinstance(x, float) and math.isnan(x))


def num(x, what: str = "value") -> float:
    """A cell as a float. A blank or non-numeric cell is an error naming `what`."""
    if blank(x):
        raise ValueError(f"{what} is blank")
    try:
        v = float(x)
    except (TypeError, ValueError) as e:
        raise ValueError(f"{what} is not a number: {x!r}") from e
    if math.isnan(v):
        raise ValueError(f"{what} is NaN")
    return v


def opt(x) -> float | None:
    """A cell that is allowed to be blank (the table says so by leaving it empty): None then."""
    return None if blank(x) or (isinstance(x, str) and x.lower() == "nan") else float(x)


def integer(x, what: str = "value") -> int:
    v = num(x, what)
    if abs(v - round(v)) > 1e-9:
        raise ValueError(f"{what} = {x} is not a whole number")
    return round(v)


def same(cell: str, v) -> bool:
    """A cell against a wanted value: equal as text, or equal as numbers (a column that holds
    blanks is written as floats, so 3 is stored as "3.0")."""
    if cell == str(v):
        return True
    try:
        return float(cell) == float(v)
    except (TypeError, ValueError):
        return False


def one(table, what: str = "row", **cond) -> dict[str, str]:
    """The single row matching every key=value; anything but exactly one is an error."""
    hit = where(table, **cond)
    if len(hit) != 1:
        raise LookupError(f"{what}: expected one row with {cond}, found {len(hit)}")
    return hit[0]


def where(table, **cond) -> list[dict[str, str]]:
    return [r for r in table if all(same(r[k], v) for k, v in cond.items())]
