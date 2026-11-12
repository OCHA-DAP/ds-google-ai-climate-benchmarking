"""Stage 1: the countries CERF has funded a rapid-response flood in, from the public OneGMS feed.

Reads https://cerfgms-webapi.unocha.org/v1/application/All.json (no auth; one row per
application, keyed on applicationCode), keeps window "Rapid Response" and emergency type
"Flood" (storms and "multiple emergencies" are not floods), and writes

    outputs/impact_eval/cerf_rr_flood_applications.csv   the applications, as the feed gives them
    outputs/impact_eval/countries.csv                     iso3, country, applications, usd, first/last year
    outputs/impact_eval/cerf_country_year.csv             iso3, year, usd, applications

Usage:
    uv run scripts/impact_eval/countries.py [--feed path/to/All.json]

The feed as fetched on 2026-11-12 is kept at common.RAW_CERF_FEED on the project blob, so the
country list can be rebuilt without OneGMS; pass it with --feed after downloading.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
import requests

from common import OUT

FEED = "https://cerfgms-webapi.unocha.org/v1/application/All.json"


def load_feed(path: Path | None) -> pd.DataFrame:
    if path is None:
        r = requests.get(FEED, timeout=120)
        r.raise_for_status()
        rows = r.json()
    else:
        rows = json.loads(path.read_text())
    df = pd.DataFrame(rows)
    for col in ("applicationCode", "countryCode", "windowFullName", "emergencyTypeName", "year", "totalAmountApproved"):
        if col not in df.columns:
            raise KeyError(f"feed has no column {col}; columns: {sorted(df.columns)[:40]}")
    if df.applicationCode.duplicated().any():
        raise ValueError("feed has duplicate applicationCode rows; the key is not unique")
    return df


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--feed", type=Path, help="a saved copy of All.json instead of fetching")
    a = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    df = load_feed(a.feed)
    fl = df[(df.windowFullName == "Rapid Response") & (df.emergencyTypeName == "Flood")].copy()
    if fl.empty:
        raise ValueError("no Rapid Response / Flood applications in the feed; the field values changed?")
    fl["usd"] = pd.to_numeric(fl.totalAmountApproved, errors="raise").astype(float)
    fl["year"] = fl.year.astype(int)
    fl = fl.sort_values(["countryCode", "year", "applicationCode"])
    fl.to_csv(OUT / "cerf_rr_flood_applications.csv", index=False)

    cy = (
        fl.groupby(["countryCode", "year"])
        .agg(usd=("usd", "sum"), applications=("applicationCode", "size"))
        .reset_index()
        .rename(columns={"countryCode": "iso3"})
    )
    cy.to_csv(OUT / "cerf_country_year.csv", index=False)

    co = (
        fl.groupby("countryCode")
        .agg(
            country=("countryName", "first"),
            applications=("applicationCode", "size"),
            usd=("usd", "sum"),
            first_year=("year", "min"),
            last_year=("year", "max"),
        )
        .reset_index()
        .rename(columns={"countryCode": "iso3"})
        .sort_values("usd", ascending=False)
    )
    co.to_csv(OUT / "countries.csv", index=False)
    print(
        f"{len(fl)} rapid-response flood applications, {len(co)} countries, "
        f"{fl.year.min()}-{fl.year.max()}, US${fl.usd.sum()/1e6:,.0f}M"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
