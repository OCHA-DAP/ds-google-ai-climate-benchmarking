"""CERF flood allocations from the public OneGMS feed, one loader for every script.

The feed (https://cerfgms-webapi.unocha.org/v1/application/All.json, no authentication, one
row per application) is read from the dated copy on the project blob, so a rerun scores the
same allocations until someone deliberately fetches a new copy:

    uv run scripts/cerf.py --fetch      # store today's feed on the blob as a new dated copy
                                        # (then set FEED_DATE below to that date)

An allocation is marked anticipatory by the rule the team's database mirror uses
(`aa.cerf_allocation.aa_keyword`, ds-knowledge-base infrastructure/datasets/cerf-onegms.md):
its title or emergency type contains "anticipat" or "early action". On 3 Dec 2026 this rule on
the feed reproduced the mirror's flood rows for the six framework countries exactly.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from paths import PROJECT_PREFIX

import cache

FEED_URL = "https://cerfgms-webapi.unocha.org/v1/application/All.json"
FEED_DATE = "2026-11-12"  # the dated copy every script reads
REQUIRED = (
    "applicationCode",
    "countryCode",
    "countryName",
    "windowFullName",
    "emergencyTypeName",
    "applicationTitle",
    "year",
    "totalAmountApproved",
)
AA_WORDS = ("anticipat", "early action")


def feed_blob(date: str = FEED_DATE) -> str:
    # the name says "rr_flood" for history; the file is the whole feed, every window and type
    return f"{PROJECT_PREFIX}/raw/cerf/cerf_rr_flood_applications_{date}.json"


def load_feed(date: str = FEED_DATE) -> pd.DataFrame:
    """Every CERF application in the dated copy of the feed, with `usd`, integer `year` and
    the `aa` flag."""
    df = pd.DataFrame(json.loads(cache.blob(feed_blob(date)).read_text()))
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise KeyError(f"feed copy of {date} has no column(s) {missing}")
    if df.applicationCode.duplicated().any():
        raise ValueError("feed has duplicate applicationCode rows; the key is not unique")
    df["usd"] = pd.to_numeric(df.totalAmountApproved, errors="raise").astype(float)
    df["year"] = df.year.astype(int)
    text = (df.applicationTitle.fillna("") + " " + df.emergencyTypeName.fillna("")).str.lower()
    df["aa"] = text.apply(lambda s: any(w in s for w in AA_WORDS))
    return df


def flood_applications(date: str = FEED_DATE) -> pd.DataFrame:
    """Rapid-response flood applications (storms and "multiple emergencies" are not floods)."""
    df = load_feed(date)
    fl = df[(df.windowFullName == "Rapid Response") & (df.emergencyTypeName == "Flood")]
    if fl.empty:
        raise ValueError(
            "no Rapid Response / Flood applications in the feed; did the field values change?"
        )
    return fl.sort_values(["countryCode", "year", "applicationCode"]).reset_index(drop=True)


def flood_by_year(iso3: str, date: str = FEED_DATE) -> tuple[dict[int, float], dict[int, float]]:
    """US$ per year for one country: (rapid response not marked anticipatory, anticipatory)."""
    fl = flood_applications(date)
    sub = fl[fl.countryCode == iso3]
    rr = sub[~sub.aa].groupby("year").usd.sum().astype(float).to_dict()
    aa = sub[sub.aa].groupby("year").usd.sum().astype(float).to_dict()
    return rr, aa


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--fetch", action="store_true", help="store today's feed on the blob as a new dated copy"
    )
    a = p.parse_args()
    if a.fetch:
        import requests

        r = requests.get(FEED_URL, timeout=120)
        r.raise_for_status()
        rows = r.json()
        if len(rows) < 1000:
            raise ValueError(f"feed returned {len(rows)} applications, expected over 1,600")
        today = dt.date.today().isoformat()
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "All.json"
            f.write_text(json.dumps(rows))
            cache.blob_upload(f, feed_blob(today))
        print(
            f'{len(rows)} applications stored as {feed_blob(today)}; set FEED_DATE = "{today}" to use it'
        )
        return 0
    fl = flood_applications()
    print(
        f"feed of {FEED_DATE}: {len(fl)} rapid-response flood applications, {fl.countryCode.nunique()} countries, "
        f"{fl.year.min()}-{fl.year.max()}, US${fl.usd.sum() / 1e6:,.0f}M; {int(fl.aa.sum())} marked anticipatory"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
