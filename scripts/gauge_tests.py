"""The gauge tests as one table: GRRR 2026 against the model each framework runs on, per station.

The rescore scripts re-run each framework's own evaluation with the model it runs on and with
GRRR 2026. Those tests differ in unit (RP3 episodes, danger-level crossings, severe floods,
4-yr peak years), but each reduces to the same numbers:

- rho: rank correlation with the observed record, where the test reports one (Somalia daily rho
  against the river's reference gauge, mean of Gu and Deyr; Nigeria and Chad annual-peak rho
  against the observed discharge or level)
- hits of n_obs: observed events caught
- fa: false alarms, model events that match no observed event
- csi: hits / (hits + misses + fa)

Thresholds are on the same convention for both models of a pair: each at the quantile of its
own reanalysis where the incumbent has no published level (Somalia, Bangladesh, Chad, Nigeria),
each at its provider's published level in Nepal (GloFAS at the Copernicus dashboard value the
framework uses, GRRR at the release's table). Nepal is scored at the 2025 trigger's RP5 at
Chatara.

Somalia's adopted mechanism gives each rainy season's windows one model
(reference/frameworks.toml: Google in Gu, GloFAS v5 in Deyr), so its incumbent is that pair:
an episode is judged against the model of the season it starts in (the earlier Google model,
GRRR 2023, for Gu; GloFAS v5 for Deyr), and the correlation is the mean of the Gu value on
the Gu model and the Deyr value on the Deyr model. GRRR 2026 is scored the same way with
itself in both seasons.

Nigeria's rows are the benchmark's own test against GRDC discharge, with the 2023 bucket (the
model the framework was designed on) as the incumbent; the framework itself was evaluated
against FloodScan, which is not re-run here (the Nigeria spoke re-ran it on the new model).
Niger's trigger is the gauge itself, so it has no model row.

Each station is scored on the basin results/stations/stations.csv uses (`basin_role` =
"used"). Where another basin is recorded for the station (the Nepal spoke's for Chatara, the
notebook's for the Nigerian stations) the same test on that basin is a second row with
`basin_role` = "recorded", so the effect of the basin choice can be read off.

No pooled row: the event units differ across frameworks, so their counts do not add.

Reads results/rescore/*.csv and writes results/rescore/gauge_tests.csv; a missing input raises.

    uv run scripts/gauge_tests.py
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import provenance
from paths import REFERENCE, RESULTS

INCUMBENT = {
    "Somalia": "GRRR 2023 in Gu, GloFAS v5 in Deyr",
    "Nigeria": "GRRR 2023",
    "Nepal 2025": "GloFAS v4",
    "Chad 2025": "GloFAS v4",
    "Bangladesh 2025": "GloFAS v4",
}
TEST = {
    "Somalia": "RP3 episodes at each SWALIM gauge, 2002 to 2023, by the season they start in",
    "Nigeria": "3-yr peak years at each GRDC station (the benchmark's test, not the framework's)",
    "Nepal 2025": "DHM danger-level crossings at Chatara, model at RP5",
    "Chad 2025": "4-yr peak years at N'Djamena, 2003 to 2022",
    "Bangladesh 2025": "FFWC severe floods at Bahadurabad, model at RP5",
}


def _csv(name: str) -> pd.DataFrame:
    path = RESULTS / "rescore" / name
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: run the rescore script that writes it")
    return pd.read_csv(path)


def _int(x: float, what: str) -> int:
    if abs(x - round(x)) > 1e-6:
        raise ValueError(f"{what} = {x} is not a whole count")
    return round(x)


def _csi(h: int, n: int, fa: int) -> float | None:
    return h / (n + fa) if (n + fa) else None


def _row(
    fw,
    station,
    n,
    h_inc,
    fa_inc,
    h26,
    fa26,
    rho_inc=None,
    rho26=None,
    role="used",
    hybas="",
    label="",
) -> dict:
    return {
        "framework": fw,
        "station": station,
        "basin_role": role,
        "basin_label": label,
        "hybas": hybas,
        "incumbent": INCUMBENT[fw],
        "test": TEST[fw],
        "n_obs": n,
        "hits_incumbent": h_inc,
        "fa_incumbent": fa_inc,
        "hits_grrr_2026": h26,
        "fa_grrr_2026": fa26,
        "rho_incumbent": rho_inc,
        "rho_grrr_2026": rho26,
        "csi_incumbent": _csi(h_inc, n, fa_inc),
        "csi_grrr_2026": _csi(h26, n, fa26),
    }


SOM_MODEL_TABLE = {"google": "som_2023.csv", "glofas_v5": "som_glofas_v5.csv"}


def somalia() -> list[dict]:
    ref = tomllib.loads((REFERENCE / "frameworks.toml").read_text())["som"]
    season_model = {s: ref[f"{s}_model"]["value"] for s in ("gu", "deyr")}
    unknown = set(season_model.values()) - set(SOM_MODEL_TABLE)
    if unknown:
        raise ValueError(
            f"reference/frameworks.toml names Somalia season model(s) {sorted(unknown)}; "
            f"this script has a rescore table for {sorted(SOM_MODEL_TABLE)}"
        )
    g26 = _csv("som_2026.csv")
    inc = {s: _csv(SOM_MODEL_TABLE[m]) for s, m in season_model.items()}

    def episodes(d: pd.DataFrame, st: str, season: str) -> pd.Series:
        r = d[
            (d.block == "episodes_by_season")
            & (d.model_rp == 3)
            & (d.rp_convention == "derived")
            & (d.station == st)
            & (d.season == season)
        ]
        if len(r) != 1:
            raise ValueError(f"Somalia {st} {season}: expected one RP3 episode row, found {len(r)}")
        return r.iloc[0]

    def rho(d: pd.DataFrame, st: str, season: str) -> float:
        r = d[(d.block == "correlation") & (d.station == st) & (d.season == season)]
        if len(r) != 1:
            raise ValueError(f"Somalia {st} {season}: expected one correlation row, found {len(r)}")
        return float(r.iloc[0].daily_rho_ref)

    out = []
    for st in ["dollow", "luuq", "bardheere", "bualle", "belet_weyne", "bulo_burti", "jowhar"]:
        n = h_inc = fa_inc = h26 = fa26 = 0
        for season in season_model:
            a, b = episodes(g26, st, season), episodes(inc[season], st, season)
            if a.obs_episodes != b.obs_episodes:
                raise ValueError(f"Somalia {st} {season}: observed episodes differ between runs")
            n += _int(a.obs_episodes, f"{st} {season} obs")
            h_inc += _int(b.hits, f"{st} {season} incumbent hits")
            fa_inc += _int(b.false_alarms, f"{st} {season} incumbent FA")
            h26 += _int(a.hits, f"{st} {season} 2026 hits")
            fa26 += _int(a.false_alarms, f"{st} {season} 2026 FA")
        out.append(
            _row(
                "Somalia",
                st.replace("_", " ").title(),
                n,
                h_inc,
                fa_inc,
                h26,
                fa26,
                sum(rho(inc[s], st, s) for s in season_model) / len(season_model),
                sum(rho(g26, st, s) for s in season_model) / len(season_model),
            )
        )
    return out


def nigeria() -> list[dict]:
    keys = ["station", "hybas", "basin_role", "basin_label"]
    a, b = _csv("nga_2023.csv"), _csv("nga_2026.csv")
    m = a.merge(b, on=keys, suffixes=("_23", "_26"), validate="1:1")
    if len(m) != len(a) or len(m) != len(b):
        raise ValueError("nga_2023.csv and nga_2026.csv list different stations or basins")
    out = []
    for r in m[m.excluded_26.isna() & m.excluded_23.isna()].itertuples():
        n = _int(r.hits_3yr_26 + r.misses_3yr_26, f"{r.station} obs years")
        if n != _int(r.hits_3yr_23 + r.misses_3yr_23, f"{r.station} obs years 2023"):
            raise ValueError(f"Nigeria {r.station}: observed 3-yr years differ between releases")
        out.append(
            _row(
                "Nigeria",
                r.station,
                n,
                _int(r.hits_3yr_23, "hits"),
                _int(r.false_alarms_3yr_23, "fa"),
                _int(r.hits_3yr_26, "hits"),
                _int(r.false_alarms_3yr_26, "fa"),
                float(r.peak_rho_23),
                float(r.peak_rho_26),
                role=r.basin_role,
                hybas=r.hybas,
                label=r.basin_label,
            )
        )
    return out


def nepal() -> list[dict]:
    d = _csv("npl_2026.csv")
    d = d[(d.station == "Chatara") & (d.rp == 5)]
    v = d[(d.source == "GloFAS v4") & (d.rp_convention == "dashboard")].iloc[0]
    out = []
    for g in d[(d.source == "GRRR") & (d.rp_convention == "shipped")].itertuples():
        out.append(
            _row(
                "Nepal 2025",
                "Chatara",
                int(g.n_reference),
                int(v.n_matched),
                int(v.false_alarms),
                int(g.n_matched),
                int(g.false_alarms),
                role=g.basin_role,
                hybas=g.hybas,
                label=g.basin_label,
            )
        )
    return out


def chad() -> list[dict]:
    d = _csv("tcd_2026.csv").set_index("model")
    g, v = d.loc["GRRR 2026"], d.loc["GloFAS v4 reanalysis"]
    n_fa = lambda s: 0 if s == "none" else len(str(s).split(","))
    n = len(g.obs_years_over.split(","))
    return [
        _row(
            "Chad 2025",
            "N'Djamena",
            n,
            int(v.hits),
            n_fa(v.false_positives),
            int(g.hits),
            n_fa(g.false_positives),
            float(v.peak_rho),
            float(g.peak_rho),
            hybas=g.hybas,
        )
    ]


def bangladesh() -> list[dict]:
    d = _csv("bgd_2026.csv")
    g = d[(d.release == "2026") & (d.rp_convention == "quantile_full")].iloc[0]
    v = d[d.release == "glofas_v4"].iloc[0]
    return [
        _row(
            "Bangladesh 2025",
            "Bahadurabad",
            int(g.n_reference),
            int(v.n_matched),
            int(v.false_alarms),
            int(g.n_matched),
            int(g.false_alarms),
            hybas=g.hybas,
        )
    ]


def main() -> int:
    df = pd.DataFrame(nigeria() + somalia() + nepal() + chad() + bangladesh())
    d = df.csi_grrr_2026 - df.csi_incumbent
    df["csi_direction"] = d.map(
        lambda v: "higher" if v > 1e-9 else ("lower" if v < -1e-9 else "same")
    )
    provenance.write_table(
        df,
        "rescore/gauge_tests.csv",
        script=__file__,
        inputs={"rescore_tables": "results/rescore/{som,nga,npl,tcd,bgd}_*.csv"},
    )
    pd.set_option("display.width", 250)
    print(
        df[
            [
                "framework",
                "station",
                "basin_role",
                "incumbent",
                "n_obs",
                "hits_incumbent",
                "fa_incumbent",
                "hits_grrr_2026",
                "fa_grrr_2026",
                "rho_incumbent",
                "rho_grrr_2026",
                "csi_incumbent",
                "csi_grrr_2026",
                "csi_direction",
            ]
        ]
        .round(2)
        .to_string(index=False)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
