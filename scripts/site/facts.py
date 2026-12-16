"""Every number and every checked statement the site uses, computed from results/ and reference/.

`build()` returns the facts (a nested dict the templates read) and the checks (`checks.py`).
One function per section of the site. A function reads its tables through `load`, puts the
numbers the prose needs into a dict, and registers each qualitative statement the prose makes
as a named check. Nothing is typed here that a table could give: a number in this file is a
threshold of the reading (what counts as "holds", "close", "material"), and is named.
"""

from __future__ import annotations

import statistics

import load
from checks import Checks
from load import integer, num, one, opt, rows, where

HOLDS = 0.95  # seasonal-peak rank correlation at which the reanalysis is taken to stand in for the reforecast
WEAK = 0.90
NIGERIA_TEST = "Nigeria, benchmark gauge test"
SOM_STATIONS = ["dollow", "luuq", "bardheere", "bualle", "belet_weyne", "bulo_burti", "jowhar"]
JUBA = {"dollow", "luuq", "bardheere", "bualle"}


def title(st: str) -> str:
    return st.replace("_", " ").title()


# ------------------------------------------------------------------------------------ meta
def meta() -> dict:
    m = load.manifest()
    written = sorted({e["written"] for e in m.values()})
    commits = sorted({e["commit"] for e in m.values()})
    snap = {e["inputs"].get("emdat_snapshot") for e in m.values()} - {None}
    feed = {e["inputs"].get("cerf_feed") for e in m.values()} - {None}
    if len(snap) != 1 or len(feed) != 1:
        raise ValueError(
            f"results were computed from more than one EM-DAT snapshot or CERF feed: {snap}, {feed}"
        )
    return {
        "updated": written[-1],
        "first_written": written[0],
        "commits": commits,
        "dirty": any(c.endswith("+dirty") for c in commits),
        "n_files": len(m),
        "emdat_snapshot": snap.pop(),
        "cerf_feed": feed.pop(),
        # the day the documents and repositories behind reference/ were read (their pinned commits)
        "sources_read": load.ref("sources")["read_on"].isoformat(),
    }


# ------------------------------------------------------------------------------------ coverage
def coverage(C: Checks) -> dict:
    t = load.js("coverage/totals.json")
    rel = load.js("coverage/releases.json")
    co = rows("coverage/countries.csv")
    miss = rows("coverage/missing_by_country.csv")
    samp = rows("coverage/nan_sample.csv")
    countries = [
        {
            "iso": r["iso"],
            "country": r["country"],
            "basins": integer(r["basins"]),
            "with_prediction": integer(r["with_prediction"]),
            "missing": integer(r["missing"]),
            "flood": r["flood"] == "True",
        }
        for r in co
    ]
    incomplete = [c for c in countries if c["missing"]]
    by = [
        {
            "iso": r["iso"],
            "country": r["country"] or "outside every country polygon",
            "n": integer(r["basins_without_prediction"]),
        }
        for r in miss
    ]
    if sum(b["n"] for b in by) != t["missing"]:
        raise ValueError("missing_by_country.csv does not add up to the total without predictions")
    north = [b for b in by if b["iso"] in ("CAN", "GRL", "USA", "RUS")]
    chunks = {r["chunk_start"]: r for r in samp}  # a chunk can be drawn twice; count it once
    holed = [r for r in chunks.values() if num(r["reanalysis_nan_pct"]) > 0]
    out = {
        **t,
        "countries": countries,
        "max_basins": max(c["basins"] for c in countries),
        "incomplete": incomplete,
        "missing_by": by,
        "missing_north": sum(b["n"] for b in north),
        "missing_north_names": [b["country"] for b in north],
        "missing_no_country": sum(b["n"] for b in by if not b["iso"]),
        "missing_elsewhere": [b for b in by if b["iso"] and b not in north],
        "sample_draws": len(samp),
        "sample_chunks": len(chunks),
        "sample_basins": sum(integer(r["chunk_basins"]) for r in chunks.values()),
        "sample_countries": len({r["iso"] for r in samp}),
        "holed_chunks": len(holed),
        "holed_basins": sum(integer(r["reanalysis_nan_basins"]) for r in holed),
        "holed_max_pct": max((num(r["reanalysis_nan_pct"]) for r in holed), default=0.0),
        "holed_first": min((r["reanalysis_nan_first_day"] for r in holed), default=""),
        "holed_last": max((r["reanalysis_nan_last_day"] for r in holed), default=""),
        "holed_largest_km2": max(
            (num(r["reanalysis_nan_largest_basin_km2"]) for r in holed), default=0.0
        ),
        "holed_isos": sorted({r["iso"] for r in samp if num(r["reanalysis_nan_pct"]) > 0}),
        "sample": [
            {
                "iso": iso,
                "chunks": len(g),
                "basins": sum(integer(r["chunk_basins"]) for r in g),
                "ra": max(num(r["reanalysis_nan_pct"]) for r in g),
                "rf": max(num(r["reforecast_nan_pct"]) for r in g),
                "holed": sum(integer(r["reanalysis_nan_basins"]) for r in g),
                "allnan": sum(integer(r["reanalysis_allnan_basins"]) for r in g),
            }
            for iso in sorted({r["iso"] for r in samp})
            for g in [where(samp, iso=iso)]
        ],
        "r23": rel["2023"],
        "r26": rel["2026"],
        "identity": rel["identity"],
    }
    C.add(
        "coverage_every_portfolio_country_has_basins",
        all(c["with_prediction"] > 0 for c in countries),
        "every portfolio country has basins with predictions",
    )
    C.add(
        "coverage_reforecast_has_no_gaps",
        all(num(r["reforecast_nan_pct"]) == 0 for r in samp),
        "no missing value in the reforecast store in any sampled chunk",
    )
    C.add(
        "coverage_no_basin_is_all_missing",
        all(
            integer(r["reanalysis_allnan_basins"]) == 0
            and integer(r["reforecast_allnan_basins"]) == 0
            for r in samp
        ),
        "no sampled basin is missing entirely",
    )
    C.add(
        "coverage_reanalysis_has_gaps",
        len(holed) > 0,
        "some sampled chunks of the reanalysis store hold missing values",
    )
    C.add(
        "coverage_drawn_basins_have_no_gap",
        all(r["this_basin_has_nan"] == "False" for r in samp),
        "none of the basins drawn for the sample has a gap itself (the gaps are in neighbours within the chunk)",
    )
    C.add(
        "coverage_gaps_end_before_2000",
        out["holed_last"] < "2000-01-01",
        "every gap found ends before 2000",
    )
    C.add(
        "coverage_identity_holds",
        rel["identity"]["issue_days_equal"] == rel["identity"]["issue_days_checked"],
        "lead 0 equals the reanalysis on every issue day checked",
    )
    C.add(
        "coverage_no_return_period_gaps",
        rel["2026"]["return_period_gaps"] == 0,
        "the release's return-period table has no gaps",
    )
    return out


# ------------------------------------------------------------------------------------ stations
def stations(C: Checks) -> dict:
    t = rows("stations/stations.csv")
    flows = rows("stations/grdc_flows.csv")
    used = where(t, role="used")
    rec = where(t, role="recorded")

    def row(r):
        return {
            "station": r["station"],
            "framework": r["framework"],
            "basis": r["basis"],
            "role": r["role"],
            "label": r["label"],
            "hybas": r["hybas"],
            "basin_km2": num(r["basin_km2"]),
            "ref_kind": r["ref_kind"],
            "ref_km2": num(r["ref_km2"]),
            "ref_km2_source": r["ref_km2_source"],
            "ratio": num(r["ratio"]),
            "pct": 100 * (num(r["ratio"]) - 1),
            "verdict": r["verdict"],
            "reason": r["reason"],
            "relation": r["relation"],
            "containing": r["containing"],
            "containing_km2": opt(r["containing_km2"]),
            "outlet_km": num(r["outlet_km"]),
            "same_as_rule": r["same_as_rule"] == "True",
            "head_inflows": r["head_inflows"],
            "slug": slug(r["station"]),
            "rp2": num(r["rp2_m3s"]),
            "ref": (num(r["ref_lat"]), num(r["ref_lon"])),
            "outlet": (num(r["outlet_lat"]), num(r["outlet_lon"])),
            "gauge": None
            if load.blank(r["gauge_lat"])
            else (num(r["gauge_lat"]), num(r["gauge_lon"])),
            "gauge_source": r["gauge_source"],
            "cell": None if load.blank(r["cell_lat"]) else (num(r["cell_lat"]), num(r["cell_lon"])),
            "cell_km2": opt(r["cell_km2"]),
        }

    U = [row(r) for r in used]
    R = [row(r) for r in rec]
    by_name = {u["station"]: u for u in U}
    for u in U:
        u["recorded"] = [x for x in R if x["station"] == u["station"]]
    fw = [u for u in U if u["basis"] == "framework"]
    cell = [u for u in U if u["basis"] == "cell"]
    gauge = [u for u in U if u["basis"] == "gauge"]
    differs = [
        u
        for u in U
        if u["basis"] != "framework"
        and u["recorded"]
        and not any(x["hybas"] == u["hybas"] for x in u["recorded"])
    ]
    f = lambda comp, st: num(one(flows, "GRDC flow", comparison=comp, station=st)["mean_m3s"])
    lok = {
        "common_days_onitsha": integer(
            one(flows, comparison="Lokoja, Onitsha", station="Lokoja")["n_days"]
        ),
        "lokoja_vs_onitsha": f("Lokoja, Onitsha", "Lokoja"),
        "onitsha": f("Lokoja, Onitsha", "Onitsha"),
        "common_days_baro": integer(
            one(flows, comparison="Lokoja, Baro, Makurdi", station="Lokoja")["n_days"]
        ),
        "lokoja_vs_baro": f("Lokoja, Baro, Makurdi", "Lokoja"),
        "baro": f("Lokoja, Baro, Makurdi", "Baro"),
        "makurdi": f("Lokoja, Baro, Makurdi", "Makurdi"),
    }
    lok["times_baro"] = lok["lokoja_vs_baro"] / lok["baro"]
    cha = by_name["Chatara (Koshi)"]
    out = {
        "used": U,
        "recorded": R,
        "by_name": by_name,
        "n": len(U),
        "n_ok": sum(u["verdict"] == "ok" for u in U),
        "checks": [u for u in U if u["verdict"] == "check"],
        "fails": [u for u in U if u["verdict"] == "fail"],
        "n_framework": len(fw),
        "n_framework_with_cell": sum(u["ref_kind"].startswith("the framework") for u in fw),
        "n_framework_rule_agrees": sum(u["same_as_rule"] for u in fw),
        "n_cell": len(cell),
        "n_gauge": len(gauge),
        "n_trigger": sum(u["framework"] != NIGERIA_TEST for u in U),
        "n_grdc": sum(u["framework"] == NIGERIA_TEST for u in U),
        "differs_from_recorded": differs,
        "max_pct_ok": max(abs(u["pct"]) for u in U),
        "lokoja": lok,
        "chatara": cha,
        "chatara_spoke": cha["recorded"][0],
        "ndjamena": by_name["N'Djamena (Chari)"],
        "frameworks": list(dict.fromkeys(u["framework"] for u in U)),
    }
    C.add(
        "stations_none_fails", not out["fails"], "no station in use fails the drainage-area check"
    )
    C.add(
        "stations_framework_basins_agree_with_rule",
        out["n_framework_rule_agrees"] == len(fw),
        "for every station whose basin is the framework's own, the rule applied at its reference point lands on the same basin",
    )
    C.add(
        "stations_lokoja_carries_combined_flow",
        lok["times_baro"] > 2 and abs(lok["lokoja_vs_onitsha"] / lok["onitsha"] - 1) < 0.15,
        "observed mean flow at Lokoja is more than twice Baro's above the confluence and within 15% of Onitsha's below it",
    )
    C.add(
        "stations_chatara_differs_from_spoke",
        cha["recorded"]
        and cha["recorded"][0]["hybas"] != cha["hybas"]
        and "flows into the basin used" in cha["recorded"][0]["relation"],
        "the basin the Nepal spoke records for Chatara is one polygon upstream of the basin the GloFAS cell falls in",
    )
    C.add(
        "stations_checks_are_grdc",
        all(u["framework"] == NIGERIA_TEST for u in out["checks"]),
        "every station marked check is one of the Nigerian GRDC stations, none a framework trigger station",
    )
    return out


def slug(name: str) -> str:
    import re

    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


# ------------------------------------------------------------------------------------ proxy
def lead_ok(by_lead: dict[int, dict]) -> int:
    """The largest lead L such that the seasonal-peak rank correlation is at least HOLDS at
    every lead from 1 to L; 0 when it fails at lead 1."""
    ok = 0
    for lead in sorted(by_lead):
        if num(by_lead[lead]["peak_rho"]) >= HOLDS:
            ok = lead
        else:
            break
    return ok


def proxy(C: Checks) -> dict:
    t = rows("proxy/proxy_check.csv")
    fw_ref = load.ref("frameworks")
    keys = list(dict.fromkeys((r["station"], r["season"]) for r in t))
    table = []
    for st, season in keys:
        by = {integer(r["lead"]): r for r in t if r["station"] == st and r["season"] == season}
        if sorted(by) != list(range(1, 11)):
            raise ValueError(f"proxy check: {st} {season} does not have leads 1 to 10")
        r7 = by[7]
        table.append(
            {
                "station": st,
                "season": season,
                "label": st + (f", {season}" if season else ""),
                "framework": by[1]["framework"],
                "subhybas": by[1]["subhybas"],
                "rho": {L: num(by[L]["peak_rho"]) for L in by},
                "ratio": {L: opt(by[L]["ratio_above_rp2"]) for L in by},
                "lo7": num(r7["peak_rho_p05"]),
                "hi7": num(r7["peak_rho_p95"]),
                "n7": integer(r7["n_days_above_rp2"]),
                "lead_ok": lead_ok(by),
            }
        )
    hold7 = [r for r in table if r["rho"][7] >= HOLDS]
    fail7 = [r for r in table if r["rho"][7] < HOLDS]
    get = lambda st, season="": next(
        r for r in table if r["station"] == st and r["season"] == season
    )
    nga = [r for r in table if r["framework"] == "Nigeria 2026 action"]
    trib = next(r for r in nga if "tributary" in r["station"])
    main = [r for r in nga if r is not trib]
    som = [r for r in table if r["framework"] == "Somalia"]
    cha, chi, ako = get("Chatara (Koshi)"), get("Chisapani (Karnali)"), get("Akokoro G5196 (Teso)")
    # each framework's stations against the leads it fires at (reference/frameworks.toml)
    groups = [
        ("nga-2026", "Nigeria 2026", ["Nigeria 2026 action"], "GRRR action, GloFAS readiness"),
        ("som", "Somalia", ["Somalia"], "GRRR and GloFAS v5 by window"),
        ("npl-2025", "Nepal 2025", ["Nepal 2025 readiness"], "GloFAS readiness, DHM action"),
        ("tcd-2025", "Chad 2025", ["Chad 2025"], "GloFAS, both windows"),
        (
            "bgd-2025",
            "Bangladesh 2025",
            ["Bangladesh 2025", "Bangladesh 2025 action"],
            "GloFAS readiness, FFWC action",
        ),
        ("ner-2025", "Niger 2025", ["Niger 2025"], "observed gauge, no forecast"),
        ("uga", "Uganda (in development)", ["Uganda dev"], "GloFAS, Teso zone"),
    ]
    leads = []
    for key, name, fws, note in groups:
        sts = [r for r in table if r["framework"] in fws]
        if not sts:
            raise ValueError(f"proxy check has no station for {name}")
        lo, hi = min(r["lead_ok"] for r in sts), max(r["lead_ok"] for r in sts)
        weakest = min(sts, key=lambda r: r["lead_ok"])
        ref = fw_ref[key]
        act = ref["action_lead_days"]["value"] if "action_lead_days" in ref else None
        ready = ref["readiness_lead_days"]["value"] if "readiness_lead_days" in ref else None
        leads.append(
            {
                "framework": name,
                "note": note,
                "n_stations": len({r["station"] for r in sts}),
                "lo": lo,
                "hi": hi,
                "weakest": weakest["label"],
                "action": act,
                "readiness": ready,
                "action_covered": None
                if act is None
                else ("all" if act <= lo else ("some" if act <= hi else "none")),
            }
        )
    L = {g["framework"]: g for g in leads}
    out = {
        "table": table,
        "n": len(table),
        "n_hold7": len(hold7),
        "fail7": fail7,
        "leads": leads,
        "by_framework": L,
        "main_ratio5": (min(r["ratio"][5] for r in main), max(r["ratio"][5] for r in main)),
        "main_ratio7": (min(r["ratio"][7] for r in main), max(r["ratio"][7] for r in main)),
        "main_rho7": (min(r["rho"][7] for r in main), max(r["rho"][7] for r in main)),
        "main_rho10": (min(r["rho"][10] for r in main), max(r["rho"][10] for r in main)),
        "n_main": len(main),
        "trib": trib,
        "som_n": len(som),
        "som_hold7": sum(r["rho"][7] >= HOLDS for r in som),
        "som_rho7": (min(r["rho"][7] for r in som), max(r["rho"][7] for r in som)),
        "chatara": cha,
        "chisapani": chi,
        "akokoro": ako,
        "first_issue_year": 2016,
        "holds": HOLDS,
    }
    others = [
        get("N'Djamena (Chari)"),
        get("Bahadurabad (Jamuna)"),
        get("Mawa (Padma)"),
        get("Niamey (Niger)", "local flood"),
        get("Niamey (Niger)", "Guinean flood"),
    ]
    out["others_min_rho7"] = min(r["rho"][7] for r in others)
    C.add(
        "proxy_main_stem_holds_to_7",
        all(r["rho"][7] >= HOLDS for r in main),
        "every Benue main-stem gauge keeps seasonal-peak rank correlation at or above 0.95 at lead 7",
    )
    C.add(
        "proxy_somalia_holds_to_7",
        out["som_hold7"] == len(som),
        "every Somalia station-season keeps it at lead 7",
    )
    C.add(
        "proxy_others_hold_to_7",
        out["others_min_rho7"] >= HOLDS,
        "N'Djamena, Bahadurabad, Mawa and Niamey keep it at lead 7",
    )
    C.add(
        "proxy_fail_list",
        {r["label"] for r in fail7} == {trib["label"], cha["label"], chi["label"], ako["label"]},
        "the rows under 0.95 at lead 7 are the Nigeria tributary gauge, Chatara, Chisapani and Akokoro",
    )
    C.add(
        "proxy_tributary_loses_rank_early",
        trib["rho"][3] < WEAK and trib["ratio"][7] < 0.8,
        "the Nigeria tributary gauge is under 0.90 by lead 3 and its reforecast runs under 0.8 of the reanalysis at lead 7",
    )
    C.add(
        "proxy_nepal_fails_on_rank_not_magnitude",
        cha["rho"][7] < 0.7
        and chi["rho"][7] < 0.7
        and abs(cha["ratio"][7] - 1) < 0.05
        and abs(chi["ratio"][7] - 1) < 0.05
        and cha["lo7"] < 0
        and chi["lo7"] < 0,
        "Chatara and Chisapani lose rank by lead 7, with intervals reaching below zero, while the magnitude ratio stays within 5% of 1",
    )
    C.add(
        "proxy_nepal_usable_to_2",
        cha["lead_ok"] == 2 and chi["lead_ok"] == 2,
        "in Nepal the reanalysis stands in to lead 2",
    )
    C.add(
        "proxy_benue_drift",
        out["main_ratio5"][1] < 0.97 and out["main_ratio7"][1] < 0.92,
        "on the Benue main stem the reforecast runs below the reanalysis on days above the 2-year level at leads 5 and 7",
    )
    C.add(
        "proxy_akokoro_just_short",
        WEAK <= ako["rho"][7] < HOLDS,
        "Akokoro is between 0.90 and 0.95 at lead 7",
    )
    C.add(
        "proxy_chad_bangladesh_cover_action",
        all(L[k]["action_covered"] == "all" for k in ("Chad 2025", "Bangladesh 2025")),
        "for Chad and Bangladesh the reanalysis holds at the action lead at every station",
    )
    C.add(
        "proxy_niger_has_no_forecast_lead",
        L["Niger 2025"]["action"] is None and L["Niger 2025"]["readiness"] is None,
        "the reference records no forecast lead for Niger, whose trigger is an observed level",
    )
    C.add(
        "proxy_nepal_readiness_not_covered",
        L["Nepal 2025"]["readiness"] > L["Nepal 2025"]["hi"],
        "Nepal's readiness lead is beyond the leads where the reanalysis holds",
    )
    return out


# ------------------------------------------------------------------------------------ Somalia
def somalia(C: Checks) -> dict:
    s23, s26, sv5, pub = (
        rows(f"rescore/som_{k}.csv") for k in ("2023", "2026", "glofas_v5", "published")
    )
    corr, eps = [], []
    for st in SOM_STATIONS:
        for season in ("gu", "deyr"):
            a, b, v, p = (
                one(t, "Somalia correlation", block="correlation", station=st, season=season)
                for t in (s23, s26, sv5, pub)
            )
            corr.append(
                {
                    "station": title(st),
                    "season": season.title(),
                    "river": "Juba" if st in JUBA else "Shabelle",
                    "pub": num(p["daily_rho_ref"]),
                    "lag_pub": integer(p["best_lag_ref"]),
                    # the 2023 bucket with the lag counted in rows of the gauge record, as the
                    # spoke counts it: what the published column is checked against
                    "g23_rows": num(a["daily_rho_ref_rowshift"]),
                    "v5": num(v["daily_rho_ref"]),
                    "g23": num(a["daily_rho_ref"]),
                    "g26": num(b["daily_rho_ref"]),
                    "lag_v5": integer(v["best_lag_ref"]),
                    "lag23": integer(a["best_lag_ref"]),
                    "lag26": integer(b["best_lag_ref"]),
                    # a best lag at the edge of the range searched is a bound, not a measured lag
                    "edge_v5": integer(v["lag_ref_at_bound"]) == 1,
                    "edge23": integer(a["lag_ref_at_bound"]) == 1,
                    "edge26": integer(b["lag_ref_at_bound"]) == 1,
                    "lag_own_v5": integer(v["best_lag_own"]),
                    "lag_own23": integer(a["best_lag_own"]),
                    "lag_own26": integer(b["best_lag_own"]),
                    "own_edge": any(integer(t["lag_own_at_bound"]) == 1 for t in (a, b, v)),
                    "own_v5": num(v["daily_rho_own"]),
                    "own23": num(a["daily_rho_own"]),
                    "own26": num(b["daily_rho_own"]),
                    "peak_v5": num(v["peak_rho_own"]),
                    "peak23": num(a["peak_rho_own"]),
                    "peak26": num(b["peak_rho_own"]),
                }
            )
        ev5 = one(sv5, "Somalia episodes", block="episodes", station=st, model_rp="3")
        a_s, b_s, b_d = (
            one(
                t,
                "Somalia episodes",
                block="episodes",
                station=st,
                model_rp="3",
                rp_convention=conv,
            )
            for t, conv in ((s23, "shipped"), (s26, "shipped"), (s26, "derived"))
        )
        p = one(pub, "Somalia published episodes", block="episodes", station=st)
        spoke = lambda r: {
            "n": integer(r["model_episodes_spoke"]),
            "pod": opt(r["POD_spoke"]),
            "far": opt(r["FAR_spoke"]),
        }
        ep = lambda r: {
            "n": integer(r["model_episodes"]),
            "hits": integer(r["hits"]),
            "fa": integer(r["false_alarms"]),
            "pod": num(r["POD"]),
            "far": num(r["FAR"]),
            "thr": num(r["threshold_m3s"]),
        }
        eps.append(
            {
                "station": title(st),
                "obs": integer(b_d["obs_episodes"]),
                "obs_spoke": integer(a_s["obs_episodes_spoke"]),
                "g23_spoke": spoke(a_s),
                "pub": {
                    "n": integer(p["model_episodes"]),
                    "pod": num(p["POD"]),
                    "far": num(p["FAR"]),
                },
                "v5": ep(ev5),
                "g23": ep(a_s),
                "g26": ep(b_s),
                "g26d": ep(b_d),
            }
        )
    gu = [r for r in corr if r["season"] == "Gu"]
    dy = [r for r in corr if r["season"] == "Deyr"]
    rng = lambda rs, k: (min(r[k] for r in rs), max(r[k] for r in rs))
    mean = lambda xs: sum(xs) / len(xs)
    repro = [r for r in corr if abs(r["pub"] - r["g23_rows"]) <= 0.005]
    not_repro = [r for r in corr if abs(r["pub"] - r["g23_rows"]) > 0.005]
    names = lambda rs: [r["station"] for r in rs]
    out = {
        "corr": corr,
        "eps": eps,
        "n": len(corr),
        "n_gauges": len(eps),
        "g26_rng": rng(corr, "g26"),
        "v5_rng": rng(corr, "v5"),
        "n_26_over_v5": sum(r["g26"] > r["v5"] for r in corr),
        "deyr23": rng(dy, "g23"),
        "deyr26": rng(dy, "g26"),
        "gu23": rng(gu, "g23"),
        "gu26": rng(gu, "g26"),
        "gu_own23": rng(gu, "lag_own23"),
        "gu_own26": rng(gu, "lag_own26"),
        "any_edge": any(r["edge_v5"] or r["edge23"] or r["edge26"] for r in corr),
        "n_repro": len(repro),
        "not_repro": sorted({r["station"] for r in not_repro}),
        "max_repro_gap": max(abs(r["pub"] - r["g23_rows"]) for r in corr),
        "max_day_gap": max(abs(r["g23"] - r["g23_rows"]) for r in corr),
        # on the repository's own levels, the convention that produced its table (decision 0009)
        "eps_repro": sum(
            e["pub"]["n"] == e["g23_spoke"]["n"]
            and e["g23_spoke"]["pod"] is not None
            and e["g23_spoke"]["far"] is not None
            and abs(e["pub"]["pod"] - e["g23_spoke"]["pod"]) < 0.005
            and abs(e["pub"]["far"] - e["g23_spoke"]["far"]) < 0.005
            for e in eps
        ),
        "spoke_counts_differ": [e for e in eps if e["obs_spoke"] != e["obs"]],
        # GRRR 2026 against GloFAS v5, both at their own quantile
        "more_caught": names([e for e in eps if e["g26d"]["hits"] > e["v5"]["hits"]]),
        "same_caught": names([e for e in eps if e["g26d"]["hits"] == e["v5"]["hits"]]),
        "fewer_caught": names([e for e in eps if e["g26d"]["hits"] < e["v5"]["hits"]]),
        "more_fa": names([e for e in eps if e["g26d"]["fa"] > e["v5"]["fa"]]),
        "fewer_fa": names([e for e in eps if e["g26d"]["fa"] < e["v5"]["fa"]]),
        "same_fa": names([e for e in eps if e["g26d"]["fa"] == e["v5"]["fa"]]),
        # the release's shipped levels against its own quantile
        "shipped_more_caught": names([e for e in eps if e["g26"]["hits"] > e["g26d"]["hits"]]),
        "shipped_more_fa": names([e for e in eps if e["g26"]["fa"] > e["g26d"]["fa"]]),
        # against the 2023 bucket, both at shipped levels
        "pod_up_vs_23": names([e for e in eps if e["g26"]["pod"] > e["g23"]["pod"] + 1e-9]),
        "pod_down_vs_23": names([e for e in eps if e["g26"]["pod"] < e["g23"]["pod"] - 1e-9]),
        "far_up_vs_23": names([e for e in eps if e["g26"]["far"] > e["g23"]["far"] + 0.05]),
        "worst": min(eps, key=lambda e: e["g26"]["pod"]),
        "dollow": next(e for e in eps if e["station"] == "Dollow"),
    }
    # The adopted mechanism gives each season's windows one model (reference/frameworks.toml):
    # GRRR 2026 against that model, season by season.
    ref = load.ref("frameworks")["som"]
    col = {"google": ("g23", "GRRR 2023", s23), "glofas_v5": ("v5", "GloFAS v5", sv5)}
    by_season = {}
    for season in ("Gu", "Deyr"):
        model = ref[f"{season.lower()}_model"]["value"]
        if model not in col:
            raise ValueError(f"reference/frameworks.toml: unknown Somalia {season} model {model!r}")
        k, label, table = col[model]
        rs = [r for r in corr if r["season"] == season]

        def total(t, c, season=season):
            return sum(
                integer(
                    one(
                        t,
                        "Somalia episodes by season",
                        block="episodes_by_season",
                        station=st,
                        season=season.lower(),
                        model_rp="3",
                        rp_convention="derived",
                    )[c]
                )
                for st in SOM_STATIONS
            )

        by_season[season] = {
            "model": label,
            "n": len(rs),
            "rho_up": names([r for r in rs if r["g26"] > r[k] + 0.005]),
            "rho_down": names([r for r in rs if r["g26"] < r[k] - 0.005]),
            "rho_level": names([r for r in rs if abs(r["g26"] - r[k]) <= 0.005]),
            "rho_inc": rng(rs, k),
            "rho26": rng(rs, "g26"),
            "obs": total(s26, "obs_episodes"),
            "h_inc": total(table, "hits"),
            "fa_inc": total(table, "false_alarms"),
            "h26": total(s26, "hits"),
            "fa26": total(s26, "false_alarms"),
        }
    out["by_season"] = by_season
    out["n_season_rho_up"] = sum(len(v["rho_up"]) for v in by_season.values())
    # the spoke's own replay of the Gu windows on the new model: median correlation per river
    median = lambda xs: statistics.median(xs)
    out["gu_median"] = {
        river: (
            median([r["g23"] for r in gu if r["river"] == river]),
            median([r["g26"] for r in gu if r["river"] == river]),
        )
        for river in ("Juba", "Shabelle")
    }
    out["gu_median_spoke"] = {
        "Juba": ref["on_new_model_gu_correlation_juba"]["value"],
        "Shabelle": ref["on_new_model_gu_correlation_shabelle"]["value"],
    }
    C.add(
        "som_gu_correlation_agrees_with_spoke_replay",
        all(
            abs(out["gu_median"][r][i] - out["gu_median_spoke"][r][i]) <= 0.01
            for r in out["gu_median"]
            for i in (0, 1)
        ),
        "the median Gu correlation on each river, earlier model and new, is within 0.01 of the one the Somalia spoke's own replay reports",
    )
    C.add(
        "som_2026_not_below_season_model",
        not any(v["rho_down"] for v in by_season.values()),
        "GRRR 2026 is not below the season's own model in daily correlation at any gauge",
    )
    C.add(
        "som_deyr_more_caught_than_glofas",
        by_season["Deyr"]["model"] == "GloFAS v5"
        and by_season["Deyr"]["h26"] > by_season["Deyr"]["h_inc"]
        and by_season["Deyr"]["fa26"] <= by_season["Deyr"]["fa_inc"],
        "in Deyr GRRR 2026 catches more episodes than GloFAS v5 with no more false alarms",
    )
    C.add(
        "som_gu_level_with_2023",
        by_season["Gu"]["model"] == "GRRR 2023"
        and by_season["Gu"]["h26"] == by_season["Gu"]["h_inc"]
        and abs(by_season["Gu"]["fa26"] - by_season["Gu"]["fa_inc"]) <= 1,
        "in Gu GRRR 2026 and GRRR 2023 catch the same number of episodes, within one false alarm",
    )
    C.add(
        "som_2026_closer_than_v5_everywhere",
        out["n_26_over_v5"] == len(corr),
        "GRRR 2026 has a higher daily rank correlation with the reference gauge than GloFAS v5 at every station and season",
    )
    C.add(
        "som_gain_over_2023_is_in_deyr",
        mean([r["g26"] - r["g23"] for r in dy]) > 3 * mean([r["g26"] - r["g23"] for r in gu])
        and out["deyr23"][1] < 0.7,
        "against the 2023 bucket the gain in daily correlation is concentrated in Deyr",
    )
    C.add(
        "som_never_below_2023",
        all(r["g26"] >= r["g23"] - 0.005 for r in corr),
        "GRRR 2026 is not below the 2023 bucket in daily correlation at any station and season",
    )
    C.add(
        "som_gu_lag_flips",
        out["gu_own26"][1] < 0 and out["gu_own23"][0] >= 0 and not any(r["own_edge"] for r in gu),
        "in Gu the best lag against each station's own gauge is negative at every gauge for the 2026 release and zero or positive for the 2023 bucket, and none sits at the edge of the range searched",
    )
    C.add(
        "som_published_reproduced",
        out["eps_repro"] == len(eps) and out["not_repro"] == ["Dollow"],
        "the 2023 bucket through this code gives the published episode scores at every gauge and, with the lag counted in rows of the gauge record as the spoke counts it, the published daily correlation within 0.005 everywhere but Dollow",
    )
    C.add(
        "som_spoke_counts_differ_only_at_bardheere",
        [e["station"] for e in out["spoke_counts_differ"]] == ["Bardheere"]
        and all(e["obs_spoke"] < e["obs"] for e in out["spoke_counts_differ"]),
        "the Somalia repository's levels give a different count of gauge episodes at Bardheere only, and a lower one",
    )
    C.add(
        "som_lag_in_days_moves_little",
        out["max_day_gap"] <= 0.01,
        "counting the lag in days, where the spoke counts rows of the gauge record, moves the 2023 bucket's daily correlation by no more than 0.01 at any station and season",
    )
    C.add(
        "som_2026_catches_at_least_as_many_as_v5",
        not out["fewer_caught"],
        "at its own quantile GRRR 2026 catches at least as many RP3 episodes as GloFAS v5 at every gauge",
    )
    C.add(
        "som_jowhar_poor_for_all",
        out["worst"]["station"] == "Jowhar"
        and all(
            next(e for e in eps if e["station"] == "Jowhar")[k]["pod"] <= 0.25
            for k in ("v5", "g23", "g26")
        ),
        "Jowhar has the lowest catch, at or under a quarter for all three models",
    )
    return out


# ------------------------------------------------------------------------------------ Nepal
def nepal(C: Checks) -> dict:
    t23, t26 = rows("rescore/npl_2023.csv"), rows("rescore/npl_2026.csv")
    pub = load.ref("frameworks")["published"]

    def cell(t, station, source, conv, rp, role="used"):
        r = one(
            t,
            "Nepal",
            station=station,
            source=source,
            rp_convention=conv,
            rp=str(rp),
            basin_role=role,
        )
        return {
            "matched": integer(r["n_matched"]),
            "n": integer(r["n_reference"]),
            "fa": integer(r["false_alarms"]),
            # the same counts under the Nepal book's event rule (rescore_npl.book_counts)
            "matched_book": integer(r["n_matched_book"]),
            "fa_book": integer(r["false_alarms_book"]),
            "thr": num(r["threshold_m3s"]),
            "end": r["record_end"][:4],
        }

    table = []
    for st in ("Chatara", "Chisapani"):
        for rp in (2, 5):
            for source, conv in (
                ("GRRR", "quantile_full"),
                ("GRRR", "shipped"),
                ("GloFAS v4", "dashboard"),
            ):
                a, b = cell(t23, st, source, conv, rp), cell(t26, st, source, conv, rp)
                table.append(
                    {"station": st, "rp": rp, "source": source, "conv": conv, "m23": a, "m26": b}
                )
    g = lambda st, rp, source, conv: next(
        r
        for r in table
        if (r["station"], r["rp"], r["source"], r["conv"]) == (st, rp, source, conv)
    )
    cha5, cha5_gl = g("Chatara", 5, "GRRR", "shipped"), g("Chatara", 5, "GloFAS v4", "dashboard")
    cha2, cha2_gl = (
        g("Chatara", 2, "GRRR", "quantile_full"),
        g("Chatara", 2, "GloFAS v4", "dashboard"),
    )
    chi2, chi2_gl = (
        g("Chisapani", 2, "GRRR", "quantile_full"),
        g("Chisapani", 2, "GloFAS v4", "dashboard"),
    )
    chi5, chi5_gl = (
        g("Chisapani", 5, "GRRR", "quantile_full"),
        g("Chisapani", 5, "GloFAS v4", "dashboard"),
    )
    spoke5 = cell(t26, "Chatara", "GRRR", "shipped", 5, role="recorded")
    spoke2 = cell(t26, "Chatara", "GRRR", "quantile_full", 2, role="recorded")
    out = {
        "table": table,
        "chatara_n": cha5["m26"]["n"],
        "chatara_end": cha5["m26"]["end"],
        "chisapani_n": chi2["m26"]["n"],
        "chisapani_end": chi2["m26"]["end"],
        "cha5": cha5,
        "cha5_gl": cha5_gl,
        "cha2": cha2,
        "cha2_gl": cha2_gl,
        "chi2": chi2,
        "chi2_gl": chi2_gl,
        "chi5": chi5,
        "chi5_gl": chi5_gl,
        "spoke5": spoke5,
        "spoke2": spoke2,
        "pub_grrr": pub["npl_chisapani_grrr_rp2"]["value"],
        "pub_glofas": pub["npl_chisapani_glofas_rp2"]["value"],
        "chatara_best": max(
            r[k]["matched"] for r in table if r["station"] == "Chatara" for k in ("m23", "m26")
        ),
    }
    # every distinct cell of the table: both releases for GRRR, the one series for GloFAS
    cells = [r[k] for r in table for k in (("m23", "m26") if r["source"] == "GRRR" else ("m26",))]
    out["n_cells"] = len(cells)
    out["n_fa_moved"] = sum(c["fa"] != c["fa_book"] for c in cells)
    of_book = lambda c: f"{c['matched_book']} of {c['n']}"
    C.add(
        "npl_published_reproduced",
        of_book(chi2["m23"]) == out["pub_grrr"] and of_book(chi2_gl["m26"]) == out["pub_glofas"],
        "the 2023 bucket and GloFAS v4 through this code, under the book's event rule, give the published 6 of 7 and 5 of 7 at Chisapani at the 2-year level",
    )
    C.add(
        "npl_event_rule_moves_false_alarms_only",
        all(c["matched"] == c["matched_book"] and c["fa"] <= c["fa_book"] for c in cells)
        and out["n_fa_moved"] > 0,
        "counting an unbroken spell above the level as one event gives the crossings caught that the book's rule gives in every row, and never more false alarms",
    )
    C.add(
        "npl_chisapani_drops_on_2026",
        chi2["m26"]["matched"] < chi2["m23"]["matched"]
        and chi5["m26"]["matched"] < chi5["m23"]["matched"],
        "at Chisapani the 2026 release matches fewer crossings than the 2023 bucket at both levels",
    )
    C.add(
        "npl_chatara_poor_for_all",
        out["chatara_best"] <= out["chatara_n"] / 3,
        "at Chatara no model matches more than a third of the crossings at either level",
    )
    C.add(
        "npl_chatara_rp5_same_catch_more_fa",
        cha5["m26"]["matched"] == cha5_gl["m26"]["matched"]
        and cha5["m26"]["fa"] > cha5_gl["m26"]["fa"],
        "at Chatara at the 5-year level GRRR 2026 matches as many crossings as GloFAS v4 with more false alarms",
    )
    C.add(
        "npl_chisapani_rp2_same_catch_no_more_fa",
        chi2["m26"]["matched"] == chi2_gl["m26"]["matched"]
        and chi2["m26"]["fa"] <= chi2_gl["m26"]["fa"],
        "at Chisapani at the 2-year level GRRR 2026 matches as many crossings as GloFAS v4, with no more false alarms",
    )
    C.add(
        "npl_basin_choice_same_at_rp5",
        (spoke5["matched"], spoke5["fa"]) == (cha5["m26"]["matched"], cha5["m26"]["fa"]),
        "at Chatara at the 5-year level the result is the same on the basin the spoke records as on the basin used",
    )
    return out


# ------------------------------------------------------------------------------------ Nigeria
def nigeria(C: Checks) -> dict:
    t23, t26 = rows("rescore/nga_2023.csv"), rows("rescore/nga_2026.csv")
    st_tab = {
        r["hybas"]: r for r in rows("stations/stations.csv") if r["framework"] == NIGERIA_TEST
    }
    table = []
    for b in t26:
        a = one(t23, "Nigeria 2023", station=b["station"], hybas=b["hybas"])
        ex = b["excluded"]
        if ex != a["excluded"]:
            raise ValueError(f"Nigeria {b['station']}: the two releases disagree on exclusion")
        s = st_tab[b["hybas"].replace("hybas_", "")]
        r = {
            "station": b["station"],
            "hybas": b["hybas"].replace("hybas_", ""),
            "role": b["basin_role"],
            "label": b["basin_label"],
            "basin_km2": num(s["basin_km2"]),
            "verdict": s["verdict"],
            "relation": s["relation"],
            "excluded": ex,
            "years": integer(b["n_valid_years"]),
            "daily23": num(a["daily_rho"]),
            "daily26": num(b["daily_rho"]),
        }
        if not ex:
            for k in ("peak_rho", "f1_3yr", "f1_5yr"):
                r[k + "23"], r[k + "26"] = num(a[k]), num(b[k])
            for rel, src in (("23", a), ("26", b)):
                h, f, m = (integer(src[c]) for c in ("hits_3yr", "false_alarms_3yr", "misses_3yr"))
                r["h" + rel], r["fa" + rel], r["m" + rel] = h, f, m
                r["csi" + rel] = h / (h + f + m)
        table.append(r)
    used = [r for r in table if r["role"] == "used" and not r["excluded"]]
    rec = {r["station"]: r for r in table if r["role"] == "recorded" and not r["excluded"]}
    excl = [r for r in table if r["role"] == "used" and r["excluded"]]
    names = lambda rs: [r["station"] for r in rs]
    yb = next(r for r in used if r["station"] == "Yidere Bode")
    out = {
        "table": table,
        "used": used,
        "recorded": rec,
        "excluded": excl,
        "n_stations": len([r for r in table if r["role"] == "used"]),
        "n_scored": len(used),
        "years": (min(r["years"] for r in used), max(r["years"] for r in used)),
        "peak_up": names([r for r in used if r["peak_rho26"] > r["peak_rho23"] + 0.005]),
        "peak_down": names([r for r in used if r["peak_rho26"] < r["peak_rho23"] - 0.005]),
        "csi_up": names([r for r in used if r["csi26"] > r["csi23"] + 1e-9]),
        "csi_down": names([r for r in used if r["csi26"] < r["csi23"] - 1e-9]),
        "csi_same": names([r for r in used if abs(r["csi26"] - r["csi23"]) <= 1e-9]),
        "daily_up": names([r for r in used if r["daily26"] > r["daily23"] + 0.005]),
        "daily_down": names([r for r in used if r["daily26"] < r["daily23"] - 0.005]),
        # the same test on the notebook's basins
        "rec_csi_up": [s for s, r in rec.items() if r["csi26"] > r["csi23"] + 1e-9],
        "rec_csi_down": [s for s, r in rec.items() if r["csi26"] < r["csi23"] - 1e-9],
        "rec_csi_same": [s for s, r in rec.items() if abs(r["csi26"] - r["csi23"]) <= 1e-9],
        "flips": [
            r["station"] for r in used if r["station"] in rec and _dir(r) != _dir(rec[r["station"]])
        ],
        "yb": yb,
        "yb_notebook": rec["Yidere Bode"],
        "lokoja": next(r for r in used if r["station"] == "Lokoja"),
        "lokoja_notebook": rec["Lokoja"],
    }
    C.add(
        "nga_2026_never_higher_csi",
        not out["csi_up"],
        "on the basins used, GRRR 2026 has a higher critical success index than the 2023 bucket at no station",
    )
    C.add(
        "nga_basin_choice_matters",
        len(out["flips"]) >= 2,
        "at two or more stations the direction of the result differs between the basin used and the basin the notebook recorded",
    )
    C.add(
        "nga_yidere_bode_is_check", yb["verdict"] == "check", "Yidere Bode's basin is marked check"
    )
    return out


def _dir(r: dict) -> int:
    d = r["csi26"] - r["csi23"]
    return (d > 1e-9) - (d < -1e-9)


# ------------------------------------------------------------------------------------ Chad
def years(s: str) -> list[int]:
    return [] if s in ("", "none") else [int(y) for y in s.split(",")]


def chad(C: Checks) -> dict:
    t23, t26 = rows("rescore/tcd_2023.csv"), rows("rescore/tcd_2026.csv")
    pub = load.ref("frameworks")["published"]

    def m(t, model):
        r = one(t, "Chad", model=model)
        return {
            "n": integer(r["n_years"]),
            "hits": integer(r["hits"]),
            "fn": years(r["false_negatives"]),
            "fp": years(r["false_positives"]),
            "rho": num(r["peak_rho"]),
            "early": num(r["mean_days_early"]),
            "obs": years(r["obs_years_over"]),
            "years": years(r["years"]),
        }

    g26, g23, gl = m(t26, "GRRR 2026"), m(t23, "GRRR 2023"), m(t26, "GloFAS v4 reanalysis")
    out = {
        "g26": g26,
        "g23": g23,
        "gl": gl,
        "n_obs": len(gl["obs"]),
        "obs": gl["obs"],
        "first": min(gl["years"]),
        "last": max(gl["years"]),
        "pub_fn": pub["tcd_false_negatives"]["value"],
        "pub_fp": pub["tcd_false_positives"]["value"],
        "pub_n": pub["tcd_years_analysed"]["value"],
        "pub_early": pub["tcd_days_early"]["value"],
        "pub_hits": len(gl["obs"]) - len(pub["tcd_false_negatives"]["value"]),
    }
    C.add(
        "tcd_published_reproduced",
        gl["fn"] == out["pub_fn"]
        and gl["fp"] == out["pub_fp"]
        and gl["n"] == out["pub_n"]
        and round(gl["early"]) == out["pub_early"],
        "GloFAS v4 through this code gives the document's false negatives, false positives, number of years and mean days early",
    )
    C.add(
        "tcd_2026_flags_more_observed_years",
        g26["hits"] > gl["hits"] and len(g26["fp"]) < len(gl["fp"]),
        "GRRR 2026 flags more of the observed 4-year years than GloFAS v4, with fewer false alarms",
    )
    C.add(
        "tcd_2026_higher_rho",
        g26["rho"] > gl["rho"],
        "GRRR 2026 has the higher annual-peak rank correlation",
    )
    C.add(
        "tcd_same_lead",
        abs(g26["early"] - gl["early"]) < 3,
        "the two models' peaks come within three days of each other ahead of the observed peak",
    )
    C.add(
        "tcd_2023_same_hits_as_2026",
        g23["hits"] == g26["hits"],
        "the 2023 bucket flags as many of the observed years as the 2026 release",
    )
    return out


# ------------------------------------------------------------------------------------ Bangladesh
def bangladesh(C: Checks) -> dict:
    t23, t26 = rows("rescore/bgd_2023.csv"), rows("rescore/bgd_2026.csv")

    def m(t, release, conv):
        r = one(t, "Bangladesh", release=release, rp_convention=conv)
        return {
            "thr": num(r["threshold_m3s"]),
            "n": integer(r["n_reference"]),
            "events": integer(r["n_source"]),
            "matched": integer(r["n_matched"]),
            "fa": integer(r["false_alarms"]),
        }

    gl = m(t26, "glofas_v4", "quantile_full")
    out = {
        "gl": gl,
        "g26q": m(t26, "2026", "quantile_full"),
        "g26s": m(t26, "2026", "shipped"),
        "g23q": m(t23, "2023", "quantile_full"),
        "g23s": m(t23, "2023", "shipped"),
        "n": gl["n"],
        "events": [d for d in t26[0]["observed_events"].split(";")],
    }
    out["event_years"] = sorted({int(d[:4]) for d in out["events"]})
    cells = [out[k] for k in ("gl", "g26q", "g26s", "g23q", "g23s")]
    out["matched_rng"] = (min(c["matched"] for c in cells), max(c["matched"] for c in cells))
    C.add(
        "bgd_2026_behind_glofas",
        all(
            out[k]["matched"] < gl["matched"] and out[k]["fa"] >= gl["fa"] for k in ("g26q", "g26s")
        ),
        "GRRR 2026 matches fewer floods than GloFAS v4 at either level, with as many or more false alarms",
    )
    C.add(
        "bgd_2026_behind_2023",
        all(
            out[a]["matched"] < out[b]["matched"] and out[a]["fa"] > out[b]["fa"]
            for a, b in (("g26q", "g23q"), ("g26s", "g23s"))
        ),
        "GRRR 2026 matches fewer floods than the 2023 bucket at either level, with more false alarms",
    )
    return out


# ------------------------------------------------------------------------------------ gauge tests together
def gauge(C: Checks) -> dict:
    t = rows("rescore/gauge_tests.csv")
    R = []
    for r in t:
        R.append(
            {
                "framework": r["framework"],
                "station": r["station"],
                "role": r["basin_role"],
                "label": r["basin_label"],
                "incumbent": r["incumbent"],
                "test": r["test"],
                "n": integer(r["n_obs"]),
                "h_inc": integer(r["hits_incumbent"]),
                "fa_inc": integer(r["fa_incumbent"]),
                "h26": integer(r["hits_grrr_2026"]),
                "fa26": integer(r["fa_grrr_2026"]),
                "rho_inc": opt(r["rho_incumbent"]),
                "rho26": opt(r["rho_grrr_2026"]),
                "csi_inc": num(r["csi_incumbent"]),
                "csi26": num(r["csi_grrr_2026"]),
                "dir": r["csi_direction"],
            }
        )
    used = [r for r in R if r["role"] == "used"]
    fws = list(dict.fromkeys(r["framework"] for r in used))
    by = {}
    for fw in fws:
        rs = [r for r in used if r["framework"] == fw]
        up, down, same = (sum(r["dir"] == d for r in rs) for d in ("higher", "lower", "same"))
        if len(rs) == 1:
            word = rs[0]["dir"]
        elif up and down:
            word = "mixed by station"
        elif down and not up:
            word = "lower or level" if same else "lower"
        elif up and not down:
            word = "higher or level" if same else "higher"
        else:
            word = "same"
        parts = [f"{w} at {k}" for w, k in (("higher", up), ("lower", down), ("equal", same)) if k]
        by[fw] = {
            "split": ", ".join(parts) + f" of {len(rs)} stations",
            "rows": rs,
            "n": len(rs),
            "up": up,
            "down": down,
            "same": same,
            "word": word,
            "incumbent": rs[0]["incumbent"],
            "test": rs[0]["test"],
        }
    rho = [r for r in used if r["rho26"] is not None]
    out = {
        "rows": R,
        "used": used,
        "by": by,
        "frameworks": fws,
        "n_stations": len(used),
        "n_up": sum(r["dir"] == "higher" for r in used),
        "n_down": sum(r["dir"] == "lower" for r in used),
        "n_same": sum(r["dir"] == "same" for r in used),
        "n_rho": len(rho),
        "n_rho_up": sum(r["rho26"] > r["rho_inc"] for r in rho),
        "rho_down": [f"{r['station']}" for r in rho if r["rho26"] <= r["rho_inc"]],
        "higher_fw": [fw for fw in fws if by[fw]["word"].startswith("higher")],
        "lower_fw": [fw for fw in fws if by[fw]["word"].startswith("lower")],
        "mixed_fw": [fw for fw in fws if by[fw]["word"] == "mixed by station"],
    }
    rho_by = {}
    for fw in fws:
        rs = [r for r in rho if r["framework"] == fw]
        if rs:
            rho_by[fw] = {"n": len(rs), "up": sum(r["rho26"] > r["rho_inc"] for r in rs)}
    out["rho_by"] = rho_by
    out["rho_all_up"] = [fw for fw, v in rho_by.items() if v["up"] == v["n"]]
    out["rho_all_up_n"] = sum(rho_by[fw]["n"] for fw in out["rho_all_up"])
    C.add(
        "gauge_not_consistently_better",
        out["n_down"] >= out["n_up"],
        "across the stations, GRRR 2026 has the lower critical success index at as many stations as it has the higher, or more",
    )
    C.add(
        "gauge_tracks_closer_in_somalia_and_chad",
        out["rho_all_up"] == ["Somalia", "Chad 2025"],
        "GRRR 2026 has the higher rank correlation with the observed record at every gauge in Somalia and Chad, and not at every station of any other framework",
    )
    C.add(
        "gauge_no_framework_higher_everywhere_but_chad",
        out["higher_fw"] == ["Chad 2025"],
        "Chad is the only framework where the 2026 model has the higher critical success index at every station",
    )
    return out


# ------------------------------------------------------------------------------------ six-framework ledger
def ledger(C: Checks) -> dict:
    paired = rows("ledger/paired.csv")
    rates = {r["framework"]: r for r in rows("ledger/rates.csv")}
    corr = rows("ledger/impact_corr.csv")

    def p(fw, imp):
        r = one(paired, "paired", framework=fw, impact=imp)
        out = {
            k: integer(r[k])
            for k in (
                "n_years",
                "n_impact_years",
                "hits_incumbent",
                "hits_grrr_2026",
                "fa_incumbent",
                "fa_grrr_2026",
                "diff",
                "fa_diff",
            )
        }
        out.update(
            {
                k: opt(r[k])
                for k in (
                    "diff_lo",
                    "diff_hi",
                    "csi_incumbent",
                    "csi_grrr_2026",
                    "csi_diff",
                    "csi_diff_lo",
                    "csi_diff_hi",
                )
            }
        )
        out["excludes_zero"] = not (out["csi_diff_lo"] <= 0 <= out["csi_diff_hi"])
        return out

    fws = [f for f in dict.fromkeys(r["framework"] for r in paired) if f != "All frameworks"]
    table = []
    for fw in fws:
        e, c = p(fw, "emdat_basin"), p(fw, "cerf_flood_usd")
        win = one(corr, "window", framework=fw, column="grrr_2026", impact="emdat_basin")
        d = [x["csi_diff"] for x in (e, c)]
        word = (
            "same"
            if all(abs(v) < 1e-9 for v in d)
            else (
                "lower"
                if all(v <= 1e-9 for v in d)
                else ("higher" if all(v >= -1e-9 for v in d) else "mixed")
            )
        )
        table.append(
            {
                "framework": fw.replace(" (Chatara)", "").replace(" (Bahadurabad)", ""),
                "key": fw,
                "incumbent": rates[fw]["incumbent_label"],
                "emdat": e,
                "cerf": c,
                "word": word,
                "window": (win["window_start"][:4], win["window_end"][:4]),
                "aa_out": [y for y in win["aa_years_excluded"].split(",") if y],
                "rp": num(rates[fw]["rp"]),
                "model_trigger": rates[fw]["incumbent_label"] != "ABN gauge",
            }
        )
    pe, pc = p("All frameworks", "emdat_basin"), p("All frameworks", "cerf_flood_usd")
    out = {
        "table": table,
        "n": len(table),
        "pe": pe,
        "pc": pc,
        "more_caught": [
            r["framework"] for r in table if r["emdat"]["diff"] > 0 or r["cerf"]["diff"] > 0
        ],
        "fewer_caught": [
            r["framework"] for r in table if r["emdat"]["diff"] < 0 or r["cerf"]["diff"] < 0
        ],
        "higher": [r["framework"] for r in table if r["word"] == "higher"],
        "lower": [r["framework"] for r in table if r["word"] == "lower"],
        "mixed": [r["framework"] for r in table if r["word"] == "mixed"],
        "same": [r["framework"] for r in table if r["word"] == "same"],
    }
    C.add(
        "ledger_2026_never_catches_more",
        not out["more_caught"],
        "in no framework does GRRR 2026 catch more impact years than the incumbent, on either record",
    )
    C.add(
        "ledger_pooled_emdat_within_noise",
        not pe["excludes_zero"],
        "pooled over the six frameworks, the difference in critical success index on EM-DAT has an interval that includes zero",
    )
    C.add(
        "ledger_pooled_cerf_fewer_excludes_zero",
        pc["diff"] < 0 and pc["diff_hi"] < 0 and pc["csi_diff_hi"] < 0,
        "pooled over the six frameworks, GRRR 2026 catches fewer CERF allocation years than the incumbents, and the intervals of that difference and of the difference in critical success index both exclude zero",
    )
    led = rows("ledger/year_ledger.csv")
    som_years = lambda col: sorted(
        integer(r["year"]) for r in led if r["framework"] == "Somalia" and opt(r[col]) == 1
    )
    out["som_incumbent_years"] = som_years("incumbent")
    C.add(
        "ledger_somalia_incumbent_matches_backtest",
        out["som_incumbent_years"] == som_years("framework_fired"),
        "for Somalia the incumbent column, scored by the ledger's one rule, flags the same years as the mechanism's own backtest",
    )
    C.add(
        "ledger_higher_only_in_nepal_on_false_alarms",
        out["higher"] == ["Nepal 2025"]
        and all(
            r["cerf"]["hits_grrr_2026"] == r["cerf"]["hits_incumbent"]
            and r["cerf"]["fa_grrr_2026"] < r["cerf"]["fa_incumbent"]
            and abs(r["emdat"]["csi_diff"]) < 1e-9
            for r in table
            if r["framework"] == "Nepal 2025"
        ),
        "Nepal is the one framework where GRRR 2026's critical success index is higher on a record and lower on neither: on the CERF record, where both catch as many impact years and it raises fewer false alarms",
    )
    out["nepal"] = next(r for r in table if r["framework"] == "Nepal 2025")
    return out


# ------------------------------------------------------------------------------------ 61 countries
def impact(C: Checks) -> dict:
    st = rows("impact_eval/impact_stats.csv")
    co = rows("impact_eval/countries.csv")
    ps = rows("impact_eval/points_summary.csv")
    sub = rows("impact_eval/emdat_subtypes_by_period.csv")
    names = {c["iso3"]: c["country"] for c in co}

    def row(r):
        o = {
            k: opt(r[k])
            for k in (
                "rho_emdat_google",
                "rho_emdat_google_lo",
                "rho_emdat_google_hi",
                "rho_emdat_glofas",
                "rho_emdat_glofas_lo",
                "rho_emdat_glofas_hi",
                "csi_google",
                "csi_glofas",
                "csi_diff",
                "csi_diff_lo",
                "csi_diff_hi",
            )
        }
        o.update(
            {
                k: integer(r[k])
                for k in (
                    "n_impact_years",
                    "hits_google",
                    "hits_glofas",
                    "fa_google",
                    "fa_glofas",
                    "n_years_emdat",
                    "n_emdat_years_nonzero",
                    "n_years_cerf",
                )
            }
        )
        o["excludes_zero"] = o["csi_diff_lo"] is not None and not (
            o["csi_diff_lo"] <= 0 <= o["csi_diff_hi"]
        )
        o["rho_gap"] = (
            None if o["rho_emdat_google"] is None else o["rho_emdat_google"] - o["rho_emdat_glofas"]
        )
        return o

    pooled = {
        (r["variant"], r["measure"], integer(r["rp"])): row(r)
        for r in st
        if r["unit"].startswith("pooled")
    }
    per = [r for r in st if r["variant"] == "main" and not r["unit"].startswith("pooled")]
    scored = sorted({r["unit"] for r in per})
    e5 = {r["unit"]: row(r) for r in per if r["rp"] == "5" and r["measure"] == "emdat_top_years"}
    c5 = {
        r["unit"]: row(r) for r in per if r["rp"] == "5" and r["measure"] == "cerf_allocation_year"
    }
    # A country whose only allocations fall outside the scored years has no allocation year to
    # catch: its index is 0 over 0 plus its false alarms, which says nothing about either model.
    for v in c5.values():
        if v["n_impact_years"] == 0:
            v["csi_google"] = v["csi_glofas"] = None
    both_rho = [
        u
        for u in scored
        if e5[u]["rho_emdat_google"] is not None and e5[u]["rho_emdat_glofas"] is not None
    ]
    cerf_ok = [
        u for u in scored if c5[u]["csi_google"] is not None and c5[u]["csi_glofas"] is not None
    ]
    kept = {p["iso3"]: integer(p["kept"]) for p in ps}
    drops = {
        k: sum(integer(p[k]) for p in ps)
        for k in ("uparea_below_min", "cell_taken", "area_mismatch")
    }
    periods = sorted({r["period"] for r in sub})
    share = {}
    for per_ in periods:
        g = where(sub, period=per_)
        tot = sum(integer(r["events"]) for r in g)
        share[per_] = {r["subtype"]: integer(r["events"]) / tot for r in g}
        share[per_]["events"] = tot
    M, E, K = "main", "emdat_top_years", "cerf_allocation_year"
    out = {
        "n_countries": len(co),
        "n_scored": len(scored),
        "no_points": sorted(names[i] for i in names if kept.get(i, 0) == 0),
        "applications": sum(integer(c["applications"]) for c in co),
        "applications_aa": sum(integer(c["applications_anticipatory"]) for c in co),
        "usd_m": sum(num(c["usd"]) for c in co) / 1e6,
        "first_year": min(integer(c["first_year"]) for c in co),
        "outlets": sum(integer(p["outlets"]) for p in ps),
        "points": sum(kept.values()),
        "drops": drops,
        "points_table": sorted(
            (
                {
                    "iso3": p["iso3"],
                    "country": names[p["iso3"]],
                    "outlets": integer(p["outlets"]),
                    "kept": integer(p["kept"]),
                    **{k: integer(p[k]) for k in drops},
                }
                for p in ps
            ),
            key=lambda r: -r["kept"],
        ),
        "pooled": pooled,
        "e5": pooled[(M, E, 5)],
        "c5": pooled[(M, K, 5)],
        "rows_e": [(rp, pooled[(M, E, rp)]) for rp in (2, 5, 10)],
        "rows_c": [(rp, pooled[(M, K, rp)]) for rp in (2, 5, 10)],
        "river_e5": pooled[("emdat_no_flash_coastal", E, 5)],
        "noaa_c5": pooled[("cerf_no_anticipatory", K, 5)],
        "variants_e": [(rp, pooled[("emdat_no_flash_coastal", E, rp)]) for rp in (2, 5, 10)],
        "variants_c": [(rp, pooled[("cerf_no_anticipatory", K, rp)]) for rp in (2, 5, 10)],
        "rho_wins": sum(e5[u]["rho_emdat_google"] > e5[u]["rho_emdat_glofas"] for u in both_rho),
        "rho_n": len(both_rho),
        "rho_losses": sum(e5[u]["rho_emdat_google"] < e5[u]["rho_emdat_glofas"] for u in both_rho),
        "csi_wins": sum(c5[u]["csi_google"] > c5[u]["csi_glofas"] for u in cerf_ok),
        "csi_losses": sum(c5[u]["csi_google"] < c5[u]["csi_glofas"] for u in cerf_ok),
        "csi_n": len(cerf_ok),
        "csi_none": sorted(names[u] for u in scored if u not in cerf_ok),
        "per_e5": e5,
        "per_c5": c5,
        "names": names,
        "subtype_share": share,
        "periods": periods,
        "riverine_first": share[periods[0]].get("Riverine flood", 0.0),
        "riverine_last": share[periods[-1]].get("Riverine flood", 0.0),
        "general_last": share[periods[-1]].get("Flood (General)", 0.0),
        "years": (1981, 2024),
    }
    out["csi_ties"] = out["csi_n"] - out["csi_wins"] - out["csi_losses"]
    e, c = out["e5"], out["c5"]
    C.add(
        "impact_rho_google_higher",
        all(pooled[(M, E, rp)]["rho_gap"] > 0 for rp in (2, 5, 10)),
        "pooled, Google's country score correlates more with EM-DAT people affected than GloFAS's at all three levels",
    )
    C.add(
        "impact_rho_intervals_overlap",
        e["rho_emdat_google_lo"] < e["rho_emdat_glofas_hi"],
        "at the 5-year level the two models' correlation intervals overlap",
    )
    C.add(
        "impact_cerf_csi_google_higher_excludes_zero",
        c["csi_diff"] > 0 and c["excludes_zero"],
        "against CERF allocation years at the 5-year level Google's critical success index is higher, with an interval that excludes zero",
    )
    C.add(
        "impact_emdat_csi_edge_at_the_limit",
        e["csi_diff"] > 0 and abs(e["csi_diff_lo"]) < 0.005,
        "against EM-DAT's worst years at the 5-year level Google's critical success index is the higher, and the interval of the difference starts within 0.005 of zero",
    )
    C.add(
        "impact_cerf_edge_not_at_10",
        not pooled[(M, K, 10)]["excludes_zero"],
        "at the 10-year level the CERF difference has an interval that includes zero",
    )
    C.add(
        "impact_both_correlations_modest",
        max(e["rho_emdat_google"], e["rho_emdat_glofas"]) < 0.5,
        "both correlations with EM-DAT are under 0.5",
    )
    C.add(
        "impact_riverine_filter_keeps_direction",
        out["river_e5"]["rho_gap"] > 0 and not out["river_e5"]["excludes_zero"],
        "without flash and coastal floods Google's correlation with EM-DAT stays the higher and the difference in critical success index stays within noise",
    )
    C.add(
        "impact_cerf_edge_survives_without_anticipatory",
        out["noaa_c5"]["csi_diff"] > 0 and out["noaa_c5"]["excludes_zero"],
        "without the anticipatory allocations Google's edge on CERF years at the 5-year level remains, with an interval that excludes zero",
    )
    C.add(
        "impact_emdat_typing_changed",
        out["riverine_first"] > 0.5 and out["riverine_last"] < 0.1 and out["general_last"] > 0.5,
        "EM-DAT typed most floods riverine in the first period and under a tenth in the last, when most are typed general",
    )
    C.add(
        "impact_google_ahead_in_most_countries_rho",
        out["rho_wins"] > out["rho_n"] / 2,
        "Google's EM-DAT correlation is the higher in more than half the countries",
    )
    return out


# ------------------------------------------------------------------------------------ the two models against each other
AUC_EVENTS = (
    ("observed", "Floods at the framework's gauge"),
    ("emdat_basin", "EM-DAT basin impact years"),
    ("cerf_flood_usd", "CERF flood-response years"),
)


def auc(C: Checks) -> dict:
    """ROC AUC of each model's yearly score against three sets of event years, per framework
    (ledger/auc.csv): GRRR 2026 beside the model the framework was designed on."""
    table = rows("ledger/auc.csv")
    fws = list(dict.fromkeys(r["framework"] for r in table))

    def triple(r, key):
        v = opt(r[key])
        return None if v is None else (v, opt(r[key + "_lo"]), opt(r[key + "_hi"]))

    out_rows = []
    for fw in fws:
        cells = {}
        for ev, _ in AUC_EVENTS:
            r = one(table, "auc", framework=fw, events=ev)
            cells[ev] = {
                "n_years": integer(r["n_years"]),
                "n_events": integer(r["n_event_years"]),
                "window": (integer(r["window_start"]), integer(r["window_end"])),
                "g": triple(r, "auc_grrr_2026"),
                "inc": triple(r, "auc_incumbent"),
                "diff": triple(r, "auc_diff"),
            }
        incumbent = one(table, "auc", framework=fw, events="observed")["incumbent_label"]
        name = fw.replace(" (Chatara)", "").replace(" (Bahadurabad)", "")
        out_rows.append({"framework": fw, "name": name, "incumbent": incumbent, "cells": cells})
    tally = {}
    for ev, _ in AUC_EVENTS:
        pairs = [(r["name"], r["cells"][ev]) for r in out_rows if r["cells"][ev]["diff"]]
        tally[ev] = {
            "n": len(pairs),
            "up": [n for n, c in pairs if c["diff"][0] > 0],
            "down": [n for n, c in pairs if c["diff"][0] < 0],
            "same": [n for n, c in pairs if c["diff"][0] == 0],
            # the 90% interval of the difference lies wholly on one side of zero
            "clear_up": [n for n, c in pairs if c["diff"][1] is not None and c["diff"][1] > 0],
            "clear_down": [n for n, c in pairs if c["diff"][2] is not None and c["diff"][2] < 0],
            "no_incumbent": [r["name"] for r in out_rows if not r["cells"][ev]["inc"]],
            "below_chance": [
                (r["name"], who, c[k][0])
                for r in out_rows
                for c in [r["cells"][ev]]
                for k, who in (("g", "GRRR 2026"), ("inc", r["incumbent"]))
                if c[k] and c[k][0] < 0.5
            ],
        }
    v4 = [r for r in out_rows if r["incumbent"] == "GloFAS v4"]
    C.add(
        "auc_three_frameworks_run_on_glofas_v4",
        [r["name"] for r in v4] == ["Nepal 2025", "Chad 2025", "Bangladesh 2025"],
        "the frameworks whose incumbent in the ledger is GloFAS v4 are Nepal, Chad and Bangladesh",
    )
    return {"rows": out_rows, "events": AUC_EVENTS, "tally": tally, "glofas_v4": v4}


def gauge_skill(C: Checks) -> dict:
    """Question 1 without a trigger level (rescore/gauge_skill.csv): each model's rank
    correlation with the framework's gauge, daily and on seasonal peaks, Google beside the GloFAS
    the mechanism runs on."""
    t = rows("rescore/gauge_skill.csv")
    out = []
    for g in (r for r in t if r["series"] == "gauge"):
        key = dict(framework=g["framework"], station=g["station"])
        go = one(t, "gauge skill", series="google", **key)
        gl = one(t, "gauge skill", series="glofas", **key)
        peaks = opt(go["peak_rho"]) is not None
        out.append(
            {
                "framework": g["framework"],
                "station": g["station"],
                "incumbent": gl["label"],
                "n": integer(g["n_seasons"]),
                "years": (opt(g["first_year"]), opt(g["last_year"])),
                "daily": (num(go["daily_rho"]), num(gl["daily_rho"])),
                "peak": (opt(go["peak_rho"]), opt(gl["peak_rho"])),
                "diff": (opt(go["peak_diff"]), opt(go["peak_diff_lo"]), opt(go["peak_diff_hi"]))
                if peaks
                else None,
            }
        )
    daily_up = [r["station"] for r in out if r["daily"][0] > r["daily"][1]]
    peaked = [r for r in out if r["diff"]]
    clear_down = [r["station"] for r in peaked if r["diff"][2] < 0]
    clear_up = [r["station"] for r in peaked if r["diff"][1] > 0]
    no_peaks = [r["station"] for r in out if not r["diff"]]
    C.add(
        "skill_google_daily_higher_everywhere",
        len(daily_up) == len(out),
        f"Google's daily rank correlation is the higher at {len(daily_up)} of {len(out)} gauges",
    )
    C.add(
        "skill_peaks_level_but_chatara",
        clear_down == ["Chatara"] and clear_up == [],
        f"peak-correlation differences clear of zero: Google ahead {clear_up}, GloFAS ahead {clear_down}",
    )
    led = rows("ledger/year_ledger.csv")
    npl_years = [
        integer(r["year"])
        for r in led
        if r["framework"] == "Nepal 2025 (Chatara)" and r["observed"] not in ("", "0.0", "0")
    ]
    npl_after = [
        integer(r["year"])
        for r in led
        if r["framework"] == "Nepal 2025 (Chatara)"
        and r["observed"] in ("0.0", "0")
        and integer(r["year"]) > max(npl_years)
    ]
    cha = next(r for r in out if r["station"] == "Chatara")
    return {
        "rows": out,
        "n": len(out),
        "daily_up": daily_up,
        "daily_rng": (
            min(r["daily"][0] for r in out),
            max(r["daily"][0] for r in out),
            min(r["daily"][1] for r in out),
            max(r["daily"][1] for r in out),
        ),
        "n_peaked": len(peaked),
        "clear_down": clear_down,
        "clear_up": clear_up,
        "no_peaks": no_peaks,
        "chatara": cha,
        "npl_flood_years": npl_years,
        "npl_after": npl_after,
    }


EXAMPLE = "PAK"  # the worked example of the country test: floods readers know, a result near the pooled one


def example(C: Checks, I: dict) -> dict:
    """One country's CERF years, 2006 on, as the pooled country test counts them."""
    t = rows("impact_eval/country_years.csv")
    cerf = [r for r in t if r["cerf_year"] != ""]
    for m, key in (("google", "hits_google"), ("glofas", "hits_glofas")):
        got = sum(integer(r[f"flag_{m}_cerf"]) * integer(r["cerf_year"]) for r in cerf)
        C.add(
            f"country_years_{m}_cerf_hits_are_the_headline",
            got == I["c5"][key],
            f"country_years.csv gives {got} CERF hits for {m}, the page's headline {I['c5'][key]}",
        )
    ex = sorted((r for r in cerf if r["iso3"] == EXAMPLE), key=lambda r: int(r["year"]))
    if not ex:
        raise ValueError(f"{EXAMPLE} has no CERF-scored years in country_years.csv")
    name = one(rows("impact_eval/countries.csv"), "example", iso3=EXAMPLE)["country"]
    out = {
        "iso3": EXAMPLE,
        "name": name,
        "years": [integer(r["year"]) for r in ex],
        "cerf": [integer(r["cerf_year"]) for r in ex],
    }
    for m in ("google", "glofas"):
        out[m] = {
            "share": [num(r[f"share_{m}"]) for r in ex],
            "flag": [integer(r[f"flag_{m}_cerf"]) for r in ex],
        }
        out[m]["hits"] = sum(f * c for f, c in zip(out[m]["flag"], out["cerf"], strict=True))
        out[m]["fa"] = sum(f * (1 - c) for f, c in zip(out[m]["flag"], out["cerf"], strict=True))
    out["n_cerf"] = sum(out["cerf"])
    out["cerf_years"] = [y for y, c in zip(out["years"], out["cerf"], strict=True) if c]
    # step 1 of the method figure: one year of the example, point by point
    pts = rows("impact_eval/method_example.csv")
    yr = integer(load.manifest()["impact_eval/method_example.csv"]["inputs"]["year"])
    i = out["years"].index(yr)
    step = {"year": yr, "n": len(pts), "points": pts, "cerf": out["cerf"][i]}
    ok = True
    for m in ("google", "glofas"):
        k = sum(integer(r[f"flag_{m}"]) for r in pts)
        step[m] = {"flagged": k, "share": k / len(pts), "flag": out[m]["flag"][i]}
        ok = ok and abs(k / len(pts) - out[m]["share"][i]) < 5e-5
    C.add(
        "method_example_is_the_worked_year",
        ok,
        f"the points flagged in {EXAMPLE} {yr} give the shares country_years.csv holds for that year",
    )
    out["step"] = step
    return out


def timing(C: Checks, I: dict) -> dict:
    """The timing and place check on the country test (decision 0013): of each model's hits,
    how many have the model's rivers in flood inside the window of the recorded flood, and,
    for EM-DAT, inside the admin units the flood names."""
    hits = rows("impact_eval/timing_hits.csv")
    co = rows("impact_eval/timing_countries.csv")
    inp = load.manifest()["impact_eval/timing_hits.csv"]["inputs"]
    widths = [integer(w) for w in inp["widths_days"]]
    models = ("google", "glofas")
    out = {
        "n_countries": len(co),
        "n_test": integer(inp["countries_of_the_test"]),
        "share": num(inp["share_for_in_window"]),
        "widths": widths,
        "countries": sorted(I["names"][c["iso3"]] for c in co),
    }
    out["complete"] = out["n_countries"] == out["n_test"]

    def total(xs, col):
        return sum(integer(x[col]) for x in xs)

    table, place, annual = [], [], {}
    for record in ("cerf", "emdat"):
        for w in widths:
            r, pl = {"record": record, "w": w}, {"w": w}
            for m in models:
                h = [
                    x
                    for x in hits
                    if x["record"] == record and x["model"] == m and integer(x["width_days"]) == w
                ]
                ok = [x for x in h if integer(x["checked"]) == 1]
                r[m] = {
                    "hits": len(h),
                    "checked": len(ok),
                    "not_checked": len(h) - len(ok),
                    "in_window": total(ok, "in_window"),
                    "base_years": total(ok, "baseline_years"),
                    "base_in": total(ok, "baseline_in_window"),
                    "base_recorded": total(ok, "baseline_years_recorded"),
                }
                annual[(record, m)] = len(h)
                if record == "emdat":
                    placed = [x for x in ok if x["place_state"] == "checked"]
                    no_units = [x for x in ok if x["place_state"] == "no_units"]
                    pl[m] = {
                        "hits": len(ok),
                        "placed": len(placed),
                        "no_units": len(no_units),
                        "no_units_recent": sum(integer(x["year"]) >= 2020 for x in no_units),
                        "no_points": sum(x["place_state"] == "no_points" for x in ok),
                        "in_place": total(placed, "in_place_area"),
                        "base_years": total(placed, "baseline_years"),
                        "base_in": total(placed, "baseline_in_place_area"),
                        # comparisons with a year that still holds a smaller recorded flood
                        "base_recorded": total(placed, "baseline_years_recorded"),
                        "base_in_recorded": total(placed, "baseline_in_place_area_recorded"),
                        # the other reading of the rule: half of the points flagged in the country
                        "rule_possible": total(placed, "place_possible"),
                    }
            table.append(r)
            if record == "emdat":
                place.append(pl)
    out["table"], out["place"] = table, place
    want = {("cerf", m): I["c5"][f"hits_{m}"] for m in models} | {
        ("emdat", m): I["e5"][f"hits_{m}"] for m in models
    }
    C.add(
        "timing_hits_are_the_country_tests_hits",
        (not out["complete"] and all(annual[k] <= want[k] for k in want)) or annual == want,
        "the hits the timing check goes through are the hits of the country test: all of them once every country is scored, and no more than them before",
    )
    daily = rows("impact_eval/flood_share_daily.csv")
    marks = rows("impact_eval/timeline_marks.csv")
    points = {c["iso3"]: integer(c["n_points"]) for c in co}
    out["chart"] = sorted(
        (
            {
                "iso3": iso,
                "name": I["names"][iso],
                "n_points": points[iso],
                **{
                    m: [(d["date"], num(d[m])) for d in daily if d["iso3"] == iso and num(d[m]) > 0]
                    for m in models
                },
                "marks": [(k["kind"], k["date"]) for k in marks if k["iso3"] == iso],
            }
            for iso in {d["iso3"] for d in daily}
        ),
        key=lambda r: r["name"],
    )
    return out


def agreement(C: Checks) -> dict:
    ag = rows("impact_eval/agreement_summary.csv")
    lowt = rows("impact_eval/low_agreement.csv")
    names = {c["iso3"]: c["country"] for c in rows("impact_eval/countries.csv")}
    g = lambda cls: one(ag, "agreement", unit="all", size_class=cls)

    def row(r):
        both, go, gl = (integer(r[k]) for k in ("both_rp5", "google_only_rp5", "glofas_only_rp5"))
        return {
            "n": integer(r["n_points"]),
            "rho_daily": num(r["rho_daily_median"]),
            "low": num(r["share_rho_daily_lt_0.3"]),
            "rho_amax": num(r["rho_amax_median"]),
            "ratio": num(r["ratio_rp5_median"]),
            "within": num(r["ratio_rp5_within_1.5"]),
            "kappa": num(r["kappa_rp5_median"]),
            "both": both,
            "google_only": go,
            "glofas_only": gl,
            "both_share": both / (both + go + gl),
        }

    def low(unit, cls):
        r = one(lowt, "low agreement", unit=unit, size_class=cls)
        o = {
            k: integer(r[k])
            for k in (
                "n_points",
                "n_low",
                "n_low_dry_glofas",
                "n_low_dry_google",
                "n_low_dry_both",
                "n_low_dry_either",
            )
        }
        o["flowing"] = (
            o["n_low"] - o["n_low_dry_either"]
        )  # barely correlated although both models have flow
        o["flowing_share"] = o["flowing"] / o["n_points"]
        o["dry_share"] = o["n_low_dry_either"] / o["n_low"] if o["n_low"] else 0.0
        return o

    classes = [
        ("all", "all rivers"),
        ("1k-5k", "1,000 to 5,000 km²"),
        ("5k-50k", "5,000 to 50,000 km²"),
        (">50k", "over 50,000 km²"),
    ]
    by_country = sorted(
        (
            {"iso3": r["unit"], "country": names[r["unit"]], **low(r["unit"], "all")}
            for r in lowt
            if r["unit"] != "all"
        ),
        key=lambda r: -r["n_low"],
    )
    L = low("all", "all")
    top = by_country[:5]
    out = {
        "rows": [(lab, row(g(c)), low("all", c)) for c, lab in classes],
        "all": row(g("all")),
        "small": row(g("1k-5k")),
        "mid": row(g("5k-50k")),
        "big": row(g(">50k")),
        "low": L,
        "low_big": low("all", ">50k"),
        "low_small": low("all", "1k-5k"),
        "low_top": top,
        "low_top_share": sum(r["n_low"] for r in top) / L["n_low"],
        "low_by_country": {r["iso3"]: r for r in by_country},
        "low_rho": 0.3,
        "dry_m3s": 0.1,
    }
    C.add(
        "agree_rises_with_river_size",
        out["small"]["rho_daily"] < out["mid"]["rho_daily"] < out["big"]["rho_daily"],
        "the two models' daily correlation rises with river size",
    )
    C.add(
        "agree_low_pairs_more_common_on_small_rivers",
        out["small"]["low"] > 2 * out["big"]["low"],
        "points where the two models barely correlate are more than twice as common on small rivers as on large ones",
    )
    C.add(
        "agree_low_pairs_mostly_dry_channels",
        L["dry_share"] > 0.7,
        "more than seven in ten of the barely correlated points are channels with a mean flow under 0.1 m3/s in at least one model",
    )
    C.add(
        "agree_low_pairs_concentrated",
        out["low_top_share"] > 0.6,
        "more than six in ten of the barely correlated points are in five countries",
    )
    C.add(
        "agree_flags_mostly_differ",
        out["all"]["both_share"] < 0.5,
        "fewer than half of the point-years either model flags at the 5-year level are flagged by both",
    )
    return out


# ------------------------------------------------------------------------------------ what is live now
def live(C: Checks) -> dict:
    """What changed on the live services after the frameworks were designed, as
    reference/frameworks.toml records it, and whether this benchmark's own tables agree with
    the replays the two spokes ran themselves."""
    ref = load.ref("frameworks")
    g, nga, som = ref["google"], ref["nga-2026"], ref["som"]
    w0, w1 = nga["backtest_window"]["value"]
    ours = sorted(
        integer(r["year"])
        for r in rows("ledger/year_ledger.csv")
        if r["framework"] == "Nigeria 2026"
        and w0 <= integer(r["year"]) <= w1
        and num(r["grrr_2026"]) == 1
    )
    design, new = som["gu_years_design_model"]["value"], som["gu_years_new_model"]["value"]
    out = {
        "since": g["live_model_since"]["value"].isoformat(),
        "gauge_ids": g["live_gauge_ids"]["value"],
        "nga_replay_date": nga["on_new_model_date"]["value"].isoformat(),
        "nga_replay_years": sorted(nga["on_new_model_years"]["value"]),
        "nga_levels": nga["on_new_model_levels"]["value"],
        "nga_endorsed_level": nga["endorsed_level_wuroboki_m3s"]["value"],
        "nga_level_old_new": nga["on_new_model_level_wuroboki_m3s"]["value"],
        "nga_ledger_years": ours,
        "nga_window": (w0, w1),
        "som_replay_date": som["on_new_model_date"]["value"].isoformat(),
        "som_gu_live": som["gu_model_live"]["value"],
        "som_gu_years_design": design,
        "som_gu_years_new": new,
        "som_dropped": sorted(set(design) - set(new)),
        "som_added": sorted(set(new) - set(design)),
        "som_backtest_n": len(som["backtest_years"]["value"]),
        "som_replay_activations": som["on_new_model_activations"]["value"],
        "som_deyr_live": som["deyr_live_levels"]["value"],
    }
    C.add(
        "live_nigeria_ledger_matches_spoke_replay",
        ours == out["nga_replay_years"],
        "the endorsed rule on GRRR 2026 in the year ledger gives the same activation years as the Nigeria spoke's own replay on the new model",
    )
    C.add(
        "live_nigeria_years_unchanged",
        out["nga_replay_years"] == sorted(nga["backtest_years"]["value"]),
        "the Nigeria spoke's replay on the new model gives the framework's own backtest years",
    )
    C.add(
        "live_nigeria_endorsed_level_is_old_model",
        out["nga_endorsed_level"] == out["nga_level_old_new"][0],
        "the level the Nigeria repository holds at its quality-verified gauge is the one its replay page lists as the old model's",
    )
    C.add(
        "live_somalia_gu_swaps_one_year",
        len(out["som_dropped"]) == 1 and len(out["som_added"]) == 1,
        "on the new model Somalia's Gu windows are no longer reached in one year of the design's four and are reached in one new year",
    )
    return out


# ------------------------------------------------------------------------------------ the two questions
def _verdict(g: int, gl: int, fa_g: int, fa_gl: int) -> str:
    """Google's model against GloFAS on one gauge test, in a word, from the observed events
    each catches and the false alarms each raises. Nothing else enters it."""
    if g == gl and fa_g == fa_gl:
        return "level"
    if g >= gl and fa_g <= fa_gl:
        return "better"
    if g < gl and fa_g >= fa_gl:
        return "worse"
    if g == gl:
        return "no better"  # as many caught, more false alarms
    return "mixed"  # more caught with more false alarms, or fewer with fewer


def questions(F: dict, C: Checks) -> dict:
    """The two questions the results page opens on, from facts already built.

    Question 1: each mechanism that runs on GloFAS, at its own gauge test, with Google's 2026
    model in GloFAS's place. Question 2: the two models in every country CERF has funded a
    flood response in. The mechanisms already on Google, and the frameworks with no model to
    swap, are listed apart and counted in neither answer. Every tally that used to pool
    comparisons against different kinds of comparator is split here by comparator."""
    G, S, L, I = F["gauge"], F["som"], F["ledger"], F["impact"]
    ref = load.ref("frameworks")

    def station(fw: str) -> dict:
        rs = [r for r in G["used"] if r["framework"] == fw]
        if len(rs) != 1:
            raise ValueError(f"{fw}: expected one gauge-test station, found {len(rs)}")
        if not rs[0]["incumbent"].startswith("GloFAS"):
            raise ValueError(f"{fw}: its gauge test is against {rs[0]['incumbent']}, not GloFAS")
        return rs[0]

    deyr = S["by_season"]["Deyr"]
    if not deyr["model"].startswith("GloFAS"):
        raise ValueError(f"Somalia's Deyr windows are scored against {deyr['model']}, not GloFAS")
    tcd, npl, bgd = (station(k) for k in ("Chad 2025", "Nepal 2025", "Bangladesh 2025"))
    som = {
        "incumbent": deyr["model"],
        "n": deyr["obs"],
        "h26": deyr["h26"],
        "h_inc": deyr["h_inc"],
        "fa26": deyr["fa26"],
        "fa_inc": deyr["fa_inc"],
    }
    # How each gauge test counts, one row per mechanism, shown as the table under the Question 1
    # chart: the record, what a recorded flood is, what a model flood is, how the two are matched.
    T, N, B = F["tcd"], F["npl"], F["bgd"]
    method = {
        "Chad": {
            "record": f"N'Djamena, {T['first']} to {T['last']}",
            "unit": "Year",
            "model": "Its highest flow of the year reaches its own 1-in-4-year level",
            "match": "Same calendar year",
        },
        "Somalia, Deyr season": {
            "record": f"{S['n_gauges']} SWALIM gauges, 2002 to 2023, episodes starting September to February",
            "unit": "Episode",
            "model": "A run of days at or above its own 1-in-3-year level",
            "match": "Within 7 days of a recorded flood",
        },
        "Nepal": {
            "record": f"Chatara, up to {N['chatara_end'][:4]}",
            "unit": "Event",
            "model": "A run of days above its 1-in-5-year level. For GloFAS v4, the level the Copernicus dashboard publishes",
            "match": "Within 7 days of a recorded flood",
        },
        "Bangladesh": {
            "record": f"Bahadurabad, floods from {B['event_years'][0]} to {B['event_years'][-1]}",
            "unit": "Event",
            "flood": "The measured level at or above the danger level plus 0.85 m for 3 days",
            "model": "A run of days above its own 1-in-5-year level",
            "match": "Within 7 days of a recorded flood",
        },
    }
    # name, reference key, where, what counts as a flood on the gauge record, that record in a
    # sentence, the gauge-test row
    spec = [
        (
            "Chad",
            "tcd-2025",
            "N'Djamena",
            "flood years",
            f"Years the measured river level at N'Djamena reached its 1-in-4-year level, {T['first']} to {T['last']}",
            tcd,
        ),
        (
            "Somalia, Deyr season",
            "som",
            f"{S['n_gauges']} gauges",
            "flood episodes",
            f"Times a river gauge rose above its 1-in-3-year level in the Deyr season, at {S['n_gauges']} gauges",
            som,
        ),
        (
            "Nepal",
            "npl-2025",
            "Chatara",
            "danger-level crossings",
            f"Times the measured river level at Chatara crossed the official danger level, up to {N['chatara_end']}",
            npl,
        ),
        (
            "Bangladesh",
            "bgd-2025",
            "Bahadurabad",
            "severe floods",
            "Severe floods at the Bahadurabad gauge, as the framework defines them",
            bgd,
        ),
    ]
    rows_ = [
        {
            "name": name,
            "where": where,
            "event": event,
            "desc": desc,
            "glofas": r["incumbent"],
            "runs_on": ref[key]["runs_on"]["value"],
            "n": r["n"],
            "g": r["h26"],
            "gl": r["h_inc"],
            "fa_g": r["fa26"],
            "fa_gl": r["fa_inc"],
            "word": _verdict(r["h26"], r["h_inc"], r["fa26"], r["fa_inc"]),
            "flood": desc,  # a row's method may state it more exactly
            **method[name],
        }
        for name, key, where, event, desc, r in spec
    ]
    by_word = {
        w: [r["name"] for r in rows_ if r["word"] == w]
        for w in ("better", "worse", "no better", "level", "mixed")
    }

    # the year ledger and the gauge tally, by what GRRR 2026 is compared with
    def pool(fws: list[dict], rec: str) -> dict:
        return {
            "n": sum(r[rec]["n_impact_years"] for r in fws),
            "g": sum(r[rec]["hits_grrr_2026"] for r in fws),
            "inc": sum(r[rec]["hits_incumbent"] for r in fws),
            "fa_g": sum(r[rec]["fa_grrr_2026"] for r in fws),
            "fa_inc": sum(r[rec]["fa_incumbent"] for r in fws),
        }

    kinds = {
        "glofas": [r for r in L["table"] if r["incumbent"] == "GloFAS v4"],
        "google": [r for r in L["table"] if "GRRR" in r["incumbent"]],
        "gauge": [r for r in L["table"] if not r["model_trigger"]],
    }
    if sorted(r["framework"] for v in kinds.values() for r in v) != sorted(
        r["framework"] for r in L["table"]
    ):
        raise ValueError("the year ledger's frameworks do not each fall in one comparator group")
    ledger_split = {
        k: {
            "frameworks": [r["framework"].replace(" 2025", "").replace(" 2026", "") for r in v],
            "cerf": pool(v, "cerf"),
            "emdat": pool(v, "emdat"),
        }
        for k, v in kinds.items()
    }

    def tally(rs: list[dict]) -> dict:
        return {
            "n": len(rs),
            "up": sum(r["dir"] == "higher" for r in rs),
            "down": sum(r["dir"] == "lower" for r in rs),
            "same": sum(r["dir"] == "same" for r in rs),
        }

    gauge_split = {
        "glofas": tally([r for r in G["used"] if r["incumbent"] == "GloFAS v4"]),
        "google": tally([r for r in G["used"] if r["incumbent"] == "GRRR 2023"]),
        "somalia": tally([r for r in G["used"] if r["framework"] == "Somalia"]),
    }
    if sum(v["n"] for v in gauge_split.values()) != G["n_stations"]:
        raise ValueError("the gauge-test stations do not each fall in one comparator group")

    # country by country: which model sits closer to each record
    rho = [
        (v["rho_emdat_google"], v["rho_emdat_glofas"])
        for v in I["per_e5"].values()
        if v["rho_emdat_google"] is not None and v["rho_emdat_glofas"] is not None
    ]
    rho_for, rho_against = sum(a > b for a, b in rho), sum(a < b for a, b in rho)
    if len(rho) != I["rho_n"] or rho_for != I["rho_wins"]:
        raise ValueError("the per-country correlations do not give the counts the page reports")
    countries = {
        "cerf": {
            "for": I["csi_wins"],
            "neither": I["csi_ties"],
            "against": I["csi_losses"],
            "n": I["csi_n"],
        },
        "emdat": {
            "for": rho_for,
            "neither": len(rho) - rho_for - rho_against,
            "against": rho_against,
            "n": len(rho),
        },
    }

    # the years behind the humanitarian test of question 1, framework by framework
    led, corr = rows("ledger/year_ledger.csv"), rows("ledger/impact_corr.csv")

    def flagged(key: str, col: str, among: list[int]) -> list[int]:
        on = {integer(r["year"]) for r in led if r["framework"] == key and opt(r[col]) == 1}
        return [y for y in among if y in on]

    cerf_years = []
    for r in kinds["glofas"]:
        c = one(
            corr, "impact years", framework=r["key"], column="grrr_2026", impact="cerf_flood_usd"
        )
        ys = [integer(y) for y in c["impact_years"].split(",") if y]
        row = {
            "name": r["framework"].replace(" 2025", ""),
            "window": (c["window_start"][:4], c["window_end"][:4]),
            "aa_out": [y for y in c["aa_years_excluded"].split(",") if y],
            "years": ys,
            "g": flagged(r["key"], "grrr_2026", ys),
            "gl": flagged(r["key"], "incumbent", ys),
            "fa_g": r["cerf"]["fa_grrr_2026"],
            "fa_gl": r["cerf"]["fa_incumbent"],
        }
        if (len(ys), len(row["g"]), len(row["gl"])) != (
            r["cerf"]["n_impact_years"],
            r["cerf"]["hits_grrr_2026"],
            r["cerf"]["hits_incumbent"],
        ):
            raise ValueError(
                f"{r['key']}: the years listed do not give the counts of the paired table"
            )
        cerf_years.append(row)

    nga = next(r for r in L["table"] if r["framework"].startswith("Nigeria"))
    tcd_l = next(r for r in L["table"] if r["framework"].startswith("Chad"))
    c5 = I["c5"]
    out = {
        "rows": rows_,
        "by_word": by_word,
        "ledger": ledger_split,
        "gauge": gauge_split,
        "countries": countries,
        "chad_ledger": {"cerf": pool([tcd_l], "cerf"), "emdat": pool([tcd_l], "emdat")},
        "cerf_years": cerf_years,
    }
    C.add(
        "q1_chad_gain_is_at_the_gauge_only",
        all(out["chad_ledger"][k]["g"] == out["chad_ledger"][k]["inc"] for k in ("cerf", "emdat"))
        and out["chad_ledger"]["cerf"]["fa_g"] > out["chad_ledger"]["cerf"]["fa_inc"],
        "at Chad's threshold Google's model flags as many CERF and EM-DAT years as GloFAS, and raises more false alarms on the CERF record",
    )
    C.add(
        "q1_better_in_chad_and_somalia_deyr",
        by_word["better"] == ["Chad", "Somalia, Deyr season"],
        "at their own gauge tests Google's model catches at least as many observed floods as GloFAS with no more false alarms in Chad and in Somalia's Deyr season, and in no other mechanism",
    )
    C.add(
        "q1_better_means_more_caught",
        all(r["g"] > r["gl"] for r in rows_ if r["word"] == "better")
        and all(r["g"] < r["gl"] for r in rows_ if r["word"] == "worse"),
        "where Google's model is called better it catches more of the recorded floods than GloFAS, and where worse, fewer",
    )
    C.add(
        "q1_worse_in_bangladesh",
        by_word["worse"] == ["Bangladesh"],
        "Bangladesh is the one mechanism where Google's model catches fewer observed floods than GloFAS with no fewer false alarms",
    )
    C.add(
        "q1_no_better_in_nepal",
        by_word["no better"] == ["Nepal"] and not by_word["level"] and not by_word["mixed"],
        "Nepal is the one mechanism where Google's model catches as many observed floods as GloFAS with more false alarms, and no mechanism is level or mixed",
    )
    C.add(
        "q1_ledger_glofas_cerf_fewer",
        ledger_split["glofas"]["cerf"]["g"] < ledger_split["glofas"]["cerf"]["inc"],
        "at the thresholds of the frameworks that run on GloFAS v4, Google's model flags fewer of the CERF flood-response years than GloFAS",
    )
    C.add(
        "q1_ledger_glofas_emdat_not_more",
        ledger_split["glofas"]["emdat"]["g"] <= ledger_split["glofas"]["emdat"]["inc"],
        "at the thresholds of the frameworks that run on GloFAS v4, Google's model flags no more of the EM-DAT impact years than GloFAS",
    )
    C.add(
        "q1_nigeria_and_somalia_gu_already_on_google",
        nga["incumbent"] == "GRRR 2023" and S["by_season"]["Gu"]["model"] == "GRRR 2023",
        "Nigeria's action trigger and Somalia's Gu windows were designed on Google's earlier model, so there is no GloFAS to swap out",
    )
    C.add(
        "q2_cerf_more_caught_fewer_false_alarms",
        c5["hits_google"] > c5["hits_glofas"] and c5["fa_google"] < c5["fa_glofas"],
        "pooled over the countries at the 5-year level, Google's model flags more CERF allocation years than GloFAS v4 and raises fewer false alarms",
    )
    C.add(
        "q2_no_country_ties_on_rho",
        I["rho_wins"] + I["rho_losses"] == I["rho_n"] == I["n_scored"],
        "every scored country has a rank correlation for both models, and none is tied",
    )
    C.add(
        "q2_countries_edge_is_thin",
        I["csi_wins"] > I["csi_losses"] and I["csi_ties"] >= I["csi_wins"],
        "country by country on CERF years, Google's model is closer in more countries than GloFAS v4 is, and the countries with no difference are at least as many",
    )
    return out


# ------------------------------------------------------------------------------------ one row per framework
def by_framework(F: dict) -> list[dict]:
    """The summary table: each framework's gauge test beside its country's row of the wider
    test. `gauge` is None where the framework has no gauge test with a model in it."""
    ref = load.ref("frameworks")
    spec = [
        ("npl-2025", "Nepal 2025", "NPL", "Nepal 2025", ""),
        ("bgd-2025", "Bangladesh 2025", "BGD", "Bangladesh 2025", ""),
        ("tcd-2025", "Chad 2025", "TCD", "Chad 2025", ""),
        (
            "ner-2025",
            "Niger 2025",
            "NER",
            None,
            "no model in the trigger: the gauge is the trigger",
        ),
        (
            "nga-2026",
            "Nigeria 2026",
            "NGA",
            "Nigeria",
            "against GRDC discharge, a test the framework did not use",
        ),
        (
            "uga",
            "Uganda (in development)",
            "UGA",
            None,
            "no gauge test: the draft scores against an impact record",
        ),
        ("som", "Somalia (analysis)", "SOM", "Somalia", ""),
    ]
    out = []
    for key, name, iso, gkey, note in spec:
        out.append(
            {
                "key": key,
                "name": name,
                "iso3": iso,
                "incumbent": ref[key]["runs_on"]["value"],
                "gauge": F["gauge"]["by"][gkey] if gkey else None,
                "note": note,
                "e": F["impact"]["per_e5"][iso],
                "c": F["impact"]["per_c5"][iso],
            }
        )
    return out


# ------------------------------------------------------------------------------------ all of it
def build() -> tuple[dict, Checks]:
    C = Checks()
    F = {
        "meta": meta(),
        "coverage": coverage(C),
        "stations": stations(C),
        "proxy": proxy(C),
        "som": somalia(C),
        "npl": nepal(C),
        "nga": nigeria(C),
        "tcd": chad(C),
        "bgd": bangladesh(C),
        "gauge": gauge(C),
        "ledger": ledger(C),
        "live": live(C),
        "impact": impact(C),
        "agree": agreement(C),
    }
    F["timing"] = timing(C, F["impact"])
    F["example"] = example(C, F["impact"])
    F["skill"] = gauge_skill(C)
    F["auc"] = auc(C)
    F["by_framework"] = by_framework(F)
    F["q"] = questions(F, C)
    return F, C
