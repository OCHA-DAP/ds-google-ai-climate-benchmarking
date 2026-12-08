"""Nepal: model exceedance events against DHM danger-level crossings, same code on both releases.

Reproduces `ds-aa-npl-flooding` book chapter 05 (event detection) for GRRR and GloFAS v4 and
re-runs it on the November 2026 release:

- truth: upward crossings of the DHM danger level (Chatara 7.0 m, record to 2012; Chisapani
  10.5 m, to 2015), no recession rule;
- model events: spells of days above the RP2 or RP5 discharge, a new spell starting when more
  than 7 days pass without an exceedance, only up to the end of the DHM record;
- a crossing is caught when a spell comes within 7 days of it; a spell that catches no crossing
  is a false alarm.

The book collapses exceedance days by their distance from the first day of an event, which
splits one exceedance longer than a week into several events. The false alarms here count
spells, so one long flood is one event however long the model stays above its level. The
book's own rule is kept beside it (the `_book` columns): it is what the published counts are
checked against, and it shows what the choice of rule changes. On these records the crossings
caught are the same under either rule and only the false alarms differ.

Return-period conventions, all reported:
- `quantile_full`: the book's GRRR convention, quantile 1 - 1/RP of the annual maxima over the
  model's whole reanalysis (which reaches past the DHM record);
- `quantile_window`: the same, annual maxima restricted to the DHM record;
- `shipped`: the release's own return-period table;
- GloFAS v4: the Copernicus dashboard values in the repo constants (8,113 / 10,306 at Chatara,
  5,664 / 6,797 at Chisapani).

Basins come from results/stations/stations.csv. Chatara is scored on the basin its GloFAS
cell falls in and, as a second labelled set of rows, on the basin the spoke repository records
(one polygon upstream, without the Tamor), which is the one the published numbers were
computed on.

Needs AA_DATA_DIR (the shared data directory) for the DHM and GloFAS files.

Usage:
    uv run scripts/rescore_npl.py --release 2026
Writes results/rescore/npl_<release>.csv.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import pandas as pd
import xarray as xr

sys.path.insert(0, str(Path(__file__).parent))
import provenance
import station_basins
from grrr_releases import BASES, empirical_quantile_threshold, reanalysis, shipped_return_periods

STATIONS = {  # danger levels and Copernicus dashboard return levels: ds-aa-npl-flooding src/constants.py
    "Chatara": {
        "danger_level": 7.0,
        "glofas": {2: 8113.0, 5: 10306.0},
        "table_name": "Chatara (Koshi)",
    },
    "Chisapani": {
        "danger_level": 10.5,
        "glofas": {2: 5664.0, 5: 6797.0},
        "table_name": "Chisapani (Karnali)",
    },
}
DHM_FILE = "private/exploration/npl/dhm/processed/waterl_level_procssed.csv"
GLOFAS_FILE = "public/processed/npl/glofas/npl_cems-glofas-historical_v4.nc"
GAP_DAYS, WINDOW_DAYS = 7, 7


def spells(
    dates: pd.DatetimeIndex, gap_days: int = GAP_DAYS
) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Runs of exceedance days as (first day, last day). A new spell starts when more than
    `gap_days` pass after the last exceedance day."""
    if len(dates) == 0:
        return []
    dates = dates.sort_values()
    out, start, last = [], dates[0], dates[0]
    for d in dates[1:]:
        if (d - last).days > gap_days:
            out.append((start, last))
            start = d
        last = d
    out.append((start, last))
    return out


def match_spells(
    source: list[tuple[pd.Timestamp, pd.Timestamp]],
    reference: pd.DatetimeIndex,
    window_days: int = WINDOW_DAYS,
) -> dict:
    """Reference dates caught by a spell that comes within `window_days` of them, and spells
    that catch none."""
    w = pd.Timedelta(days=window_days)
    near = lambda a, b, r: a - w <= r <= b + w
    ref_hit = [r for r in reference if any(near(a, b, r) for a, b in source)]
    matched = [1 for a, b in source if any(near(a, b, r) for r in reference)]
    return {
        "n_reference": len(reference),
        "n_source": len(source),
        "n_matched": len(ref_hit),
        "misses": len(reference) - len(ref_hit),
        "false_alarms": len(source) - len(matched),
    }


def book_counts(
    dates: pd.DatetimeIndex,
    reference: pd.DatetimeIndex,
    gap_days: int = GAP_DAYS,
    window_days: int = WINDOW_DAYS,
) -> dict:
    """The same counts under the Nepal book's rule, for reproducing its numbers: an exceedance
    day starts a new event when it is more than `gap_days` after the first day of the event
    before it, and a crossing is caught when an event's first day is within `window_days`."""
    events = []
    for d in dates.sort_values():
        if not events or (d - events[-1]).days > gap_days:
            events.append(d)
    w = pd.Timedelta(days=window_days)
    matched = [s for s in events if any(abs(s - r) <= w for r in reference)]
    ref_hit = [r for r in reference if any(abs(s - r) <= w for s in events)]
    return {
        "n_source_book": len(events),
        "n_matched_book": len(ref_hit),
        "false_alarms_book": len(events) - len(matched),
    }


def detect(series: pd.Series, threshold: float, refs: pd.DatetimeIndex, end: pd.Timestamp) -> dict:
    s = series[~series.index.duplicated()]
    s = s[s.index <= end]
    days = s[s > threshold].index
    return {**match_spells(spells(days), refs), **book_counts(days, refs)}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--release", choices=["2023", "2026"], required=True)
    a = p.parse_args(argv)
    root = Path(os.environ["AA_DATA_DIR"])
    dhm = pd.read_csv(root / DHM_FILE)
    dhm["date"] = pd.to_datetime(dhm["date"])
    dhm = dhm.set_index("date")
    glofas = xr.open_dataset(root / GLOFAS_FILE).to_dataframe().reset_index().set_index("time")
    glofas.index = pd.to_datetime(glofas.index).normalize()

    rows = []
    for name, cfg in STATIONS.items():
        lvl = dhm[name].dropna()
        cross = (lvl > cfg["danger_level"]).astype(int).diff() == 1
        refs = lvl[cross].index
        end = lvl.index.max()
        print(
            f"{name}: DHM {lvl.index.min().date()} to {end.date()}, {len(refs)} crossings of {cfg['danger_level']} m"
        )

        for hybas, role, label in station_basins.listed(cfg["table_name"]):
            q = reanalysis(a.release, hybas)
            am_full = q.groupby(q.index.year).max()
            qw = q[q.index <= end]
            am_win = qw.groupby(qw.index.year).max()
            shipped = shipped_return_periods(a.release, hybas)
            conventions = {
                "quantile_full": {rp: empirical_quantile_threshold(am_full, rp) for rp in (2, 5)},
                "quantile_window": {rp: empirical_quantile_threshold(am_win, rp) for rp in (2, 5)},
                "shipped": {rp: shipped[float(rp)] for rp in (2, 5)},
            }
            for conv, thr in conventions.items():
                for rp in (2, 5):
                    m = detect(q, thr[rp], refs, end)
                    rows.append(
                        {
                            "release": a.release,
                            "station": name,
                            "source": "GRRR",
                            "hybas": hybas,
                            "basin_role": role,
                            "basin_label": label,
                            "rp_convention": conv,
                            "rp": rp,
                            "threshold_m3s": thr[rp],
                            "record_end": end.date().isoformat(),
                            **m,
                        }
                    )
        gl = glofas[name].dropna()
        for rp in (2, 5):
            m = detect(gl, cfg["glofas"][rp], refs, end)
            rows.append(
                {
                    "release": "glofas_v4",
                    "station": name,
                    "source": "GloFAS v4",
                    "hybas": "",
                    "basin_role": "used",
                    "basin_label": "the framework's GloFAS series",
                    "rp_convention": "dashboard",
                    "rp": rp,
                    "threshold_m3s": cfg["glofas"][rp],
                    "record_end": end.date().isoformat(),
                    **m,
                }
            )
    df = pd.DataFrame(rows)
    provenance.write_table(
        df,
        f"rescore/npl_{a.release}.csv",
        script=__file__,
        inputs={
            "grrr": BASES[a.release],
            "stations": "results/stations/stations.csv",
            "dhm": f"$AA_DATA_DIR/{DHM_FILE}",
            "glofas_v4": f"$AA_DATA_DIR/{GLOFAS_FILE}",
            "match_window_days": WINDOW_DAYS,
            "event_gap_days": GAP_DAYS,
        },
    )
    pd.set_option("display.width", 250)
    print(df.round(0).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
