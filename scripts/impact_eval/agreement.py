"""Stage 5: how far the two models agree, by country and by river size.

From pull.py's per-point agreement tables: medians of the daily Spearman (after the stamp
shift), the annual-maximum Spearman, the level ratio Google/GloFAS and the flag kappa at each
RP; pooled both / Google-only / GloFAS-only year counts at each RP; and the share of points
whose levels agree within a factor 1.5; and the share of points whose daily Spearman is under
0.3, the one match diagnostic independent of the area rule (a same-river pair on a large
river should correlate whatever the models' skill), reported and never filtered on. Rows per country, per upstream-area class
(1,000-5,000, 5,000-50,000, over 50,000 km2) and overall. Incomplete points are excluded.

Outputs: outputs/impact_eval/{agreement_points.parquet, agreement_summary.csv}, copied to
projects/ds-google-ai-climate-benchmarking/processed/impact_eval/summary/ on the blob; the
summary and the two binned distributions the site draws (daily correlation and the ratio of
5-year levels, by river size) to results/impact_eval/.

Usage:
    uv run scripts/impact_eval/agreement.py [--countries NPL SOM]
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
    check_points,
    kept_points,
    publish_table,
    require,
    sync_from_blob,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import provenance

CLASSES = [1000, 5000, 50000, np.inf]
LABELS = ["1k-5k", "5k-50k", ">50k"]
BINS = 48
LOW_RHO = 0.3  # under this the two daily series barely move together
DRY_M3S = 0.1  # a mean flow under this is a channel that is dry most of the time
HISTS = {  # metric: (column, lower edge, upper edge, on a log axis)
    "rho_daily": ("rho_daily", -0.2, 1.0, False),
    "ratio_rp5": ("ratio_rp5", 0.1, 10.0, True),
}


def low_agreement(d: pd.DataFrame) -> pd.DataFrame:
    """Where the points are whose daily series barely correlate (under LOW_RHO), and how many
    of them are channels with a mean flow under DRY_M3S in each model. A low correlation on a
    flowing river points to a mismatched pair; on a dry channel it says little either way."""

    def count(g: pd.DataFrame) -> dict:
        low = g[g.rho_daily < LOW_RHO]
        return {
            "n_points": len(g),
            "n_low": len(low),
            "n_low_dry_glofas": int((low.mean_glofas < DRY_M3S).sum()),
            "n_low_dry_google": int((low.mean_google < DRY_M3S).sum()),
            "n_low_dry_both": int(
                ((low.mean_glofas < DRY_M3S) & (low.mean_google < DRY_M3S)).sum()
            ),
            "n_low_dry_either": int(
                ((low.mean_glofas < DRY_M3S) | (low.mean_google < DRY_M3S)).sum()
            ),
        }

    rows = [{"unit": "all", "size_class": "all", **count(d)}]
    rows += [{"unit": "all", "size_class": c, **count(d[d.size_class == c])} for c in LABELS]
    rows += [{"unit": iso, "size_class": "all", **count(g)} for iso, g in d.groupby("iso3")]
    return pd.DataFrame(rows)


def histograms(d: pd.DataFrame) -> pd.DataFrame:
    """Counts per bin and river-size class for the two distributions the site draws. Values
    outside the axis are counted in `outside` so the bars and the point count can be reconciled."""
    rows = []
    for metric, (col, lo, hi, log) in HISTS.items():
        edges = np.linspace(np.log(lo) if log else lo, np.log(hi) if log else hi, BINS + 1)
        for cls in LABELS:
            v = d.loc[d.size_class == cls, col].dropna().values
            v = v[v > 0] if log else v
            x = np.log(v) if log else v
            counts, _ = np.histogram(x, bins=edges)
            for i, c in enumerate(counts):
                rows.append(
                    {
                        "metric": metric,
                        "size_class": cls,
                        "bin": i,
                        "lower": float(np.exp(edges[i]) if log else edges[i]),
                        "upper": float(np.exp(edges[i + 1]) if log else edges[i + 1]),
                        "count": int(c),
                        "n_points": len(x),
                        "outside": len(x) - int(counts.sum()),
                    }
                )
    return pd.DataFrame(rows)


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
        agg[f"ratio_rp{rp}_within_1.5"] = (
            f"ratio_rp{rp}",
            lambda s: float((np.abs(np.log(s)) < np.log(1.5)).mean()),
        )
        agg[f"kappa_rp{rp}_median"] = (f"kappa_rp{rp}", "median")
        for c in ("both", "google_only", "glofas_only"):
            agg[f"{c}_rp{rp}"] = (f"{c}_rp{rp}", "sum")
    return d.groupby(keys, observed=True).agg(**agg).reset_index()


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
    isos = a.countries or sorted(
        pd.read_csv(require(OUT / "countries.csv", "run countries.py")).iso3
    )
    if a.from_blob:
        sync_from_blob("agreement", isos)
    files = [
        OUT / "agreement" / f"{i}.parquet"
        for i in isos
        if (OUT / "agreement" / f"{i}.parquet").exists()
    ]
    if not files:
        raise FileNotFoundError("no agreement files: run pull.py first")
    kept = kept_points()
    parts = [pd.read_parquet(f) for f in files]
    for f, part in zip(files, parts, strict=True):
        check_points(f.stem, part.gauge_id, kept, "agreement")
    ag = pd.concat(parts, ignore_index=True)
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
    inputs = {
        "agreement": "projects/ds-google-ai-climate-benchmarking/processed/impact_eval/agreement/ (pull.py)",
        "countries": len(files),
        "size_classes_km2": [1000, 5000, 50000],
    }
    provenance.write_table(
        out, f"{RESULTS_DIR}/agreement_summary.csv", script=__file__, inputs=inputs
    )
    provenance.write_table(
        histograms(d),
        f"{RESULTS_DIR}/agreement_hist.csv",
        script=__file__,
        inputs={**inputs, "bins": BINS},
    )
    provenance.write_table(
        low_agreement(d),
        f"{RESULTS_DIR}/low_agreement.csv",
        script=__file__,
        inputs={**inputs, "low_rho": LOW_RHO, "dry_m3s": DRY_M3S},
    )
    cols = [
        "unit",
        "size_class",
        "n_points",
        "rho_daily_median",
        "share_rho_daily_lt_0.3",
        "rho_amax_median",
        "ratio_rp5_median",
        "ratio_rp5_within_1.5",
        "kappa_rp5_median",
        "both_rp5",
        "google_only_rp5",
        "glofas_only_rp5",
    ]
    print(
        out[out.unit.isin(["all"] + isos) & (out.size_class != "all") | (out.unit == "all")][
            cols
        ].to_string(index=False, float_format=lambda v: f"{v:.2f}")
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
