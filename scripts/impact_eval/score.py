"""Stage 4: country-year scores from the point flags, against EM-DAT and CERF.

Score (spec, "Scoring"): per country, year, model and return period, the share of complete
points whose annual maximum reaches their own Weibull level. Points marked incomplete by
pull.py are excluded and counted. Reducers other than the share can be added in `reduce`.

Impact: EM-DAT total affected summed over flood events by start year (2000 on; a covered year
with no event is 0, as year_ledger.py treats it) and CERF rapid-response flood US$ by year
(2006 on, stage 1). Reported apart, never summed.

Per country, model and RP:
  - rho: Spearman of the score against EM-DAT affected over 2000-2024, bootstrap 90% interval
    over years.
  - 2x2 against EM-DAT: model years = years whose score reaches the score's own Weibull level
    at the RP; impact years = years whose affected count reaches its Weibull level at the
    same RP (the year_ledger convention: both sides reduced to their top 1/RP of years).
    The spec's "score above a cut" is therefore a rank cut, not a fixed share; at RP 2 it
    flags about half the years on each side, so the RP 2 rows are close to uninformative
    by construction and RP 5 is the row to read.
  - 2x2 against CERF: impact years = any rapid-response flood allocation that year, 2006-2024.
  Hits, misses and false alarms per model, CSI, and the paired difference Google minus GloFAS
  with bootstrap intervals (`year_ledger._counts/_csi/_paired_row`, GloFAS in the incumbent
  slot).
Pooled rows rank score and impact within country first, then pool the country-years.

Sensitivity (`variant` column, pooled rows only), each changing one side of the impact record
and nothing else:
  - emdat_no_flash_coastal: EM-DAT without flash, coastal and glacial-lake floods, which a
    river-discharge model on rivers over 1,000 km2 is not expected to see. Events typed
    "Riverine flood" and "Flood (General)" are both kept: EM-DAT's typing changed around 2015,
    from most floods typed riverine to most typed general (emdat_subtypes_by_period.csv), so
    keeping only "Riverine flood" would empty the last decade rather than filter by hazard;
  - cerf_no_anticipatory: CERF years without the applications marked anticipatory, which were
    released on a forecast (most on a GloFAS trigger), not on an observed flood.

Outputs: outputs/impact_eval/{country_year.csv, impact_stats.csv, top_emdat_years.csv}, copied to
projects/ds-google-ai-climate-benchmarking/processed/impact_eval/summary/ on the blob;
impact_stats.csv, top_emdat_years.csv and emdat_subtypes_by_period.csv also to
results/impact_eval/, which the site reads.
country_year.csv holds EM-DAT counts for every country-year and stays out of the repository.
--from-blob first fetches the per-country files.

Usage:
    uv run scripts/impact_eval/score.py [--countries NPL SOM]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from common import (
    OUT,
    RESULTS_DIR,
    RPS,
    YEARS,
    check_points,
    kept_points,
    publish_table,
    require,
    sync_from_blob,
)
from ocha_stratus import emdat
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cerf
import provenance
from grrr_releases import weibull_threshold
from year_ledger import BOOT, _counts, _paired_row

import cache

EMDAT_FROM = 2000
RAW = "_amount"  # suffix of the column that keeps a value as it was before ranking
CERF_FROM = 2006
MODELS = ("google", "glofas")
NOT_RIVER = ("Flash flood", "Coastal flood", "Glacial lake outburst flood")
# variant -> (EM-DAT column, CERF column) scored in place of the main ones
VARIANTS = {
    "emdat_no_flash_coastal": ("emdat_affected_no_flash_coastal", "cerf_usd"),
    "cerf_no_anticipatory": ("emdat_affected", "cerf_usd_not_anticipatory"),
}


def load_points(isos: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    py, ag = [], []
    kept = kept_points()
    for iso in isos:
        f = require(OUT / "point_year" / f"{iso}.parquet", f"pull.py has not run for {iso}")
        py.append(pd.read_parquet(f))
        ag.append(pd.read_parquet(OUT / "agreement" / f"{iso}.parquet"))
        check_points(iso, py[-1].gauge_id, kept, "point_year")
        check_points(iso, ag[-1].gauge_id, kept, "agreement")
    return pd.concat(py, ignore_index=True), pd.concat(ag, ignore_index=True)


def reduce(py: pd.DataFrame, complete: pd.Series) -> pd.DataFrame:
    """Country-year score per model and RP: share of complete points flagged."""
    d = py[py.gauge_id.isin(complete[complete].index)]
    cols = {f"score_{m}_rp{rp}": (f"flag_{m}_rp{rp}", "mean") for m in MODELS for rp in RPS}
    g = d.groupby(["iso3", "year"]).agg(n_points=("gauge_id", "size"), **cols).reset_index()
    return g


def emdat_floods() -> pd.DataFrame:
    em = emdat.load_emdat_from_blob(iso3=None, include_historic=False, stage="dev")
    fl = em[em["Disaster Type"].astype(str).str.contains("Flood", case=False)].copy()
    fl["year"] = fl["Start Year"].astype(int)
    fl["subtype"] = fl["Disaster Subtype"].astype(str)
    known = {"Riverine flood", "Flood (General)", *NOT_RIVER}
    if not set(fl.subtype.unique()) <= known:
        raise ValueError(
            f"EM-DAT flood subtypes changed: {sorted(set(fl.subtype.unique()) - known)}"
        )
    return fl


def emdat_by_year(fl: pd.DataFrame) -> pd.DataFrame:
    """People affected by floods per country and start year: every flood event, and the
    events left after flash, coastal and glacial-lake floods are taken out, with event counts."""

    def by(d: pd.DataFrame, name: str) -> pd.DataFrame:
        return (
            d.groupby(["ISO", "year"])
            .agg(
                **{
                    name: ("Total Affected", lambda s: s.sum(min_count=1)),
                    name.replace("affected", "events"): ("DisNo.", "size"),
                }
            )
            .reset_index()
        )

    out = by(fl, "emdat_affected")
    out = out.merge(
        by(fl[~fl.subtype.isin(NOT_RIVER)], "emdat_affected_no_flash_coastal"),
        on=["ISO", "year"],
        how="left",
    )
    return out.rename(columns={"ISO": "iso3"})


def subtypes_by_period(fl: pd.DataFrame, isos: list[str]) -> pd.DataFrame:
    """Flood events and people affected by EM-DAT subtype and five-year period in the scored
    countries: the record of how the typing changed."""
    d = fl[fl.ISO.isin(isos) & fl.year.between(EMDAT_FROM, YEARS[1])].copy()
    d["period"] = (d.year // 5) * 5
    t = (
        d.groupby(["period", "subtype"])
        .agg(events=("DisNo.", "size"), affected=("Total Affected", "sum"))
        .reset_index()
    )
    t["period"] = t.period.astype(str) + "-" + (t.period + 4).astype(str)
    return t


def flag_years(s: pd.Series, rp: float) -> pd.Series:
    """Years whose value reaches the Weibull level at rp fitted on the series' own years."""
    v = s.dropna()
    if len(v) < 8:
        raise ValueError(f"only {len(v)} years to fit a level on")
    thr = weibull_threshold(v.values, rp)
    if np.isnan(thr):
        raise ValueError(f"rp {rp} exceeds the {len(v)}-year record")
    return (s >= thr) & s.notna()


def two_by_two(flag_g: np.ndarray, flag_f: np.ndarray, impact: np.ndarray, rng) -> dict:
    c = _counts(flag_f.astype(int), flag_g.astype(int), impact.astype(bool))
    n = len(impact)
    idx = rng.integers(0, n, size=(BOOT, n))
    reps = np.stack(
        [_counts(flag_f[i].astype(int), flag_g[i].astype(int), impact[i].astype(bool)) for i in idx]
    )
    row = _paired_row(c, reps)
    return {
        k.replace("incumbent", "glofas").replace("grrr_2026", "google"): v for k, v in row.items()
    }


def rho_boot(x: np.ndarray, y: np.ndarray, rng) -> tuple[float, float, float]:
    """Spearman with a bootstrap 90% interval over years; NaN when either side is constant
    (a country with no EM-DAT flood record in the window is such a case, and is reported
    through n_emdat_years_nonzero, not as a failure)."""
    if np.ptp(x) == 0 or np.ptp(y) == 0:
        return float("nan"), float("nan"), float("nan")
    r = spearmanr(x, y).statistic
    n = len(x)
    reps = []
    for _ in range(BOOT):
        i = rng.integers(0, n, n)
        if np.ptp(x[i]) > 0 and np.ptp(y[i]) > 0:
            reps.append(spearmanr(x[i], y[i]).statistic)
    if len(reps) < BOOT // 2:
        return float(r), float("nan"), float("nan")
    return float(r), float(np.nanpercentile(reps, 5)), float(np.nanpercentile(reps, 95))


def stats_for(
    d: pd.DataFrame, label: str, rng, emdat_col: str = "emdat_affected", cerf_col: str = "cerf_usd"
) -> list[dict]:
    rows = []
    # In the pooled rows the EM-DAT column holds within-country ranks, and a rank is never zero:
    # the amount behind it says whether anything was recorded that year.
    amount = d[emdat_col + RAW] if emdat_col + RAW in d else d[emdat_col]
    d = d.assign(emdat_affected=d[emdat_col], cerf_usd=d[cerf_col], emdat_amount=amount)
    em = d[(d.year >= EMDAT_FROM)].copy()
    ce = d[(d.year >= CERF_FROM)].copy()
    for rp in RPS:
        sg, sf = f"score_google_rp{rp}", f"score_glofas_rp{rp}"
        r = {
            "unit": label,
            "rp": rp,
            "n_years_emdat": len(em),
            "n_emdat_years_nonzero": int((em.emdat_amount > 0).sum()),
            "n_years_cerf": len(ce),
            "n_cerf_allocation_years": int((ce.cerf_usd > 0).sum()),
        }
        for m in MODELS:
            rho, lo, hi = rho_boot(em[f"score_{m}_rp{rp}"].values, em.emdat_affected.values, rng)
            r[f"rho_emdat_{m}"], r[f"rho_emdat_{m}_lo"], r[f"rho_emdat_{m}_hi"] = rho, lo, hi
        fg, ff = flag_years(em[sg], rp).values, flag_years(em[sf], rp).values
        imp = flag_years(em.emdat_affected, rp).values & (em.emdat_amount > 0).values
        rows.append({**r, "measure": "emdat_top_years", **two_by_two(fg, ff, imp, rng)})
        fg, ff = flag_years(ce[sg], rp).values, flag_years(ce[sf], rp).values
        rows.append(
            {
                **r,
                "measure": "cerf_allocation_year",
                **two_by_two(fg, ff, (ce.cerf_usd > 0).values, rng),
            }
        )
    return rows


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--countries", nargs="*")
    p.add_argument(
        "--from-blob",
        action="store_true",
        help="fetch the per-country files from the project blob prefix first",
    )
    a = p.parse_args()
    co = pd.read_csv(require(OUT / "countries.csv", "run countries.py"))
    isos = a.countries or sorted(co.iso3)
    # a country with no kept point has nothing to pull and nothing to score: that is a fact
    # about its rivers, reported as such; a country with kept points and no pulled file is an error
    ps = pd.read_csv(require(OUT / "points_summary.csv", "run points.py")).set_index("iso3")
    no_points = sorted(i for i in isos if i in ps.index and ps.kept[i] == 0)
    if no_points:
        print(f"no river of the minimum size, so no points and no score: {no_points}")
    isos = [i for i in isos if i not in no_points]
    if a.from_blob:
        sync_from_blob("point_year", isos)
        sync_from_blob("agreement", isos)
    have = [i for i in isos if (OUT / "point_year" / f"{i}.parquet").exists()]
    missing = sorted(set(isos) - set(have))
    if missing:
        raise FileNotFoundError(
            f"pull.py has not run for {missing}, which have kept points; run it, or pass --from-blob"
        )
    py, ag = load_points(have)
    complete = ag.set_index("gauge_id").complete
    print(f"{len(ag):,} points, {int((~complete).sum()):,} incomplete and excluded")

    none_complete = sorted(set(have) - set(ag[ag.complete].iso3))
    if none_complete:
        print(
            f"no complete point, excluded from scoring (all series NaN or short): {none_complete}"
        )
        have = [i for i in have if i not in none_complete]
    cy = reduce(py, complete)
    grid = pd.MultiIndex.from_product(
        [have, range(YEARS[0], YEARS[1] + 1)], names=["iso3", "year"]
    ).to_frame(index=False)
    cy = grid.merge(cy, on=["iso3", "year"], how="left")
    if cy.n_points.isna().any():
        bad = cy[cy.n_points.isna()][["iso3", "year"]].drop_duplicates("iso3").iso3.tolist()
        raise ValueError(
            f"country-years without points although the country has complete points: {bad}; pull output is inconsistent"
        )
    floods = emdat_floods()
    em = emdat_by_year(floods)
    cy = cy.merge(em, on=["iso3", "year"], how="left")
    em_cols = [c for c in em.columns if c.startswith("emdat_")]
    cy.loc[cy.year >= EMDAT_FROM, em_cols] = cy.loc[cy.year >= EMDAT_FROM, em_cols].fillna(0)
    ce = pd.read_csv(require(OUT / "cerf_country_year.csv", "run countries.py")).rename(
        columns={
            "usd": "cerf_usd",
            "applications": "cerf_applications",
            "usd_not_anticipatory": "cerf_usd_not_anticipatory",
            "applications_not_anticipatory": "cerf_applications_not_anticipatory",
        }
    )
    cy = cy.merge(ce, on=["iso3", "year"], how="left")
    ce_cols = [c for c in ce.columns if c.startswith("cerf_")]
    cy.loc[cy.year >= CERF_FROM, ce_cols] = cy.loc[cy.year >= CERF_FROM, ce_cols].fillna(0)
    publish_table(cy, "country_year.csv")

    rng = np.random.default_rng(0)
    rows = []
    for iso, d in cy.groupby("iso3"):
        rows += stats_for(d, iso, rng)
    # pooled: within-country ranks, then every country-year together
    ranked = [c for c in cy.columns if c.startswith("score_")] + [
        c for c in em_cols if "affected" in c
    ]
    pooled = cy[cy.year >= EMDAT_FROM].copy()
    for c in ranked:
        pooled[c + RAW] = pooled[c]
        pooled[c] = pooled.groupby("iso3")[c].rank(pct=True)
    rows += stats_for(pooled, "pooled_within_country_ranks", rng)
    st = pd.DataFrame(rows)
    st.insert(0, "variant", "main")
    # the sensitivity variants, pooled rows only, on their own random stream so the main rows
    # are the same numbers whether or not a variant is added
    vrows = []
    for i, (name, (ecol, ccol)) in enumerate(VARIANTS.items(), start=1):
        vr = stats_for(pooled, "pooled_within_country_ranks", np.random.default_rng(i), ecol, ccol)
        keep = "cerf_allocation_year" if name.startswith("cerf") else "emdat_top_years"
        vrows += [{"variant": name, **r} for r in vr if r["measure"] == keep]
    st = pd.concat([st, pd.DataFrame(vrows)], ignore_index=True)
    publish_table(st, "impact_stats.csv")
    inputs = {
        "point_year": "projects/ds-google-ai-climate-benchmarking/processed/impact_eval/point_year/ (pull.py)",
        "emdat_snapshot": cache.emdat_vintage(),
        "cerf_feed": cerf.FEED_DATE,
        "years": f"{YEARS[0]}-{YEARS[1]}",
        "emdat_from": EMDAT_FROM,
        "cerf_from": CERF_FROM,
        "return_periods": list(RPS),
        "bootstrap": f"{BOOT} resamples of years, seed 0 (variants: seeds 1 to {len(VARIANTS)})",
        "countries_scored": len(have),
    }
    provenance.write_table(st, f"{RESULTS_DIR}/impact_stats.csv", script=__file__, inputs=inputs)

    top = []
    for iso, d in cy[cy.year >= EMDAT_FROM].groupby("iso3"):
        t = d.nlargest(5, "emdat_affected")[
            ["iso3", "year", "emdat_affected", "cerf_usd"]
            + [f"score_{m}_rp{rp}" for rp in (2, 5) for m in MODELS]
        ]
        top.append(t)
    top = pd.concat(top)
    publish_table(top, "top_emdat_years.csv")
    provenance.write_table(
        top, f"{RESULTS_DIR}/top_emdat_years.csv", script=__file__, inputs=inputs
    )
    provenance.write_table(
        subtypes_by_period(floods, have),
        f"{RESULTS_DIR}/emdat_subtypes_by_period.csv",
        script=__file__,
        inputs={
            "emdat_snapshot": inputs["emdat_snapshot"],
            "countries_scored": len(have),
            "years": f"{EMDAT_FROM}-{YEARS[1]}",
        },
    )

    show = st[st.measure == "cerf_allocation_year"][
        [
            "unit",
            "rp",
            "rho_emdat_google",
            "rho_emdat_glofas",
            "n_impact_years",
            "hits_google",
            "hits_glofas",
            "fa_google",
            "fa_glofas",
            "csi_google",
            "csi_glofas",
        ]
    ]
    print(show.to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
