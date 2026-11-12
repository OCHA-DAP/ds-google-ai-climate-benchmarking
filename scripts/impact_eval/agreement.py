"""Stage 5: how far the two models agree, by country and by river size.

From pull.py's per-point agreement tables: medians of the daily Spearman (after the stamp
shift), the annual-maximum Spearman, the level ratio Google/GloFAS and the flag kappa at each
RP; pooled both / Google-only / GloFAS-only year counts at each RP; and the share of points
whose levels agree within a factor 1.5; and the share of points whose daily Spearman is under
0.3, the one match diagnostic independent of the area rule (a same-river pair on a large
river should correlate whatever the models' skill), reported and never filtered on. Rows per country, per upstream-area class
(1,000-5,000, 5,000-50,000, over 50,000 km2) and overall. Incomplete points are excluded.

Outputs: outputs/impact_eval/{agreement_points.parquet, agreement_summary.csv}, copied to
projects/ds-google-ai-climate-benchmarking/processed/impact_eval/summary/ on the blob.

Usage:
    uv run scripts/impact_eval/agreement.py [--countries NPL SOM]
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import OUT, RPS, publish_table, require, sync_from_blob

CLASSES = [1000, 5000, 50000, np.inf]
LABELS = ["1k-5k", "5k-50k", ">50k"]


def summarise(d: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    agg = {
        "n_points": ("gauge_id", "size"),
        "rho_daily_median": ("rho_daily", "median"),
        "rho_daily_q25": ("rho_daily", lambda s: s.quantile(0.25)),
        "rho_amax_median": ("rho_amax", "median"),
        "rho_amax_q25": ("rho_amax", lambda s: s.quantile(0.25)),
        "share_rho_daily_lt_0.3": ("rho_daily", lambda s: float((s < 0.3).mean())),
    }
    for rp in RPS:
        agg[f"ratio_rp{rp}_median"] = (f"ratio_rp{rp}", "median")
        agg[f"ratio_rp{rp}_within_1.5"] = (f"ratio_rp{rp}", lambda s: float((np.abs(np.log(s)) < np.log(1.5)).mean()))
        agg[f"kappa_rp{rp}_median"] = (f"kappa_rp{rp}", "median")
        for c in ("both", "google_only", "glofas_only"):
            agg[f"{c}_rp{rp}"] = (f"{c}_rp{rp}", "sum")
    return d.groupby(keys, observed=True).agg(**agg).reset_index()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--countries", nargs="*")
    p.add_argument("--from-blob", action="store_true", help="fetch the per-country files from the project blob prefix first")
    a = p.parse_args()
    isos = a.countries or sorted(pd.read_csv(require(OUT / "countries.csv", "run countries.py")).iso3)
    if a.from_blob:
        sync_from_blob("agreement", isos)
    files = [OUT / "agreement" / f"{i}.parquet" for i in isos if (OUT / "agreement" / f"{i}.parquet").exists()]
    if not files:
        raise FileNotFoundError("no agreement files: run pull.py first")
    ag = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    publish_table(ag, "agreement_points.parquet")
    d = ag[ag.complete].copy()
    d["size_class"] = pd.cut(d.uparea_glofas_km2, CLASSES, labels=LABELS)
    d["all"] = "all"
    out = pd.concat(
        [
            summarise(d, ["all"]).rename(columns={"all": "unit"}).assign(size_class="all"),
            summarise(d, ["size_class"]).assign(unit="all"),
            summarise(d, ["iso3"]).rename(columns={"iso3": "unit"}).assign(size_class="all"),
            summarise(d, ["iso3", "size_class"]).rename(columns={"iso3": "unit"}),
        ],
        ignore_index=True,
    )
    publish_table(out, "agreement_summary.csv")
    cols = ["unit", "size_class", "n_points", "rho_daily_median", "share_rho_daily_lt_0.3", "rho_amax_median", "ratio_rp5_median", "ratio_rp5_within_1.5", "kappa_rp5_median", "both_rp5", "google_only_rp5", "glofas_only_rp5"]
    print(out[out.unit.isin(["all"] + isos) & (out.size_class != "all") | (out.unit == "all")][cols].to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
