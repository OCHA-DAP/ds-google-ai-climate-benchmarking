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

Outputs: outputs/impact_eval/{country_year.csv, impact_stats.csv, top_emdat_years.csv}, copied to
projects/ds-google-ai-climate-benchmarking/processed/impact_eval/summary/ on the blob. --from-blob first fetches the per-country files.

Usage:
    uv run scripts/impact_eval/score.py [--countries NPL SOM]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from ocha_stratus import emdat
from scipy.stats import spearmanr

from common import OUT, RPS, YEARS, publish_table, require, sync_from_blob

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from grrr_releases import weibull_threshold  # noqa: E402
from year_ledger import BOOT, _counts, _paired_row  # noqa: E402

EMDAT_FROM = 2000
CERF_FROM = 2006
MODELS = ("google", "glofas")


def load_points(isos: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    py, ag = [], []
    for iso in isos:
        f = require(OUT / "point_year" / f"{iso}.parquet", f"pull.py has not run for {iso}")
        py.append(pd.read_parquet(f))
        ag.append(pd.read_parquet(OUT / "agreement" / f"{iso}.parquet"))
    return pd.concat(py, ignore_index=True), pd.concat(ag, ignore_index=True)


def reduce(py: pd.DataFrame, complete: pd.Series) -> pd.DataFrame:
    """Country-year score per model and RP: share of complete points flagged."""
    d = py[py.gauge_id.isin(complete[complete].index)]
    cols = {f"score_{m}_rp{rp}": (f"flag_{m}_rp{rp}", "mean") for m in MODELS for rp in RPS}
    g = d.groupby(["iso3", "year"]).agg(n_points=("gauge_id", "size"), **cols).reset_index()
    return g


def emdat_by_year() -> pd.DataFrame:
    em = emdat.load_emdat_from_blob(iso3=None, include_historic=False, stage="dev")
    fl = em[em["Disaster Type"].astype(str).str.contains("Flood", case=False)].copy()
    fl["year"] = fl["Start Year"].astype(int)
    out = (
        fl.groupby(["ISO", "year"])
        .agg(emdat_affected=("Total Affected", lambda s: s.sum(min_count=1)), emdat_events=("DisNo.", "size"))
        .reset_index()
        .rename(columns={"ISO": "iso3"})
    )
    return out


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
    reps = np.stack([_counts(flag_f[i].astype(int), flag_g[i].astype(int), impact[i].astype(bool)) for i in idx])
    row = _paired_row(c, reps)
    return {k.replace("incumbent", "glofas").replace("grrr_2026", "google"): v for k, v in row.items()}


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


def stats_for(d: pd.DataFrame, label: str, rng) -> list[dict]:
    rows = []
    em = d[(d.year >= EMDAT_FROM)].copy()
    ce = d[(d.year >= CERF_FROM)].copy()
    for rp in RPS:
        sg, sf = f"score_google_rp{rp}", f"score_glofas_rp{rp}"
        r = {
            "unit": label,
            "rp": rp,
            "n_years_emdat": len(em),
            "n_emdat_years_nonzero": int((em.emdat_affected > 0).sum()),
            "n_years_cerf": len(ce),
            "n_cerf_allocation_years": int((ce.cerf_usd > 0).sum()),
        }
        for m in MODELS:
            rho, lo, hi = rho_boot(em[f"score_{m}_rp{rp}"].values, em.emdat_affected.values, rng)
            r[f"rho_emdat_{m}"], r[f"rho_emdat_{m}_lo"], r[f"rho_emdat_{m}_hi"] = rho, lo, hi
        fg, ff = flag_years(em[sg], rp).values, flag_years(em[sf], rp).values
        imp = flag_years(em.emdat_affected, rp).values
        rows.append({**r, "measure": "emdat_top_years", **two_by_two(fg, ff, imp, rng)})
        fg, ff = flag_years(ce[sg], rp).values, flag_years(ce[sf], rp).values
        rows.append({**r, "measure": "cerf_allocation_year", **two_by_two(fg, ff, (ce.cerf_usd > 0).values, rng)})
    return rows


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--countries", nargs="*")
    p.add_argument("--from-blob", action="store_true", help="fetch the per-country files from the project blob prefix first")
    a = p.parse_args()
    co = pd.read_csv(require(OUT / "countries.csv", "run countries.py"))
    isos = a.countries or sorted(co.iso3)
    if a.from_blob:
        sync_from_blob("point_year", isos)
        sync_from_blob("agreement", isos)
    have = [i for i in isos if (OUT / "point_year" / f"{i}.parquet").exists()]
    missing = sorted(set(isos) - set(have))
    if missing:
        if a.countries:
            raise FileNotFoundError(f"pull.py has not run for {missing}")
        print(f"not pulled yet, scored without: {missing}")
    py, ag = load_points(have)
    complete = ag.set_index("gauge_id").complete
    print(f"{len(ag):,} points, {int((~complete).sum()):,} incomplete and excluded")

    none_complete = sorted(set(have) - set(ag[ag.complete].iso3))
    if none_complete:
        print(f"no complete point, excluded from scoring (all series NaN or short): {none_complete}")
        have = [i for i in have if i not in none_complete]
    cy = reduce(py, complete)
    grid = pd.MultiIndex.from_product([have, range(YEARS[0], YEARS[1] + 1)], names=["iso3", "year"]).to_frame(index=False)
    cy = grid.merge(cy, on=["iso3", "year"], how="left")
    if cy.n_points.isna().any():
        bad = cy[cy.n_points.isna()][["iso3", "year"]].drop_duplicates("iso3").iso3.tolist()
        raise ValueError(f"country-years without points although the country has complete points: {bad}; pull output is inconsistent")
    em = emdat_by_year()
    cy = cy.merge(em, on=["iso3", "year"], how="left")
    cy.loc[cy.year >= EMDAT_FROM, ["emdat_affected", "emdat_events"]] = cy.loc[cy.year >= EMDAT_FROM, ["emdat_affected", "emdat_events"]].fillna(0)
    ce = pd.read_csv(OUT / "cerf_country_year.csv").rename(columns={"usd": "cerf_usd", "applications": "cerf_applications"})
    cy = cy.merge(ce, on=["iso3", "year"], how="left")
    cy.loc[cy.year >= CERF_FROM, ["cerf_usd", "cerf_applications"]] = cy.loc[cy.year >= CERF_FROM, ["cerf_usd", "cerf_applications"]].fillna(0)
    publish_table(cy, "country_year.csv")

    rng = np.random.default_rng(0)
    rows = []
    for iso, d in cy.groupby("iso3"):
        rows += stats_for(d, iso, rng)
    # pooled: within-country ranks, then every country-year together
    pooled = cy[cy.year >= EMDAT_FROM].copy()
    for c in [c for c in pooled.columns if c.startswith("score_")] + ["emdat_affected"]:
        pooled[c] = pooled.groupby("iso3")[c].rank(pct=True)
    pooled = pooled.merge(cy[["iso3", "year", "cerf_usd"]].rename(columns={"cerf_usd": "cerf_raw"}), on=["iso3", "year"])
    pooled["cerf_usd"] = pooled.cerf_raw
    rows += stats_for(pooled, "pooled_within_country_ranks", rng)
    st = pd.DataFrame(rows)
    publish_table(st, "impact_stats.csv")

    top = []
    for iso, d in cy[cy.year >= EMDAT_FROM].groupby("iso3"):
        t = d.nlargest(5, "emdat_affected")[["iso3", "year", "emdat_affected", "cerf_usd"] + [f"score_{m}_rp{rp}" for rp in (2, 5) for m in MODELS]]
        top.append(t)
    publish_table(pd.concat(top), "top_emdat_years.csv")

    show = st[st.measure == "cerf_allocation_year"][["unit", "rp", "rho_emdat_google", "rho_emdat_glofas", "n_impact_years", "hits_google", "hits_glofas", "fa_google", "fa_glofas", "csi_google", "csi_glofas"]]
    print(show.to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
