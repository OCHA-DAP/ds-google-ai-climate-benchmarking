"""Stage 1: the countries CERF has funded a rapid-response flood in, from the public OneGMS feed.

Reads the dated copy of the feed on the project blob through `scripts/cerf.py` (one row per
application; window "Rapid Response", emergency type "Flood"; storms and "multiple
emergencies" are not floods) and writes

    outputs/impact_eval/cerf_rr_flood_applications.csv   the applications, as the feed gives them
    outputs/impact_eval/countries.csv                     iso3, country, applications, usd, first/last year
    outputs/impact_eval/cerf_country_year.csv             iso3, year, usd, applications, and the same
                                                          without the applications marked anticipatory

and the last two again under results/impact_eval/, which is what the site reads.

An application is marked anticipatory by the team mirror's rule (`cerf.py`): those
allocations were released on a forecast, most of them a GloFAS trigger, so `score.py` also
scores the CERF years without them.

Usage:
    uv run scripts/impact_eval/countries.py
"""

from __future__ import annotations

import sys
from pathlib import Path

from common import OUT, RESULTS_DIR

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cerf
import provenance


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    fl = cerf.flood_applications()
    fl.to_csv(OUT / "cerf_rr_flood_applications.csv", index=False)
    inputs = {"cerf_feed": cerf.FEED_DATE, "feed_blob": f"projects/{cerf.feed_blob()}"}

    rr = fl[~fl.aa]
    cy = (
        fl.groupby(["countryCode", "year"])
        .agg(usd=("usd", "sum"), applications=("applicationCode", "size"))
        .join(
            rr.groupby(["countryCode", "year"]).agg(
                usd_not_anticipatory=("usd", "sum"),
                applications_not_anticipatory=("applicationCode", "size"),
            )
        )
        .fillna({"usd_not_anticipatory": 0.0, "applications_not_anticipatory": 0})
        .reset_index()
        .rename(columns={"countryCode": "iso3"})
    )
    cy["applications_not_anticipatory"] = cy.applications_not_anticipatory.astype(int)
    cy.to_csv(OUT / "cerf_country_year.csv", index=False)
    provenance.write_table(
        cy, f"{RESULTS_DIR}/cerf_country_year.csv", script=__file__, inputs=inputs
    )

    co = (
        fl.groupby("countryCode")
        .agg(
            country=("countryName", "first"),
            applications=("applicationCode", "size"),
            usd=("usd", "sum"),
            first_year=("year", "min"),
            last_year=("year", "max"),
            applications_anticipatory=("aa", "sum"),
        )
        .reset_index()
        .rename(columns={"countryCode": "iso3"})
        .sort_values("usd", ascending=False)
    )
    co["applications_anticipatory"] = co.applications_anticipatory.astype(int)
    co.to_csv(OUT / "countries.csv", index=False)
    provenance.write_table(co, f"{RESULTS_DIR}/countries.csv", script=__file__, inputs=inputs)
    print(
        f"{len(fl)} rapid-response flood applications, {len(co)} countries, "
        f"{fl.year.min()}-{fl.year.max()}, US${fl.usd.sum() / 1e6:,.0f}M; {int(fl.aa.sum())} marked anticipatory"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
