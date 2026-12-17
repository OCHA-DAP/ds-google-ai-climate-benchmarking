"""Is the reanalysis a proxy for the reforecast? Per trigger station, per lead 1 to 10.

The same check the Somalia mechanism (forecast-vs-own-reanalysis skill) and the Nigeria
Niger-Benue multistate script (`check_reforecast_skill.py`) ran on the 2023 bucket, on the
November 2026 release. Lead 0 is excluded: it equals the reanalysis by construction.

For each station and lead L in 1..10:

- pair every reforecast value issued at T with lead L (valid day T+L, right-labelled) with the
  reanalysis for the day [T+L-1d, T+L], i.e. reanalysis time T+L-1d;
- restrict to the station's wet-season months;
- **daily rho**: Spearman over all paired season days 2016-2025;
- **peak rho**: Spearman over the seasonal maxima, one per season (10 points), with a
  bootstrap 90% interval over seasons;
- **ratio**: median reforecast / reanalysis on days where the reanalysis is above the
  release's own 2-yr level (the days a trigger cares about); NaN if no such day.

Stations and their basins come from results/stations/stations.csv (`map_stations.py`); the
seasons from `stations.py`. The Nigerian GRDC stations are an observed record the benchmark
added, not trigger stations, and are left out.

Writes results/proxy/proxy_check.csv (one row per station, season and lead) and prints a
summary at the leads 3, 5, 7 and 10.
"""

from __future__ import annotations

import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).parent))
import provenance
from grrr_2026_11 import RELEASE, open_release
from paths import RESULTS
from stations import STATIONS

LEADS = range(1, 11)
SEASONS = range(2016, 2026)


def spearman(a: np.ndarray, b: np.ndarray) -> float:
    if len(a) < 3:
        return np.nan
    return float(pd.Series(a).corr(pd.Series(b), method="spearman"))


def season_start_year(day: pd.Series, months: list[int]) -> pd.Series:
    """The year a season starts in. A season that runs past December, such as (12, 1, 2), is
    one flood: its January and February belong with the December before them, not with the
    December of their own calendar year."""
    if not any(b < a for a, b in itertools.pairwise(months)):
        return day.dt.year
    return day.dt.year - (day.dt.month < months[0]).astype(int)


def check_station(
    ra: xr.DataArray, rf: xr.DataArray, rp2: float, months: list[int], rng
) -> list[dict]:
    ra_s = ra.to_series()  # index: time (left-labelled day)
    rows = []
    for lead in LEADS:
        f = rf.sel(lead_time=np.timedelta64(lead, "D")).to_series()  # index: issue_time
        valid_end = f.index + pd.Timedelta(days=lead)
        ra_day = valid_end - pd.Timedelta(days=1)  # reanalysis label for the same daily window
        df = pd.DataFrame({"issue": f.index, "day": ra_day, "rf": f.values})
        df["ra"] = ra_s.reindex(df.day).values
        df = df.dropna()
        df = df[df.day.dt.month.isin(months)]
        df["season"] = season_start_year(df.day, months)
        d = df[df.season.isin(SEASONS)]
        # a season missing one of its months, at either end of the record, is part of a flood
        whole = d.groupby("season").day.agg(lambda x: x.dt.month.nunique()) == len(set(months))
        d = d[d.season.isin(whole[whole].index)]
        if d.empty:
            raise ValueError(f"no paired days in a whole season at lead {lead}")
        peaks = d.groupby("season").agg(ra=("ra", "max"), rf=("rf", "max"))
        boot = []
        for _ in range(500):
            idx = rng.integers(0, len(peaks), len(peaks))
            boot.append(spearman(peaks.ra.values[idx], peaks.rf.values[idx]))
        boot = np.array(boot)
        above = d[d.ra >= rp2]
        rows.append(
            {
                "lead": lead,
                "n_days": len(d),
                "daily_rho": spearman(d.ra.values, d.rf.values),
                "peak_rho": spearman(peaks.ra.values, peaks.rf.values),
                "peak_rho_p05": float(np.nanpercentile(boot, 5)),
                "peak_rho_p95": float(np.nanpercentile(boot, 95)),
                "n_seasons": len(peaks),
                "ratio_above_rp2": float((above.rf / above.ra).median()) if len(above) else np.nan,
                "n_days_above_rp2": len(above),
                "peak_ratio": float((peaks.rf / peaks.ra).median()),
            }
        )
    return rows


def main() -> int:
    mapped = pd.read_csv(RESULTS / "stations" / "stations.csv")
    mapped = mapped[mapped.role == "used"].set_index("station")
    reanalysis, reforecast, return_periods, _ = open_release()
    rng = np.random.default_rng(0)
    out = []
    cache: dict[str, tuple[xr.DataArray, xr.DataArray]] = {}  # one basin serves two seasons
    for st in STATIONS:
        if st.framework == "Nigeria, benchmark gauge test":
            continue
        gid = mapped.loc[st.name, "subhybas"]
        if gid not in cache:
            ra = reanalysis.streamflow.sel(gauge_id=gid).compute()
            rf = reforecast.streamflow.sel(gauge_id=gid).compute()
            if int(ra.isnull().sum()) or int(rf.isnull().sum()):
                raise ValueError(f"{st.name}: NaN in the stores")
            cache[gid] = (ra, rf)
        ra, rf = cache[gid]
        rp2 = float(return_periods.loc[gid, 2.0])
        for season, months in st.seasons.items():
            rows = check_station(ra, rf, rp2, list(months), rng)
            for r in rows:
                r.update(
                    station=st.name,
                    season=season,
                    framework=st.framework,
                    iso3=st.iso3,
                    subhybas=gid,
                    months=",".join(str(m) for m in months),
                )
            out.extend(rows)
            r7 = next(r for r in rows if r["lead"] == 7)
            print(
                f"{st.name:28s} {season:14s} lead 7: daily rho {r7['daily_rho']:.3f}  peak rho {r7['peak_rho']:.2f} [{r7['peak_rho_p05']:.2f}, {r7['peak_rho_p95']:.2f}]  ratio>RP2 {r7['ratio_above_rp2']:.2f} (n={r7['n_days_above_rp2']})",
                flush=True,
            )
    df = pd.DataFrame(out)
    first = ["station", "season", "framework", "iso3", "subhybas", "months", "lead"]
    df = df[first + [c for c in df.columns if c not in first]]
    provenance.write_table(
        df,
        "proxy/proxy_check.csv",
        script=__file__,
        inputs={
            "release": RELEASE,
            "stations": "results/stations/stations.csv",
            "issue_years": f"{SEASONS[0]}-{SEASONS[-1]}",
            "bootstrap": "500 resamples of seasons, seed 0",
        },
    )
    pd.set_option("display.width", 250)
    df["key"] = df.station + df.season.map(lambda x: f" ({x})" if x else "")
    for col, title in (
        ("peak_rho", "seasonal-peak Spearman by lead"),
        ("ratio_above_rp2", "median reforecast/reanalysis on days above the 2-yr level, by lead"),
    ):
        piv = df[df.lead.isin([1, 3, 5, 7, 10])].pivot(index="key", columns="lead", values=col)
        print(f"\n{title}:\n", piv.round(2).to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
