"""Stage 4c: the country test year by year, for showing how it counts.

For every scored country and year from 2000: each model's share of river points at or above
their own 5-year level, whether the pooled test flags the year (the rule of `score.py`'s pooled
rows, rebuilt by `score_timing.pooled_flags`), and whether the year is a CERF allocation year
or one of EM-DAT's highest years for people affected. The results page draws one country from
it as a worked example of Question 2.

EM-DAT's counts stay out: only whether a year is among the country's highest, which is the
same fact `top_emdat_years.csv` already holds. The flags rebuilt here must give the hits in
results/impact_eval/impact_stats.csv, or the script stops.

Output: results/impact_eval/country_years.csv

Usage:
    uv run scripts/impact_eval/country_years.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from common import OUT, RESULTS_DIR, require
from score import CERF_FROM, EMDAT_FROM, MODELS
from score_timing import RP, check_against_stats, pooled_flags

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import provenance


def main() -> int:
    cy = pd.read_csv(require(OUT / "country_year.csv", "run score.py"))
    flags = pooled_flags(cy)
    check_against_stats(flags)
    out = cy.loc[cy.year >= EMDAT_FROM, ["iso3", "year"]].copy()
    for m in MODELS:
        out[f"share_{m}"] = cy.loc[cy.year >= EMDAT_FROM, f"score_{m}_rp{RP}"].round(4)
    for record in ("emdat", "cerf"):
        f = flags[flags.record == record]
        for m in MODELS:
            g = f[f.model == m].set_index(["iso3", "year"]).flagged.rename(f"flag_{m}_{record}")
            out = out.join(g, on=["iso3", "year"])
        rec = f[f.model == MODELS[0]].set_index(["iso3", "year"]).impact
        out = out.join(rec.rename(f"{record}_year"), on=["iso3", "year"])
    if out[[c for c in out if c.endswith("_emdat") or c == "emdat_year"]].isna().any().any():
        raise ValueError("a country-year from 2000 has no EM-DAT flag")
    before = out.year < CERF_FROM
    cerf_cols = [c for c in out if c.endswith("_cerf") or c == "cerf_year"]
    if out.loc[~before, cerf_cols].isna().any().any():
        raise ValueError(f"a country-year from {CERF_FROM} has no CERF flag")
    for c in [c for c in out if c.startswith("flag_") or c.endswith("_year")]:
        out[c] = out[c].map({True: 1, False: 0})  # blank before CERF_FROM: not scored then
    provenance.write_table(
        out,
        f"{RESULTS_DIR}/country_years.csv",
        script=__file__,
        inputs={
            "country_year": "outputs/impact_eval/country_year.csv (score.py)",
            "rule": f"pooled within-country ranks at RP {RP}, as score.py",
        },
    )
    print(f"{out.iso3.nunique()} countries, {len(out)} country-years")
    return 0


if __name__ == "__main__":
    sys.exit(main())
