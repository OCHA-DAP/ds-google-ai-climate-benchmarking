"""Stage 4b: the timing check on the country test (decision 0013).

The country test (`score.py`) credits a model with a hit when it flags the calendar year the
record holds. This asks of every such hit: were the model's rivers in flood at the time of the
recorded flood? Nothing in `score.py` or its tables changes. The check is reported beside them.

For each hit of the pooled 5-year test (a country and year both the model and the record
flag), and each window width W:

  share in window   of the complete points the model flags in that country and year, the share
                    with a day at or above their own level inside the event's window
                    (spells from `pull_spells.py`)
  in window         that share is at least SHARE

  EM-DAT window     W days before the start of an event to W days after its end, the union over
                    the year's events with people affected. An event with no start day starts on
                    the first of its month; with no end day it ends on the last of its end month.
  CERF window       the 2W days up to the first project approval date, the union over the year's
                    rapid-response applications that were not anticipatory. A year whose only
                    applications were anticipatory is not checked, and is counted as such.

  in place          EM-DAT only. A point counts only when it lies in the admin units the flood
                    names (GAUL 2015 codes, `admin_units.py`) and has a day at or above its
                    level inside that flood's own window. The hit is "in place" when the points
                    that count are at least SHARE of the points the model flags in the country
                    that year. Not checked when a flood of the year names no unit, or a unit
                    GAUL does not hold (`no_units`), or the named units hold no river point
                    (`no_points`). CERF has no record of place (`no_place_record`).
                    The counts behind it are stored, with a second reading beside it: of the
                    river points in the named units, the share in flood inside the window
                    (`in_place_area`). `place_possible` says whether the named units hold enough
                    points for the first rule to be met at all.

  comparisons       the same calculation with the windows (and the place) of a hit moved to the
                    same calendar dates in each other year the model flags in that country
                    that is not an impact year of the record. One comparison is one hit set
                    against one such year, so a year is compared once for every hit of its
                    country, and a country with many hits weighs more. Floods are seasonal, so
                    this is how often the model passes without one of the record's impact
                    years. On CERF a comparison year has no allocation. On EM-DAT it is a year
                    outside the highest years and may still hold a smaller flood: the
                    `_recorded` columns count the comparisons with such a year.

The hits are rebuilt here by `score.py`'s own rule and must equal the pooled counts in
results/impact_eval/impact_stats.csv, or the script stops.

Outputs (results/impact_eval/):
    timing_hits.csv        one row per hit, model and width
    timing_countries.csv   the countries scored, with points and spells at the 5-year level
    flood_share_daily.csv  CHART countries: share of points at or above the 5-year level by day
    timeline_marks.csv     CHART countries: months an EM-DAT flood with people affected started
                           (months, not event records), and CERF approval dates

Usage:
    uv run scripts/impact_eval/score_timing.py --from-blob
    uv run scripts/impact_eval/score_timing.py --countries NPL SOM   # a named subset, recorded as one
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import admin_units
import numpy as np
import pandas as pd
from common import OUT, RESULTS_DIR, YEARS, blob_name, require, sync_from_blob
from score import CERF_FROM, EMDAT_FROM, MODELS, emdat_floods, flag_years

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cerf
import provenance
from paths import RESULTS

import cache

RP = 5
WIDTHS = (30, 60)  # W, days
SHARE = 0.5  # share of the flagged points in flood inside the window for a hit to be "in window"
CHART = ("BGD", "NER", "NGA", "NPL", "SOM", "TCD")  # the framework countries in the country test
CHART_FROM = "2000-01-01"
POOLED = "pooled_within_country_ranks"
MEASURE = {"emdat": "emdat_top_years", "cerf": "cerf_allocation_year"}


def pooled_flags(cy: pd.DataFrame) -> pd.DataFrame:
    """Per record, model, country and year: whether the model flags the year and whether the
    record holds it, by the rule of `score.py`'s pooled rows at RP."""
    pooled = cy[cy.year >= EMDAT_FROM].copy()
    amount = pooled.emdat_affected.copy()
    cols = [f"score_{m}_rp{RP}" for m in MODELS] + ["emdat_affected"]
    for c in cols:
        pooled[c] = pooled.groupby("iso3")[c].rank(pct=True)
    frames = {"emdat": pooled, "cerf": pooled[pooled.year >= CERF_FROM]}
    impact = {
        "emdat": flag_years(pooled.emdat_affected, RP) & (amount > 0),
        "cerf": frames["cerf"].cerf_usd > 0,
    }
    # whether the record holds anything at all that year: a year outside EM-DAT's highest years
    # can still have a flood with people affected
    recorded = {"emdat": amount > 0, "cerf": impact["cerf"]}
    out = []
    for record, d in frames.items():
        for m in MODELS:
            out.append(
                pd.DataFrame(
                    {
                        "iso3": d.iso3,
                        "year": d.year,
                        "record": record,
                        "model": m,
                        "flagged": flag_years(d[f"score_{m}_rp{RP}"], RP),
                        "impact": impact[record],
                        "recorded": recorded[record],
                    }
                )
            )
    return pd.concat(out, ignore_index=True)


def check_against_stats(flags: pd.DataFrame) -> None:
    """The hits rebuilt here are the hits the page reports."""
    st = pd.read_csv(require(RESULTS / RESULTS_DIR / "impact_stats.csv", "run score.py"))
    st = st[(st.variant == "main") & (st.unit == POOLED) & (st.rp == RP)].set_index("measure")
    for record, measure in MEASURE.items():
        f = flags[flags.record == record]
        for m in MODELS:
            got = int((f[f.model == m].flagged & f[f.model == m].impact).sum())
            want = int(st.loc[measure, f"hits_{m}"])
            if got != want:
                raise ValueError(
                    f"{record} {m}: {got} hits rebuilt here, {want} in impact_stats.csv; "
                    "country_year.csv and the committed statistics are not from the same run"
                )


def emdat_events(isos: list[str]) -> pd.DataFrame:
    """iso3, year, start, end of every flood event with people affected, 2000 on, with the GAUL
    codes of the admin units it names (adm1, adm2) and whether those say where it was: it names
    at least one unit and every code it names is in the GAUL 2015 layer."""
    fl = emdat_floods()
    fl = fl[fl.ISO.isin(isos) & fl.year.between(EMDAT_FROM, YEARS[1]) & (fl["Total Affected"] > 0)]
    if fl["Start Month"].isna().any() or fl["End Year"].isna().any():
        raise ValueError("an EM-DAT flood event has no start month or no end year")
    start = pd.to_datetime(
        {"year": fl["Start Year"], "month": fl["Start Month"], "day": fl["Start Day"].fillna(1)}
    )
    end_month = fl["End Month"].fillna(fl["Start Month"])
    last = pd.to_datetime({"year": fl["End Year"], "month": end_month, "day": 1}).dt.days_in_month
    end = pd.to_datetime(
        {"year": fl["End Year"], "month": end_month, "day": fl["End Day"].fillna(last)}
    )
    if (end < start).any():
        bad = fl[end < start][["ISO", "year"]].drop_duplicates().values.tolist()
        raise ValueError(f"EM-DAT events that end before they start: {bad}")
    known = pd.read_csv(cache.blob(admin_units.blob_path("codes.csv")))
    known = {k: set(known[f"{k}_code"]) for k in ("adm1", "adm2")}
    units = [json.loads(v) if isinstance(v, str) else [] for v in fl["Admin Units"]]
    codes = {
        k: [tuple(int(u[f"{k}_code"]) for u in us if f"{k}_code" in u) for us in units]
        for k in known
    }
    has = [
        bool(a1 or a2) and set(a1) <= known["adm1"] and set(a2) <= known["adm2"]
        for a1, a2 in zip(codes["adm1"], codes["adm2"], strict=True)
    ]
    return pd.DataFrame(
        {
            "iso3": fl.ISO.values,
            "year": fl.year.values,
            "start": start.values,
            "end": end.values,
            "adm1": codes["adm1"],
            "adm2": codes["adm2"],
            "has_units": has,
        }
    )


def cerf_applications(isos: list[str]) -> pd.DataFrame:
    """iso3, year, approved, aa of every rapid-response flood application, 2006 on."""
    ap = pd.read_csv(require(OUT / "cerf_rr_flood_applications.csv", "run countries.py"))
    ap = ap[ap.countryCode.isin(isos) & ap.year.between(CERF_FROM, YEARS[1])]
    approved = pd.to_datetime(ap.firstProjectApprovedDate)
    if approved.isna().any():
        raise ValueError("a CERF application has no first project approval date")
    return pd.DataFrame(
        {
            "iso3": ap.countryCode.values,
            "year": ap.year.values,
            "approved": approved.values,
            "aa": ap.aa.values,
        }
    )


def windows(
    record: str, iso3: str, year: int, w: int, ev: pd.DataFrame, ap: pd.DataFrame
) -> list[tuple]:
    """The event windows of a country-year. Empty for a CERF year with anticipatory applications only."""
    d = pd.Timedelta(days=w)
    if record == "emdat":
        e = ev[(ev.iso3 == iso3) & (ev.year == year)]
        if e.empty:
            raise ValueError(
                f"{iso3} {year}: an EM-DAT impact year with no event with people affected"
            )
        return [(s - d, t + d) for s, t in zip(e.start, e.end, strict=False)]
    a = ap[(ap.iso3 == iso3) & (ap.year == year)]
    if a.empty:
        raise ValueError(f"{iso3} {year}: a CERF year with no application")
    return [(t - 2 * d, t) for t in a[~a.aa].approved]


class Country:
    """A country's flagged points per model and year, and its spells at RP."""

    def __init__(self, iso3: str):
        self.iso3 = iso3
        ag = pd.read_parquet(require(OUT / "agreement" / f"{iso3}.parquet", "run pull.py"))
        ids = pd.Index(ag[ag.complete].gauge_id)
        self.n_points = len(ids)
        py = pd.read_parquet(require(OUT / "point_year" / f"{iso3}.parquet", "run pull.py"))
        py = py[py.gauge_id.isin(ids)]
        sp = pd.read_parquet(require(OUT / "spells" / f"{iso3}.parquet", "run pull_spells.py"))
        sp = sp[sp.rp == RP]
        if not set(sp.gauge_id) <= set(ids):
            raise ValueError(
                f"{iso3}: spells for points that are not complete points of the country"
            )
        adm = pd.read_parquet(require(OUT / "points_admin.parquet", "run admin_units.py"))
        adm = adm.set_index("gauge_id")
        if not ids.isin(adm.index).all():
            raise ValueError(f"{iso3}: complete points that admin_units.py has not placed")
        self.adm = {
            k: adm[f"{k}_code"].reindex(ids).fillna(-1).astype(int).values for k in ("adm1", "adm2")
        }
        self.flagged, self.spells = {}, {}
        for m in MODELS:
            f = py[py[f"flag_{m}_rp{RP}"] == 1]
            self.flagged[m] = {int(y): ids.get_indexer(g.gauge_id) for y, g in f.groupby("year")}
            s = sp[sp.model == m]
            self.spells[m] = (
                ids.get_indexer(s.gauge_id),
                s.start.values.astype("datetime64[D]"),
                s.end.values.astype("datetime64[D]"),
            )
            # pull_spells.py checked this point-year by point-year; this is the same statement in total
            if set(np.unique(self.spells[m][0])) != set(
                np.unique(np.concatenate(list(self.flagged[m].values()) or [np.array([], int)]))
            ):
                raise ValueError(
                    f"{iso3} {m}: the points with a spell are not the points with a flagged year"
                )

    def share(self, model: str, year: int, wins: list[tuple]) -> tuple[int, float]:
        """(points flagged that year, share of them with a spell day inside a window)."""
        pts = self.flagged[model].get(year)
        if pts is None or len(pts) == 0:
            raise ValueError(f"{self.iso3} {year} {model}: a flagged year with no flagged point")
        g, s, e = self.spells[model]
        inside = np.zeros(len(g), bool)
        for a, b in wins:
            inside |= (s <= np.datetime64(b, "D")) & (e >= np.datetime64(a, "D"))
        return len(pts), float(np.isin(pts, g[inside]).mean())

    def place(self, model: str, year: int, events: list[tuple]) -> dict:
        """Counts for the place check. events: (window start, window end, adm1 codes, adm2 codes).
        A point is in flood for an event when it lies in that event's units and has a spell day
        inside that event's window; one event's place is never paired with another's dates."""
        g, s, e = self.spells[model]
        in_units, in_flood = np.zeros(self.n_points, bool), np.zeros(self.n_points, bool)
        for a, b, k1, k2 in events:
            units = np.isin(self.adm["adm1"], k1) | np.isin(self.adm["adm2"], k2)
            wet = np.zeros(self.n_points, bool)
            wet[g[(s <= np.datetime64(b, "D")) & (e >= np.datetime64(a, "D"))]] = True
            in_units |= units
            in_flood |= units & wet
        flagged = np.zeros(self.n_points, bool)
        flagged[self.flagged[model][year]] = True
        return {
            "n_place": int(in_units.sum()),
            "n_flagged_place": int((flagged & in_units).sum()),
            "n_place_in_flood": int(in_flood.sum()),
            "n_flagged_place_in_flood": int((flagged & in_flood).sum()),
            "n_flagged": int(flagged.sum()),
        }

    def daily_share(self, model: str) -> pd.Series:
        days = pd.date_range(f"{YEARS[0]}-01-01", f"{YEARS[1]}-12-31")
        _g, s, e = self.spells[model]
        d0 = np.datetime64(days[0], "D")
        step = np.zeros(len(days) + 1)
        np.add.at(step, (s - d0).astype(int), 1)
        np.add.at(step, (e - d0).astype(int) + 1, -1)
        return pd.Series(np.cumsum(step)[:-1] / self.n_points, index=days)


PLACE_COUNTS = ("n_place", "n_flagged_place", "n_place_in_flood", "n_flagged_place_in_flood")


def in_place(k: dict) -> tuple[int, int]:
    """(the rule: flagged points in the named units and in flood there, of all flagged points;
    the second reading: points of the named units in flood there, of all their points)."""
    return (
        int(k["n_flagged_place_in_flood"] >= SHARE * k["n_flagged"]),
        int(k["n_place_in_flood"] >= SHARE * k["n_place"]),
    )


def place_columns(
    c: Country,
    record: str,
    model: str,
    year: int,
    w: int,
    others: list[int],
    rec: set[int],
    ev: pd.DataFrame,
) -> dict:
    if record == "cerf":
        return {"place_state": "no_place_record"}
    e = ev[(ev.iso3 == c.iso3) & (ev.year == year)]
    if not e.has_units.all():
        return {"place_state": "no_units"}
    d = pd.Timedelta(days=w)

    def events(shift: int) -> list[tuple]:
        o = pd.DateOffset(years=shift)
        return [(r.start - d + o, r.end + d + o, r.adm1, r.adm2) for r in e.itertuples()]

    k = c.place(model, year, events(0))
    if k["n_place"] == 0:
        return {"place_state": "no_points"}
    rule, area = in_place(k)
    moved = [(y, in_place(c.place(model, y, events(y - year)))) for y in others]
    return {
        "place_state": "checked",
        **{name: k[name] for name in PLACE_COUNTS},
        "place_possible": int(k["n_place"] >= SHARE * k["n_flagged"]),
        "in_place": rule,
        "in_place_area": area,
        "baseline_in_place": sum(m[0] for _, m in moved),
        "baseline_in_place_area": sum(m[1] for _, m in moved),
        "baseline_in_place_area_recorded": sum(m[1] for y, m in moved if y in rec),
    }


def score_country(
    c: Country, flags: pd.DataFrame, ev: pd.DataFrame, ap: pd.DataFrame
) -> list[dict]:
    rows = []
    f = flags[flags.iso3 == c.iso3]
    for (record, model), d in f.groupby(["record", "model"]):
        hits = d[d.flagged & d.impact].year.astype(int).tolist()
        others = d[d.flagged & ~d.impact].year.astype(int).tolist()
        rec = set(d[d.flagged & ~d.impact & d.recorded].year.astype(int))
        for year in hits:
            for w in WIDTHS:
                base = {
                    "iso3": c.iso3,
                    "year": year,
                    "record": record,
                    "model": model,
                    "width_days": w,
                }
                wins = windows(record, c.iso3, year, w, ev, ap)
                if not wins:  # CERF: anticipatory applications only
                    rows.append({**base, "checked": 0})
                    continue
                n, share = c.share(model, year, wins)
                moved = [
                    (
                        y,
                        c.share(
                            model,
                            y,
                            [
                                (
                                    a + pd.DateOffset(years=y - year),
                                    b + pd.DateOffset(years=y - year),
                                )
                                for a, b in wins
                            ],
                        )[1],
                    )
                    for y in others
                ]
                rows.append(
                    {
                        **base,
                        "checked": 1,
                        "n_flagged_points": n,
                        "share_in_window": share,
                        "in_window": int(share >= SHARE),
                        "baseline_years": len(moved),
                        "baseline_in_window": int(sum(s >= SHARE for _, s in moved)),
                        "baseline_years_recorded": sum(y in rec for y in others),
                        "baseline_in_window_recorded": int(
                            sum(s >= SHARE for y, s in moved if y in rec)
                        ),
                        **place_columns(c, record, model, year, w, others, rec, ev),
                    }
                )
    return rows


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--countries",
        nargs="*",
        help="score this subset only; the tables record that they are a subset",
    )
    p.add_argument(
        "--from-blob",
        action="store_true",
        help="fetch the per-country files from the project blob first",
    )
    a = p.parse_args()

    cy = pd.read_csv(require(OUT / "country_year.csv", "run score.py"))
    scored = sorted(cy.iso3.unique())
    flags = pooled_flags(cy)
    check_against_stats(flags)
    isos = a.countries or scored
    unknown = sorted(set(isos) - set(scored))
    if unknown:
        raise ValueError(f"not countries of the country test: {unknown}")
    if a.from_blob:
        for kind in ("point_year", "agreement", "spells"):
            sync_from_blob(kind, isos)
    missing = [i for i in isos if not (OUT / "spells" / f"{i}.parquet").exists()]
    if missing:
        raise FileNotFoundError(
            f"pull_spells.py has not run for {missing}; run it, or pass --from-blob"
        )

    ev, ap = emdat_events(scored), cerf_applications(scored)
    rows, countries, daily = [], [], []
    for iso3 in isos:
        c = Country(iso3)
        rows += score_country(c, flags, ev, ap)
        countries.append(
            {
                "iso3": iso3,
                "n_points": c.n_points,
                **{f"spells_{m}": len(c.spells[m][0]) for m in MODELS},
            }
        )
        if iso3 in CHART:
            d = pd.DataFrame({m: c.daily_share(m) for m in MODELS})[CHART_FROM:]
            d = d[(d > 0).any(axis=1)].round(4)
            daily.append(
                d.rename_axis("date")
                .reset_index()
                .assign(iso3=iso3, date=lambda x: x.date.dt.strftime("%Y-%m-%d"))
            )
    if not a.countries and set(CHART) - set(isos):
        raise ValueError(
            f"chart countries not in the country test: {sorted(set(CHART) - set(isos))}"
        )
    hits = pd.DataFrame(rows)
    whole = [
        "n_flagged_points",
        "in_window",
        "baseline_years",
        "baseline_in_window",
        "place_possible",
        "in_place",
        "in_place_area",
        "baseline_in_place",
        "baseline_in_place_area",
        "baseline_years_recorded",
        "baseline_in_window_recorded",
        "baseline_in_place_area_recorded",
    ]
    for col in [*whole, *PLACE_COUNTS]:
        hits[col] = hits[col].astype("Int64")
    chart = [i for i in isos if i in CHART]
    months = ev[ev.iso3.isin(chart)].assign(date=lambda x: x.start.dt.strftime("%Y-%m-01"))
    marks = pd.concat(
        [
            months[["iso3", "date"]].drop_duplicates().assign(kind="emdat_flood_start_month"),
            ap[ap.iso3.isin(chart)].assign(
                date=lambda x: x.approved.dt.strftime("%Y-%m-%d"),
                kind=lambda x: np.where(x.aa, "cerf_anticipatory", "cerf_rapid_response"),
            )[["iso3", "date", "kind"]],
        ],
        ignore_index=True,
    ).sort_values(["iso3", "date", "kind"])

    inputs = {
        "spells": blob_name("spells") + "/ (pull_spells.py)",
        "admin_units": admin_units.blob_path("") + " (FAO GAUL 2015 level 2, admin_units.py)",
        "emdat_snapshot": cache.emdat_vintage(),
        "cerf_feed": cerf.FEED_DATE,
        "return_period": RP,
        "widths_days": list(WIDTHS),
        "share_for_in_window": SHARE,
        "countries_scored": len(isos),
        "countries_of_the_test": len(scored),
    }
    w = lambda df, name: provenance.write_table(
        df, f"{RESULTS_DIR}/{name}", script=__file__, inputs=inputs
    )
    w(hits, "timing_hits.csv")
    w(pd.DataFrame(countries), "timing_countries.csv")
    # a named subset may hold no chart country: the table is then empty, and the site build says so
    shares = (
        pd.concat(daily, ignore_index=True)
        if daily
        else pd.DataFrame(columns=["iso3", "date", *MODELS])
    )
    w(shares[["iso3", "date", *MODELS]], "flood_share_daily.csv")
    w(marks, "timeline_marks.csv")

    ok = hits[hits.checked == 1]
    show = ok.groupby(["record", "model", "width_days"]).agg(
        hits=("in_window", "size"),
        in_window=("in_window", "sum"),
        baseline_years=("baseline_years", "sum"),
        baseline_in_window=("baseline_in_window", "sum"),
    )
    print(f"{len(isos)} of {len(scored)} countries")
    print(show.to_string())
    print("not checked (anticipatory only):", int((hits.checked == 0).sum() / len(WIDTHS)))
    em = ok[ok.record == "emdat"]
    states = em.groupby(["model", "width_days"]).place_state.value_counts().unstack(fill_value=0)
    print(states.to_string())
    cols = [
        "place_possible",
        "in_place",
        "in_place_area",
        "baseline_in_place",
        "baseline_in_place_area",
    ]
    print(em[em.place_state == "checked"].groupby(["model", "width_days"])[cols].sum().to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
