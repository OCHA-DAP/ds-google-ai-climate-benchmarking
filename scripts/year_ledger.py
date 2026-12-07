"""Year ledger: per framework and year, who said flood.

The table the frameworks have used themselves (the Somalia deck's "activations, impact and
response, year by year"), built for every framework with a Google-evaluable station:

- framework_fired: the framework's own published backtest years, and the years that backtest
  covered, from reference/frameworks.toml (each with the passage it was read from). Blank
  where a framework has published none.
- incumbent / grrr_2023 / grrr_2026 / observed: one rule for all four. The incumbent is the
  model the framework's design was scored on (incumbents.py): GRRR 2023 for Nigeria; GloFAS v4
  for Nepal, Chad and Bangladesh; the gauge for Niger; and for Somalia the model of each
  season's windows in the adopted design, Google (GRRR 2023) in Gu and GloFAS v5 in Deyr.
  Each is scored by its own reanalysis. The threshold is the empirical Weibull level at the
  framework's return period (RP_LEVEL below), fitted on seasonal maxima over the same
  BASELINE years (1998-2023, restricted to years the observed record covers), and a year is
  flagged when its seasonal maximum reaches it. Nigeria applies the endorsed rule on top
  (>= 6 of 10 gauges over their own level on the same day) and its observed record is GRDC
  discharge at Yidere Bode; Somalia uses the reference gauge of each river (Luuq, Belet Weyne)
  in either season; Chad the DRE level at N'Djamena; Nepal the DHM level at Chatara from the
  drive's updated file (record to 2019; the spoke's book used the earlier file, to 2012); Niger
  has no model trigger, so its observed column is the published 604 cm years.
  Bangladesh's FFWC file holds only days above the danger level, so its observed column keeps
  the framework's own definition (danger level + 0.85 m for 3 days) and its model columns use
  the Weibull rule; the two are not on the same footing and the header says so.
  Each column header carries fires / baseline years, the empirical return period.
- emdat_affected: EM-DAT total affected by floods in the country that year, from 2000 (team
  blob mirror; the snapshot's date is recorded in results/MANIFEST.json). The team loader
  returns events from 2000 on, the provider's own line between its main record and the
  earlier events it flags as historic, so the EM-DAT comparison starts in 2000, as the
  country evaluation does. Earlier years are blank and are not scored;
- cerf_flood_usd: CERF rapid-response flood allocations for the country that year,
  cerf_aa_usd the anticipatory ones, cerf_total_usd the two combined (the figure shows the
  total), from the dated copy of the public OneGMS feed (`cerf.py`).
- impact_corr.csv: per flag column, Spearman against EM-DAT affected and against CERF
  rapid-response US$, and the hits, misses and false alarms against the impact years.
- paired.csv: the 2x2 over framework-years, GRRR 2026 against the incumbent.

Every basin comes from results/stations/stations.csv.

Writes results/ledger/year_ledger.csv, rates.csv, impact_corr.csv and paired.csv. Needs blob
and AA_DATA_DIR access.
"""

from __future__ import annotations

import os
import sys
import tomllib
from pathlib import Path

import numpy as np
import pandas as pd
from ocha_stratus import emdat
from scipy import stats

sys.path.insert(0, str(Path(__file__).parent))
import cerf
import provenance
import station_basins
from grrr_releases import BASES, reanalysis, weibull_threshold
from incumbents import (
    INCUMBENT,
    glofas_bgd_bahadurabad,
    glofas_npl,
    glofas_som,
    glofas_tcd_ndjamena,
)
from paths import REFERENCE
from rescore_bgd import load_ffwc_bahadurabad, observed_events
from rescore_som import GAUGES as SOM_GAUGES
from rescore_som import load_level
from rescore_tcd import load_dre_tp

import cache

YEARS = list(range(1998, 2026))
BASELINE = (1998, 2023)
EMDAT_FROM = 2000  # first year of the team's EM-DAT record (the loader drops "historic" events)
REF = tomllib.loads((REFERENCE / "frameworks.toml").read_text())
REF_KEY = {  # ledger row -> its entry in reference/frameworks.toml
    "Nigeria 2026": "nga-2026",
    "Somalia": "som",
    "Nepal 2025 (Chatara)": "npl-2025",
    "Chad 2025": "tcd-2025",
    "Bangladesh 2025 (Bahadurabad)": "bgd-2025",
    "Niger 2025": "ner-2025",
}
SEASON = {  # months the seasonal maximum is taken over; Somalia's two seasons are scored apart
    "Nigeria 2026": [8, 9, 10, 11],
    "Somalia": None,
    "Nepal 2025 (Chatara)": [6, 7, 8, 9],
    "Chad 2025": [8, 9, 10, 11],
    "Bangladesh 2025 (Bahadurabad)": [6, 7, 8, 9],
    "Niger 2025": [8, 9],
}
SOM_SEASONS = {"gu": [3, 4, 5], "deyr": [10, 11, 12]}


def _framework(fw: str) -> dict:
    """What the reference file says about a framework's own backtest. `window` is None when
    it has published no backtest years, which is not the same as a backtest that never fired:
    the ledger leaves those cells blank."""
    r = REF[REF_KEY[fw]]
    has_years, has_window = "backtest_years" in r, "backtest_window" in r
    if has_years != has_window:
        raise ValueError(
            f"reference/frameworks.toml [{REF_KEY[fw]}]: backtest_years and backtest_window "
            "go together, one is missing"
        )
    return {
        "iso3": r["iso3"],
        "fired": [int(y) for y in r["backtest_years"]["value"]] if has_years else [],
        "window": tuple(int(y) for y in r["backtest_window"]["value"]) if has_window else None,
        "season": SEASON[fw],
    }


def _rp_level(fw: str) -> float:
    """The return period every column of a framework is scored at: the framework's stated
    level, to the nearest whole year (Niger states "about five (5.1)"). Somalia's adopted design
    has a level per window, so it is scored at the level its own evaluation calls a severe
    season."""
    r = REF[REF_KEY[fw]]
    key = "return_period_years" if "return_period_years" in r else "severe_return_period_years"
    if key not in r:
        raise KeyError(f"reference/frameworks.toml [{REF_KEY[fw]}] states no return period")
    return float(round(r[key]["value"]))


FRAMEWORKS = {fw: _framework(fw) for fw in REF_KEY}
RP_LEVEL = {fw: _rp_level(fw) for fw in REF_KEY}
# Somalia: the model each season's windows ran on when the design was calibrated
SOM_SEASON_MODEL = {k: REF["som"][f"{k}_model"]["value"] for k in SOM_SEASONS}
NGA_GAUGES = [station_basins.used(n) for n in station_basins.of_framework("Nigeria 2026 action")]
STATION = {
    "Nepal 2025 (Chatara)": station_basins.used("Chatara (Koshi)"),
    "Chad 2025": station_basins.used("N'Djamena (Chari)"),
    "Bangladesh 2025 (Bahadurabad)": station_basins.used("Bahadurabad (Jamuna)"),
    "Niger 2025": station_basins.used("Niamey (Niger)"),
}
GRDC_BLOB = "ds-aa-nga-flooding/raw/grdc/GRDC-Daily.nc"
DHM_FILE = "private/exploration/npl/dhm/processed/water_level_processed_updated.csv"
OBSERVED_LABEL = {  # the local gauge behind each observed column
    "Nigeria 2026": "GRDC Yidere Bode",
    "Somalia": "SWALIM gauges",
    "Nepal 2025 (Chatara)": "DHM Chatara",
    "Chad 2025": "DRE N'Djamena",
    "Bangladesh 2025 (Bahadurabad)": "FFWC Bahadurabad",
    "Niger 2025": "ABN Niamey",
}


def seasonal_max(s: pd.Series, months: list[int] | None) -> pd.Series:
    x = s if months is None else s[s.index.month.isin(months)]
    return x.groupby(x.index.year).max().dropna()


def weibull_flags(
    s: pd.Series, months, rp: float, baseline: tuple[int, int]
) -> tuple[set[int], float, int]:
    """Years whose seasonal maximum reaches the Weibull level at `rp` fitted on the baseline years.

    Returns (years flagged over the whole record, threshold, number of baseline years used).
    """
    pk = seasonal_max(s, months)
    base = pk[(pk.index >= baseline[0]) & (pk.index <= baseline[1])]
    if len(base) < 8:
        raise ValueError(f"only {len(base)} baseline years, cannot fit a Weibull level")
    thr = weibull_threshold(base.values, rp)
    if np.isnan(thr):
        raise ValueError(f"return period {rp} exceeds the {len(base)}-year baseline")
    return {int(y) for y, v in pk.items() if v >= thr}, thr, len(base)


def rate(years: set[int], baseline: tuple[int, int]) -> tuple[int, int]:
    n = sum(1 for y in range(baseline[0], baseline[1] + 1) if y in years)
    return n, baseline[1] - baseline[0] + 1


def model_flags(release: str, baselines: dict[str, tuple[int, int]]) -> dict[str, set[int]]:
    out = {}
    # Nigeria: per gauge, Weibull 4-yr on Aug-Nov maxima over the baseline; >= 6 of 10 the same day
    daily = pd.DataFrame({g: reanalysis(release, g) for g in NGA_GAUGES})
    b = baselines["Nigeria 2026"]
    over = {}
    for g in NGA_GAUGES:
        _, thr, _ = weibull_flags(daily[g], SEASON["Nigeria 2026"], RP_LEVEL["Nigeria 2026"], b)
        over[g] = daily[g] >= thr
    cnt = pd.DataFrame(over).sum(axis=1)
    cnt = cnt[cnt.index.month.isin(SEASON["Nigeria 2026"])]
    out["Nigeria 2026"] = {int(y) for y, v in cnt.groupby(cnt.index.year).max().items() if v >= 6}
    # Somalia: reference gauges, either season, the Weibull level per season over the baseline
    yrs = set()
    for st in ["luuq", "belet_weyne"]:
        q = reanalysis(release, SOM_GAUGES[st][2])
        for months in SOM_SEASONS.values():
            f, _, _ = weibull_flags(q, months, RP_LEVEL["Somalia"], baselines["Somalia"])
            yrs |= f
    out["Somalia"] = yrs
    for fw, hid in STATION.items():
        q = reanalysis(release, hid)
        out[fw], _, _ = weibull_flags(q, FRAMEWORKS[fw]["season"], RP_LEVEL[fw], baselines[fw])
    return out


def covered(s: pd.Series, months, baseline: tuple[int, int]) -> tuple[int, int]:
    """The baseline cut to the years the series has a seasonal maximum for."""
    pk = seasonal_max(s, months)
    yrs = [int(y) for y in pk.index if baseline[0] <= y <= baseline[1]]
    if not yrs:
        raise ValueError("series has no seasonal maxima inside the baseline")
    return (min(yrs), max(yrs))


def incumbent_flags(
    baselines: dict[str, tuple[int, int]], g23: dict[str, set[int]], obs: dict[str, set[int]]
) -> dict[str, tuple[set[int], tuple[int, int], int]]:
    """Years flagged by the model each framework ran on, under the same Weibull rule.

    Nigeria 2026 ran on the GRRR 2023 bucket and Niger on the gauge alone, so those columns
    repeat grrr_2023 and observed. Somalia's adopted design gives each season's windows one
    model (reference/frameworks.toml: Google in Gu, GloFAS v5 in Deyr), so its incumbent is
    GRRR 2023 on the Gu maxima and GloFAS v5 on the Deyr maxima, and it ends with the shorter
    of the two records. The rest ran on GloFAS (see incumbents.py). Returns, per framework, the
    flagged years, the baseline years the incumbent record covers, and the last year it has
    data for (years after it are blank in the ledger, not zero).
    """
    out = {
        "Nigeria 2026": (
            g23["Nigeria 2026"],
            (baselines["Nigeria 2026"][0], min(baselines["Nigeria 2026"][1], 2023)),
            2023,
        )
    }
    niger_window = FRAMEWORKS["Niger 2025"]["window"]
    if niger_window is None:
        raise ValueError("Niger 2025 has no backtest window in reference/frameworks.toml")
    out["Niger 2025"] = (obs["Niger 2025"], baselines["Niger 2025"], niger_window[1])
    yrs, covs, ends = set(), [], []
    for st in ["luuq", "belet_weyne"]:
        series = {
            "google": lambda st=st: reanalysis("2023", SOM_GAUGES[st][2]),
            "glofas_v5": lambda st=st: glofas_som(st),
        }
        for season, months in SOM_SEASONS.items():
            model = SOM_SEASON_MODEL[season]
            if model not in series:
                raise ValueError(
                    f"reference/frameworks.toml gives Somalia's {season} model as {model!r}; "
                    f"this script knows {sorted(series)}"
                )
            q = series[model]()
            f, _, _ = weibull_flags(q, months, RP_LEVEL["Somalia"], baselines["Somalia"])
            yrs |= f
            covs.append(covered(q, months, baselines["Somalia"]))
            ends.append(int(seasonal_max(q, months).index.max()))
    cov = (max(c[0] for c in covs), min(c[1] for c in covs))
    last = min(ends)
    out["Somalia"] = ({y for y in yrs if y <= last}, cov, last)
    series = {
        "Nepal 2025 (Chatara)": glofas_npl("Chatara"),
        "Chad 2025": glofas_tcd_ndjamena(),
        "Bangladesh 2025 (Bahadurabad)": glofas_bgd_bahadurabad(),
    }
    for fw, q in series.items():
        months, b = FRAMEWORKS[fw]["season"], baselines[fw]
        f, _, _ = weibull_flags(q, months, RP_LEVEL[fw], b)
        out[fw] = (f, covered(q, months, b), int(q.index.year.max()))
    return out


def observed_series() -> dict[str, tuple[pd.Series, list[int] | None]]:
    """The observed record per framework as a daily series, with the season months to use."""
    out = {}
    out["Chad 2025"] = (load_dre_tp(), [8, 9, 10, 11])
    import xarray as xr

    ds = xr.open_dataset(cache.blob(GRDC_BLOB), engine="netcdf4")
    g = ds["runoff_mean"].sel(id=1834110).to_series()  # Yidere Bode
    g = g.where(g > -900).dropna()
    g.index = pd.to_datetime(g.index).normalize()
    out["Nigeria 2026"] = (g, [7, 8, 9, 10, 11])
    dhm = (
        pd.read_csv(Path(os.environ["AA_DATA_DIR"]) / DHM_FILE, parse_dates=["date"])
        .set_index("date")["Chatara"]
        .dropna()
    )
    out["Nepal 2025 (Chatara)"] = (dhm, [6, 7, 8, 9])
    return out


OBSERVED_YEARS: dict[str, int] = {}  # baseline years the observed record actually has
OBSERVED_COVER: dict[str, set[int]] = {}  # every year the observed record says something about


def observed_flags(baselines: dict[str, tuple[int, int]]) -> dict[str, set[int]]:
    """Years the observed record flags. OBSERVED_COVER gets the years each record covers: a
    year outside it is blank in the ledger, never "no flood". OBSERVED_YEARS counts the covered
    years inside the baseline."""
    out = {}
    obs = observed_series()
    for fw, (s, months) in obs.items():
        out[fw], _, _ = weibull_flags(s, months, RP_LEVEL[fw], baselines[fw])
        OBSERVED_COVER[fw] = {int(y) for y in seasonal_max(s, months).index}
    # Somalia: reference gauge levels, the Weibull level per season on the same baseline. A
    # year is covered when both gauges have a reading in both seasons.
    yrs, cover = set(), None
    for st in ["luuq", "belet_weyne"]:
        lv = load_level(SOM_GAUGES[st][1])
        for months in SOM_SEASONS.values():
            f, _, _ = weibull_flags(lv, months, RP_LEVEL["Somalia"], baselines["Somalia"])
            yrs |= f
            have = {int(y) for y in seasonal_max(lv, months).index}
            cover = have if cover is None else cover & have
    out["Somalia"] = {y for y in yrs if y in cover}
    OBSERVED_COVER["Somalia"] = cover
    # Bangladesh: the FFWC file lists days above the danger level, so a year inside its span
    # with no severe flood is a real "none"; a year outside its span is not covered.
    wl = load_ffwc_bahadurabad()
    out["Bangladesh 2025 (Bahadurabad)"] = {int(d.year) for d in observed_events(wl)}
    OBSERVED_COVER["Bangladesh 2025 (Bahadurabad)"] = set(
        range(int(wl.index.year.min()), int(wl.index.year.max()) + 1)
    )
    # Niger: the published threshold years, over the years its backtest covered
    window = FRAMEWORKS["Niger 2025"]["window"]
    if window is None:
        raise ValueError("Niger 2025 has no backtest window in reference/frameworks.toml")
    out["Niger 2025"] = set(FRAMEWORKS["Niger 2025"]["fired"])
    OBSERVED_COVER["Niger 2025"] = set(range(window[0], window[1] + 1))
    for fw, (b0, b1) in baselines.items():
        OBSERVED_YEARS[fw] = sum(y in OBSERVED_COVER[fw] for y in range(b0, b1 + 1))
    return out


def baselines_from_records() -> dict[str, tuple[int, int]]:
    """1998-2023, cut to the years each observed record covers with a full season."""
    b = {}
    obs = observed_series()
    for fw, (s, months) in obs.items():
        pk = seasonal_max(s, months)
        yrs = [int(y) for y in pk.index if BASELINE[0] <= y <= BASELINE[1]]
        b[fw] = (min(yrs), max(yrs))
    lv = load_level(SOM_GAUGES["luuq"][1])
    pk = seasonal_max(lv, SOM_SEASONS["gu"])
    yrs = [int(y) for y in pk.index if BASELINE[0] <= y <= BASELINE[1]]
    b["Somalia"] = (min(yrs), max(yrs))
    b["Bangladesh 2025 (Bahadurabad)"] = BASELINE
    b["Niger 2025"] = BASELINE
    return b


# EM-DAT is national; these words in an event's Location, Admin Units or River Basin text mark
# it as touching the monitored basin. Whole-event totals are kept (EM-DAT does not split them).
BASIN_WORDS = {
    "Nigeria 2026": [
        "adamawa",
        "taraba",
        "benue",
        "kogi",
        "nasarawa",
        "lokoja",
        "yola",
        "numan",
        "makurdi",
    ],
    "Somalia": [
        "juba",
        "jubba",
        "shabel",
        "shabeel",
        "gedo",
        "hiraan",
        "hiran",
        "hirshabelle",
        "jubaland",
        "belet",
        "beled",
        "jowhar",
        "luuq",
        "bardheere",
        "baardheere",
        "bualle",
        "bu'aale",
        "dollow",
        "doolow",
        "bulo burti",
        "buulo",
        "jilib",
        "afgooye",
    ],
    "Nepal 2025 (Chatara)": [
        "koshi",
        "kosi",
        "sunsari",
        "saptari",
        "udayapur",
        "morang",
        "chatara",
        "province 1",
        "province no. 1",
        "eastern",
    ],
    "Chad 2025": ["djamena", "chari", "logone", "hadjer", "baguirmi", "mayo-kebbi", "mayo kebbi"],
    "Bangladesh 2025 (Bahadurabad)": [
        "jamuna",
        "brahmaputra",
        "kurigram",
        "gaibandha",
        "jamalpur",
        "bogra",
        "bogura",
        "sirajganj",
        "tangail",
        "lalmonirhat",
        "nilphamari",
        "rangpur",
    ],
    "Niger 2025": ["niamey", "tillab", "dosso", "niger river", "fleuve niger", "fleuve"],
}


def emdat_affected(iso3: str, basin_words: list[str] | None = None) -> dict[int, float]:
    """People affected by floods per start year; with basin_words, only events whose location
    text mentions the monitored basin (whole-event totals)."""
    em = emdat.load_emdat_from_blob(iso3=iso3)
    fl = em[em["Disaster Type"].astype(str).str.contains("Flood", case=False)]
    if fl["Start Year"].min() < EMDAT_FROM:
        raise ValueError(
            f"{iso3}: the EM-DAT loader returned events from {int(fl['Start Year'].min())}, before "
            f"{EMDAT_FROM}; the impact window (IMPACT) assumes the record starts in {EMDAT_FROM}"
        )
    if basin_words:
        text = (
            fl["Location"].fillna("").astype(str)
            + " "
            + fl["Admin Units"].fillna("").astype(str)
            + " "
            + fl["River Basin"].fillna("").astype(str)
        ).str.lower()
        hit = text.apply(lambda s: any(w in s for w in basin_words))
        fl = fl[hit]
    return (
        fl.groupby("Start Year")["Total Affected"].sum(min_count=1).dropna().astype(float).to_dict()
    )


def cerf_flood(iso3: str) -> tuple[dict[int, float], dict[int, float]]:
    """CERF flood allocations by year: (rapid response, anticipatory action), from the dated
    copy of the public OneGMS feed. The anticipatory flag is the team mirror's rule (`cerf.py`)."""
    return cerf.flood_by_year(iso3)


FLAG_COLS = ["framework_fired", "incumbent", "grrr_2026", "observed", "grrr_2023"]
IMPACT = [  # (impact column, first year the source covers)
    ("emdat_basin", EMDAT_FROM),
    ("cerf_flood_usd", 2006),
]
# Impact years of a measure. EM-DAT has people affected in most years, so its impact years are
# the years reaching the Weibull level at the framework's return period. A CERF rapid-response
# flood allocation is itself the record that a flood needed a response, so every allocation
# year is an impact year, as in the country evaluation (decision 0012).
ANY_AMOUNT = {"cerf_flood_usd"}
BOOT = 1000


def pair_window(d: pd.DataFrame, start: int, b0: int, b1: int) -> tuple[list[int], set[int]]:
    """The years a framework's key pair is compared on: baseline years inside the measure's
    coverage where both the incumbent and GRRR 2026 have a record, minus the years the
    framework's own anticipatory allocation was made. Returns (years, aa_years_removed)."""
    aa = set(d.loc[d["cerf_aa_usd"].fillna(0) > 0, "year"].astype(int))
    ok = d[
        (d.year >= max(start, b0))
        & (d.year <= b1)
        & d["incumbent"].notna()
        & d["grrr_2026"].notna()
    ]
    years = [int(y) for y in ok.year if int(y) not in aa]
    return years, aa & {int(y) for y in ok.year}


def impact_stats(
    df: pd.DataFrame, rates: dict[str, dict], rng=None
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per framework, flag column and impact measure: how the yearly flags line up with impact.

    Two measures, both independent of the models: EM-DAT people affected in events touching the
    monitored basin (1998 on) and CERF rapid-response flood US$ (2006 on). Everything is scored on
    the framework's pair window (`pair_window`): the baseline years both models of the key pair
    cover, minus the years the framework's own anticipatory allocation was made, since that
    allocation is the framework firing and rapid response under-reads in those years. The
    impact years are fixed once per framework and measure on that window: for EM-DAT the years
    whose amount reaches the empirical Weibull level at the framework's return period, for CERF
    every year with an allocation (`ANY_AMOUNT`; `impact_threshold` is blank there). Years a
    source covers but has no record for count as zero.

    - rho: Spearman of the 0/1 flag against the amount, with a bootstrap 90% interval over years.
    - hits / misses / false_alarms against the impact years, over the window years the column has.
    Also returns the paired 2x2 over the framework-years of the window, GRRR 2026 against the
    incumbent: impact years caught, false alarms, and the critical success index, each as a
    difference with a bootstrap 90% interval over the window years, per framework and pooled
    (the pooled row sums the same resamples across frameworks).
    """
    rng = rng or np.random.default_rng(0)
    rows, paired = [], []
    pooled = {imp: [] for imp, _ in IMPACT}
    for fw, d in df.groupby("framework", sort=False):
        b0, b1, rp = rates[fw]["baseline_start"], rates[fw]["baseline_end"], rates[fw]["rp"]
        for imp, start in IMPACT:
            years, aa_out = pair_window(d, start, b0, b1)
            w = d[d.year.isin(years)].set_index("year")
            amount = w[imp].fillna(0.0).astype(float)
            if imp in ANY_AMOUNT:
                thr = np.nan
                impact_years = {int(y) for y in amount.index[amount > 0]} if len(w) >= 8 else set()
            else:
                thr = weibull_threshold(amount.values, rp) if len(w) >= 8 else np.nan
                impact_years = (
                    {int(y) for y in amount.index[amount >= thr]} if not np.isnan(thr) else set()
                )
            for col in FLAG_COLS:
                have = [y for y in years if pd.notna(w.loc[y, col])]
                x = w.loc[have, col].astype(float).values
                y_ = w.loc[have, imp].fillna(0.0).astype(float).values
                r = lo = hi = np.nan
                if len(have) >= 3 and len(set(x)) > 1 and len(set(y_)) > 1:
                    r = float(stats.spearmanr(x, y_)[0])
                    bs = []
                    for _ in range(BOOT):
                        i = rng.integers(0, len(x), len(x))
                        if len(set(x[i])) > 1 and len(set(y_[i])) > 1:
                            bs.append(stats.spearmanr(x[i], y_[i])[0])
                    if bs:
                        lo, hi = (float(v) for v in np.percentile(bs, [5, 95]))
                flagged = {y for y in have if w.loc[y, col] == 1}
                scored = set(have)
                rows.append(
                    {
                        "framework": fw,
                        "column": col,
                        "impact": imp,
                        "r": r,
                        "r_lo": lo,
                        "r_hi": hi,
                        "n": len(have),
                        "window_start": min(years) if years else np.nan,
                        "window_end": max(years) if years else np.nan,
                        "impact_threshold": thr,
                        "impact_years": ",".join(str(v) for v in sorted(impact_years & scored)),
                        "hits": len(flagged & impact_years),
                        "misses": len((impact_years & scored) - flagged),
                        "false_alarms": len(flagged - impact_years),
                        "n_scored": len(scored),
                        "aa_years_excluded": ",".join(str(v) for v in sorted(aa_out)),
                    }
                )
            # paired 2x2 on the window, both columns present on every window year: the point
            # counts and BOOT resamples of the framework-years, kept per framework so the pooled
            # row sums the same resamples across frameworks
            inc = w["incumbent"].astype(float).values
            g26 = w["grrr_2026"].astype(float).values
            isimp = np.array([int(y) in impact_years for y in w.index])
            counts = _counts(inc, g26, isimp)
            reps = np.array(
                [
                    _counts(inc[i], g26[i], isimp[i])
                    for i in (rng.integers(0, len(w), len(w)) for _ in range(BOOT))
                ]
            )
            pooled[imp].append((counts, reps))
            paired.append(
                {"framework": fw, "impact": imp, "n_years": len(w), **_paired_row(counts, reps)}
            )
    for imp, parts in pooled.items():
        if not parts:
            continue
        sub = [p_ for p_ in paired if p_["impact"] == imp]
        paired.append(
            {
                "framework": "All frameworks",
                "impact": imp,
                "n_years": sum(p_["n_years"] for p_ in sub),
                **_paired_row(
                    np.sum([c for c, _ in parts], axis=0), np.sum([r for _, r in parts], axis=0)
                ),
            }
        )
    return pd.DataFrame(rows), pd.DataFrame(paired)


def _counts(inc, g26, isimp) -> np.ndarray:
    """Hits, misses, false alarms for the incumbent (0-2) then GRRR 2026 (3-5) over the years."""
    return np.array(
        [
            ((inc == 1) & isimp).sum(),
            ((inc != 1) & isimp).sum(),
            ((inc == 1) & ~isimp).sum(),
            ((g26 == 1) & isimp).sum(),
            ((g26 != 1) & isimp).sum(),
            ((g26 == 1) & ~isimp).sum(),
        ]
    )


def _csi(c: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Critical success index, hits / (hits + misses + false alarms), incumbent then GRRR 2026.
    NaN for a resample with no impact year and no flag."""
    with np.errstate(invalid="ignore", divide="ignore"):
        inc = c[..., 0] / (c[..., 0] + c[..., 1] + c[..., 2])
        g26 = c[..., 3] / (c[..., 3] + c[..., 4] + c[..., 5])
    return inc, g26


def _paired_row(c: np.ndarray, reps: np.ndarray) -> dict:
    """Point counts plus bootstrap 90% intervals for three paired differences, GRRR 2026 minus
    incumbent: impact years caught, false alarms, CSI."""
    ci, cg = _csi(c)
    ri, rg = _csi(reps)

    def pct(a, q):
        return float(np.nanpercentile(a, q))

    d_hits, d_fa, d_csi = reps[:, 3] - reps[:, 0], reps[:, 5] - reps[:, 2], rg - ri
    return {
        "n_impact_years": int(c[0] + c[1]),
        "hits_incumbent": int(c[0]),
        "hits_grrr_2026": int(c[3]),
        "fa_incumbent": int(c[2]),
        "fa_grrr_2026": int(c[5]),
        "diff": int(c[3] - c[0]),
        "diff_lo": pct(d_hits, 5),
        "diff_hi": pct(d_hits, 95),
        "fa_diff": int(c[5] - c[2]),
        "fa_diff_lo": pct(d_fa, 5),
        "fa_diff_hi": pct(d_fa, 95),
        "csi_incumbent": float(ci),
        "csi_grrr_2026": float(cg),
        "csi_diff": float(cg - ci),
        "csi_diff_lo": pct(d_csi, 5),
        "csi_diff_hi": pct(d_csi, 95),
    }


def main() -> int:
    baselines = baselines_from_records()
    print("baselines:", baselines)
    g23, g26, obs = (
        model_flags("2023", baselines),
        model_flags("2026", baselines),
        observed_flags(baselines),
    )
    inc = incumbent_flags(baselines, g23, obs)
    rows, hdr = [], []
    for fw, cfg in FRAMEWORKS.items():
        em = emdat_affected(cfg["iso3"])
        emb = emdat_affected(cfg["iso3"], BASIN_WORDS[fw])
        cf, ca = cerf_flood(cfg["iso3"])
        b = baselines[fw]
        b23 = (b[0], min(b[1], 2023))
        hdr.append(
            {
                "framework": fw,
                "ref_key": REF_KEY[fw],
                "baseline_start": b[0],
                "baseline_end": b[1],
                "rp": RP_LEVEL[fw],
                "fired_n": rate(set(cfg["fired"]), b)[0] if cfg["window"] else np.nan,
                "backtest_start": cfg["window"][0] if cfg["window"] else np.nan,
                "backtest_end": cfg["window"][1] if cfg["window"] else np.nan,
                "grrr_2023_n": rate(g23[fw], b23)[0],
                "grrr_2023_years": b23[1] - b23[0] + 1,
                "incumbent_label": INCUMBENT[fw],
                "incumbent_n": rate(inc[fw][0], inc[fw][1])[0],
                "incumbent_years": inc[fw][1][1] - inc[fw][1][0] + 1,
                "grrr_2026_n": rate(g26[fw], b)[0],
                "observed_n": rate(obs[fw], b)[0],
                "observed_years": OBSERVED_YEARS[fw],
                "observed_label": OBSERVED_LABEL[fw],
                "baseline_years": b[1] - b[0] + 1,
            }
        )
        for y in YEARS:
            rows.append(
                {
                    "framework": fw,
                    "iso3": cfg["iso3"],
                    "year": y,
                    "framework_fired": int(y in cfg["fired"])
                    if cfg["window"] and cfg["window"][0] <= y <= cfg["window"][1]
                    else np.nan,
                    "grrr_2023": int(y in g23[fw]) if y <= 2023 else np.nan,
                    "incumbent": int(y in inc[fw][0]) if y <= inc[fw][2] else np.nan,
                    "grrr_2026": int(y in g26[fw]),
                    "observed": int(y in obs[fw]) if y in OBSERVED_COVER[fw] else np.nan,
                    "emdat_affected": em.get(y, np.nan),
                    "emdat_basin": emb.get(y, np.nan),
                    "cerf_flood_usd": cf.get(y, np.nan) if y >= 2006 else np.nan,
                    "cerf_aa_usd": ca.get(y, np.nan) if y >= 2020 else np.nan,
                    "cerf_total_usd": (cf.get(y, 0.0) + ca.get(y, 0.0))
                    if (y >= 2006 and (y in cf or y in ca))
                    else np.nan,
                }
            )
    df = pd.DataFrame(rows)
    inputs = {
        "grrr_2023": BASES["2023"],
        "grrr_2026": BASES["2026"],
        "stations": "results/stations/stations.csv",
        "framework_facts": "reference/frameworks.toml (backtest years and windows, return periods, Somalia's model per season)",
        "incumbents": "spoke GloFAS copies plus the EWDS extension (incumbents.py)",
        "observed": f"DRE (blob), GRDC Yidere Bode (projects/{GRDC_BLOB}), DHM ($AA_DATA_DIR/{DHM_FILE}), SWALIM (blob), FFWC ($AA_DATA_DIR)",
        "emdat_snapshot": cache.emdat_vintage(),
        "cerf_feed": cerf.FEED_DATE,
        "baseline": f"{BASELINE[0]}-{BASELINE[1]}",
        "bootstrap": f"{BOOT} resamples of years, seed 0",
    }
    provenance.write_table(df, "ledger/year_ledger.csv", script=__file__, inputs=inputs)
    provenance.write_table(pd.DataFrame(hdr), "ledger/rates.csv", script=__file__, inputs=inputs)
    corr, paired = impact_stats(df, {h["framework"]: h for h in hdr})
    provenance.write_table(corr, "ledger/impact_corr.csv", script=__file__, inputs=inputs)
    provenance.write_table(paired, "ledger/paired.csv", script=__file__, inputs=inputs)
    print(paired.to_string(index=False))
    print(corr.pivot_table(index=["framework", "impact"], columns="column", values="r").round(2))
    for h in hdr:
        print(h)
    for fw in FRAMEWORKS:
        d = df[df.framework == fw]
        print(
            fw,
            "fired",
            sorted(d[d.framework_fired == 1].year),
            "| 2023",
            sorted(d[d.grrr_2023 == 1].year),
            "| 2026",
            sorted(d[d.grrr_2026 == 1].year),
            "| observed",
            sorted(d[d.observed == 1].year),
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
