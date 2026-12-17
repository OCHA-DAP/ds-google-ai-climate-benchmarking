"""Build the Pages site from results/ and reference/. No network, no credentials.

    uv run scripts/site/build.py            # writes _site/
    uv run scripts/site/build.py --out DIR

Needs only the `site` dependency group (Jinja2, markdown-it-py) and the standard library, so
the site can be rebuilt by anyone with a clone, and is in CI on every pull request.

The build fails, and writes nothing, when
- a file under results/ does not match results/MANIFEST.json (provenance.py),
- a template asks for a value that is not there (Jinja2 strict undefined),
- a statement in the text no longer holds on the tables (checks.py), or a check is unused.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import jinja2

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import charts
import charts2
import charts3
import facts
import load
import maps
import outline
import provenance
from paths import REPO

TEMPLATES = Path(__file__).parent / "templates"
LANDING = REPO / "pages"
REPO_URL = "https://github.com/OCHA-DAP/ds-google-ai-climate-benchmarking"
KB_URL = "https://github.com/OCHA-DAP/ds-knowledge-base/blob/main/"
WORDS = [
    "no",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
]


# ------------------------------------------------------------------ formatting, as Jinja filters
def f_n(x) -> str:
    return f"{x:,.0f}"


def f_dec(x, d=2) -> str:
    return f"{x:.{d}f}"


def f_pct(x, d=0) -> str:
    return f"{100 * x:.{d}f}%"


def f_signed(x, d=2) -> str:
    """Signed, except that a value that rounds to zero is written without a sign."""
    return f"{0:.{d}f}" if round(x, d) == 0 else f"{x:+.{d}f}"


def f_iv(lo: float, hi: float, d: int = 2) -> str:
    """An interval. A bound that is not zero gets enough decimals not to print as zero."""

    def bound(v: float) -> str:
        k = d
        while k < 4 and v != 0 and round(v, k) == 0:
            k += 1
        return f_signed(v, k)

    return f"[{bound(lo)}, {bound(hi)}]"


def f_word(k: int) -> str:
    return WORDS[k] if 0 <= k < len(WORDS) else str(k)


def f_and(items) -> str:
    items = [str(i) for i in items]
    if not items:
        raise ValueError("an empty list reached the text; the sentence needs a branch for it")
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def f_rng(t, d=2) -> str:
    return f"{t[0]:.{d}f} to {t[1]:.{d}f}"


def f_plural(k: int, word: str) -> str:
    return f"{f_word(k)} {word}" + ("" if k == 1 else "s")


def f_date(iso: str) -> str:
    months = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]
    y, m, d = (int(x) for x in iso[:10].split("-"))
    return f"{d} {months[m - 1]} {y}"


def commit() -> tuple[str, str]:
    """(short commit, ref for links) of the build: GitHub's, else git's, else none."""
    sha = os.environ.get("GITHUB_SHA")
    if not sha:
        r = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=False
        )
        sha = r.stdout.strip() if r.returncode == 0 else ""
    return (sha[:7], sha) if sha else ("", "main")


def environment() -> jinja2.Environment:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(TEMPLATES),
        undefined=jinja2.StrictUndefined,
        autoescape=False,  # the templates are HTML and embed SVG; text from tables goes through |e
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters.update(
        n=f_n,
        dec=f_dec,
        pct=f_pct,
        signed=f_signed,
        word=f_word,
        andlist=f_and,
        rng=f_rng,
        date=f_date,
    )
    env.globals.update(
        plural=f_plural,
        iv=f_iv,
        len=len,
        abs=abs,
        round=round,
        min=min,
        max=max,
        sorted=sorted,
        sum=sum,
        zip=zip,
    )
    return env


def same_flood_sections(TM: dict) -> list[dict]:
    """The two panels of the place-and-time figure, at the narrower window."""
    pl, tc = TM["place"][0], TM["table"][0]
    if tc["record"] != "cerf" or pl["w"] != tc["w"]:
        raise ValueError("the timing tables are not in the order the figure reads them in")
    models = (("google", "Google 2026", charts3.C26), ("glofas", "GloFAS v4", charts3.INC))
    half = f"{TM['share']:.0%}"
    left = {m: pl[m]["no_units"] + pl[m]["no_points"] for m, _, _ in models}
    return [
        {
            "name": "EM-DAT's highest years: place and time",
            "compare": "same place and dates, other years",
            "subs": (
                f"A hit passes when at least {half} of the river points in the admin units the flood names are in flood within {pl['w']} days of it.",
            ),
            "groups": [
                {
                    "model": name,
                    "colour": col,
                    "k": pl[m]["in_place"],
                    "n": pl[m]["placed"],
                    "bk": pl[m]["base_in"],
                    "bn": pl[m]["base_years"],
                }
                for m, name, col in models
            ],
            "foot": f"Not checked: {left['google']} of Google's {pl['google']['hits']} hits and {left['glofas']} of GloFAS v4's {pl['glofas']['hits']}, where EM-DAT gives no usable place.",
        },
        {
            "name": "CERF flood-response years: time only",
            "compare": "same dates, other years",
            "subs": (
                f"A hit passes when at least {half} of the river points the model flags that year are in flood in the {2 * tc['w']} days before approval.",
                "CERF records no place, so the points can be anywhere in the country.",
            ),
            "groups": [
                {
                    "model": name,
                    "colour": col,
                    "k": tc[m]["in_window"],
                    "n": tc[m]["checked"],
                    "bk": tc[m]["base_in"],
                    "bn": tc[m]["base_years"],
                }
                for m, name, col in models
            ],
            "foot": f"Not checked: {tc['google']['not_checked']} of Google's {tc['google']['hits']} hits and {tc['glofas']['not_checked']} of GloFAS v4's {tc['glofas']['hits']}, in years with anticipatory allocations only.",
        },
    ]


def figures(F: dict) -> dict:
    I, A = F["impact"], load.rows("impact_eval/agreement_hist.csv")
    TM = F["timing"]
    classes = [
        ("1k-5k", "1,000 to 5,000 km²", "var(--ok)"),
        ("5k-50k", "5,000 to 50,000 km²", "var(--mid)"),
        (">50k", "over 50,000 km²", "var(--warn)"),
    ]

    def hist(metric, title, sub, ticks, xlabel, log):
        series, edges = [], None
        for cls, lab, col in classes:
            r = sorted(load.where(A, metric=metric, size_class=cls), key=lambda x: int(x["bin"]))
            edges = [float(x["lower"]) for x in r] + [float(r[-1]["upper"])]
            series.append((lab, col, [int(x["count"]) for x in r], int(r[0]["n_points"])))
        return charts.hist(series, title, sub, edges, ticks, xlabel, log=log)

    y0, y1 = I["years"]
    Q, c5, e5 = F["q"], I["c5"], I["e5"]
    q1_rows = [{**r, "sub": r["desc"], "gl_name": r["glofas"]} for r in Q["rows"]]
    q2_rows = [
        {
            "name": "Years CERF funded a flood response",
            "sub": f"Every year with a CERF rapid-response flood allocation in a country, {I['first_year']} to {y1}",
            "n": c5["n_impact_years"],
            "g": c5["hits_google"],
            "gl": c5["hits_glofas"],
            "fa_g": c5["fa_google"],
            "fa_gl": c5["fa_glofas"],
        },
        {
            "name": "EM-DAT's highest years for people affected",
            "sub": f"The years with the most people affected by floods in each country, about 6 of its 25, 2000 to {y1}",
            "n": e5["n_impact_years"],
            "g": e5["hits_google"],
            "gl": e5["hits_glofas"],
            "fa_g": e5["fa_google"],
            "fa_gl": e5["fa_glofas"],
        },
    ]
    grid = load.js("impact_eval/points/grid.json")
    kept = {p["iso3"]: p for p in I["points_table"]}
    example = []
    for iso in ("NGA", "SOM"):
        pts = load.rows(f"impact_eval/points/{iso}.csv")
        if len(pts) != kept[iso]["kept"]:
            raise ValueError(f"{iso}: {len(pts)} points in its file, {kept[iso]['kept']} in the summary")
        name = charts2.country_name(kept[iso]["country"])
        example.append({"name": name, "n": len(pts), "svg": maps.points_plain(pts, grid, f"river points in {name}")})
    E = F["example"]
    return {
        "worked": charts3.worked(
            f"{E['name']}, {E['years'][0]} to {E['years'][-1]}: the country test year by year",
            (
                "Bars: the share of the country's river points whose highest flow that year reached their own 5-year level.",
                "Solid: the bar is in the country's top fifth for that model, so the test counts the year as a flood year. Pale: it is not.",
                "A shaded column is a CERF year: a solid bar in one is a hit.",
            ),
            E["years"],
            [
                ("Google 2026", charts.C26, E["google"]["share"], E["google"]["flag"]),
                ("GloFAS v4", charts.INC, E["glofas"]["share"], E["glofas"]["flag"]),
            ],
            ("CERF", E["cerf"]),
        ),
        "points_example": example,
        "method_maps": [
            {
                "label": lab,
                "n": E["step"][m]["flagged"],
                "svg": maps.points_flagged(
                    E["step"]["points"], grid, f"flag_{m}", col,
                    f"{lab}: river points of {E['name']} at or above their own 5-year level in {E['step']['year']}",
                ),
            }
            for m, lab, col in (("google", "Google 2026", charts.C26), ("glofas", "GloFAS v4", charts.INC))
        ],
        "q1": charts3.caught(
            "Floods recorded at the frameworks' river gauges, and how many each model also shows",
            (
                "A flood here is one measured at a real river gauge, by the framework's own definition. A model catches it",
                "when its simulation of the past shows a flood at about the same time. A false alarm is a flood in the",
                "model that the gauge did not record.",
            ),
            q1_rows,
            "recorded floods the model catches",
            ("Google 2026", "GloFAS"),
        ),
        "q2_pooled": charts3.caught(
            f"Flood years in the humanitarian record flagged by each model, {I['n_scored']} countries pooled",
            (
                "One count per country and calendar year. A model flags a year when the share of the country's river",
                "points in flood is among its highest, about 1 year in 5. A false alarm is a flagged year the record does not hold.",
            ),
            q2_rows,
            "years of the record flagged",
            ("Google 2026", "GloFAS v4"),
        ),
        "q2_countries": charts3.split(
            "Number of countries where each model scores higher",
            (
                "CERF years by the critical success index at the 5-year level, EM-DAT by rank correlation with people affected.",
                f"{I['n_scored']} countries. The CERF bar leaves out {f_and(I['csi_none'])}, with no allocation year from 2006 to {I['years'][1]}.",
            ),
            [
                {"label": "CERF flood-response years", **Q["countries"]["cerf"]},
                {"label": "EM-DAT people affected", **Q["countries"]["emdat"]},
            ],
            ("Google's model higher", "equal", "GloFAS v4 higher"),
        ),
        "auc": charts3.auc(
            "Does each model put flood years above other years? ROC AUC, with no trigger level",
            (
                "The share of pairs of one event year and one other year in which the model's flood-season peak is higher in the event year.",
                "1 is a perfect ordering and 0.5 is chance. Right of each panel: event years of the years scored. Few event years make wide intervals.",
            ),
            F["auc"]["rows"],
            F["auc"]["events"],
        ),
        "same_flood": charts3.passes(
            "Of each model's hits, how many were at the place and time of the recorded flood",
            (
                "Dark bar: the model's hits. Pale bar: each hit's check moved to the same dates in the model's other flagged years in that country.",
                "A dark bar well above its pale bar means the hits follow the recorded flood and not only the flood season.",
                *(
                    ()
                    if TM["complete"]
                    else (
                        f"Partial: {TM['n_countries']} of {TM['n_test']} countries scored so far.",
                    )
                ),
            ),
            same_flood_sections(TM),
        ),
        "timeline": charts3.timeline(
            "When each model has rivers in flood, and when a flood was recorded",
            (
                "Line: the share of the country's river points at or above their own 5-year level, day by day. Each country is cut into two strips of years.",
                "Shaded month: an EM-DAT flood with people affected started in it. Triangle: the day CERF approved a flood allocation.",
            ),
            F["timing"]["chart"],
            (2000, I["years"][1]),
        ),
        "proxy_summary": charts.proxy_summary(F["proxy"]),
        "proxy_heatmap": charts.proxy_heatmap(F["proxy"]),
        "som_corr": charts.som_corr(F["som"]),
        "som_pod": charts.som_pod(F["som"]),
        "npl": charts.npl(F["npl"]),
        "nga": charts.nga(F["nga"]),
        "tcd": charts.tcd(F["tcd"]),
        "bgd": charts.bgd(F["bgd"]),
        "gauge": charts2.gauge(F["gauge"]),
        "ledger": charts2.ledger(),
        "paired": charts2.paired(F["ledger"]),
        "country_rho": charts2.countries(
            I["per_e5"],
            I["names"],
            "rho_emdat_google",
            "rho_emdat_glofas",
            "Rank correlation of the country score with EM-DAT people affected, 2000 to 2024, 5-year level",
            "Within each country: its years ranked by the share of river points in flood, against the same years ranked by people affected.",
            -0.6,
            1.0,
            (-0.5, -0.25, 0, 0.25, 0.5, 0.75, 1.0),
        ),
        "country_csi": charts2.countries(
            I["per_c5"],
            I["names"],
            "csi_google",
            "csi_glofas",
            "Critical success index against CERF rapid-response flood years, 2006 to 2024, 5-year level",
            "Within each country: allocation years caught over those caught, missed and falsely flagged. No index where there is no allocation year.",
            0.0,
            1.0,
            (0, 0.25, 0.5, 0.75, 1.0),
        ),
        "agree_rho": hist(
            "rho_daily",
            "How closely Google's model and GloFAS v4 move together from day to day, by river size",
            f"Every matched river point in the {I['n_scored']} countries with a CERF flood allocation, one line per size of river. Rank correlation of the two daily series, {y0} to {y1}.",
            (0, 0.25, 0.5, 0.75, 1.0),
            "daily Spearman correlation",
            False,
        ),
        "agree_ratio": hist(
            "ratio_rp5",
            "Google's 5-year flood level divided by GloFAS v4's at the same point, by river size",
            "A histogram of the matched river points, one line per size of river. 1 means the two levels are equal.",
            (0.1, 0.25, 0.5, 1, 2, 4, 10),
            "Google level / GloFAS level at 5 years",
            True,
        ),
    }


def station_maps(F: dict) -> dict:
    return {
        u["slug"]: maps.station(u, load.js(f"stations/maps/{u['slug']}.json"))
        for u in F["stations"]["used"]
    }


def country_maps(F: dict) -> list[dict]:
    grid = load.js("impact_eval/points/grid.json")
    out = []
    for p in F["impact"]["points_table"]:
        if not p["kept"]:
            continue
        svg, stats = maps.country(load.rows(f"impact_eval/points/{p['iso3']}.csv"), grid)
        if stats["n"] != p["kept"]:
            raise ValueError(
                f"{p['iso3']}: {stats['n']} points in its file, {p['kept']} kept in the summary"
            )
        low = F["agree"]["low_by_country"][p["iso3"]]["n_low"]
        if stats["low"] != low:
            raise ValueError(
                f"{p['iso3']}: {stats['low']} points drawn as barely correlated, {low} in low_agreement.csv"
            )
        out.append({**p, "name": charts2.country_name(p["country"]), "svg": svg, **stats})
    return out


def manifest_groups() -> list[tuple[str, list]]:
    """The manifest by folder, with the per-station and per-country files as one row each."""
    titles = {
        "coverage": "What the releases hold",
        "stations": "Stations and their basins",
        "proxy": "Reforecast against reanalysis",
        "rescore": "Gauge tests",
        "ledger": "Six frameworks year by year",
        "impact_eval": "Every CERF flood country",
    }
    groups: dict[str, list] = {t: [] for t in titles.values()}
    folded: dict[str, list] = {}
    for rel, e in load.manifest().items():
        top = rel.split("/")[0]
        if top not in titles:
            raise ValueError(
                f"results/{rel}: a folder the data page does not know; add it to manifest_groups"
            )
        parts = rel.split("/")
        if len(parts) == 3:  # stations/maps/<slug>.json, impact_eval/points/<iso3>.csv
            folded.setdefault("/".join(parts[:2]), []).append((rel, e))
        else:
            groups[titles[top]].append((rel, e))
    for folder, items in folded.items():
        first = items[0][1]
        row = (
            {**first, "rows": sum(i[1].get("rows", 0) for i in items)}
            if "rows" in first
            else dict(first)
        )
        row["inputs"] = {**first["inputs"], "files": len(items)}
        groups[titles[folder.split("/")[0]]].append((folder + "/", row))
    return [(t, sorted(v)) for t, v in groups.items() if v]


def lead_times(frameworks: dict) -> dict[str, str]:
    """Review id -> the lead times a framework's trigger fires at, from reference/frameworks.toml."""
    out = {}
    for key, fw in frameworks.items():
        if key == "published":
            continue
        parts = []
        if "action_lead_days" in fw:
            parts.append(f"action {fw['action_lead_days']['value']} d")
        if "readiness_lead_days" in fw:
            parts.append(f"readiness {fw['readiness_lead_days']['value']} d")
        if parts:
            out[key] = ", ".join(parts)
    return out


def build(out: Path) -> list[str]:
    problems = provenance.check()
    if problems:
        return ["results/ does not match its manifest:", *problems]
    F, C = facts.build()
    env = environment()
    short, ref = commit()
    figs = figures(F)
    ctx = {
        "F": F,
        "fig": figs,
        "holds": C.holds,
        "is_true": C.value,
        "repo": REPO_URL,
        "kb": KB_URL,
        "review": load.ref("review")["framework"],
        "ref": load.ref("frameworks"),
        "manifest": load.manifest(),
        "smaps": station_maps(F),
        "cmaps": country_maps(F),
        "rho_bins": maps.RHO_BINS,
        "groups": manifest_groups(),
        "lead_times": lead_times(load.ref("frameworks")),
    }
    pages = {
        "benchmark/index.html": ("benchmark.html.j2", "../"),
        "benchmark/handout/index.html": ("handout.html.j2", "../../"),
        "stations/index.html": ("stations.html.j2", "../"),
        "points/index.html": ("points.html.j2", "../"),
        "outline/index.html": ("outline.html.j2", "../"),
        "data/index.html": ("data.html.j2", "../"),
    }
    rendered = {}
    ctx["outline_html"], rendered["outline/outline.md"] = outline.render(env, ctx)
    for path, (tpl, root) in pages.items():
        build_info = {"commit": short, "ref": ref, "checks": "@@CHECKS@@"}
        rendered[path] = env.get_template(tpl).render(**ctx, home=root, root=root, build=build_info)
    problems = C.problems()
    if problems:
        return problems
    if not (LANDING / "index.html").exists():
        return [f"{LANDING}/index.html is missing: the landing page is part of the site"]
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(LANDING, out, ignore=shutil.ignore_patterns("README.md"))
    for path, html in rendered.items():
        p = out / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(html.replace("@@CHECKS@@", C.summary()))
    # the tables themselves, so every number on the site can be opened
    shutil.copytree(REPO / "results", out / "data" / "results")
    (out / ".nojekyll").write_text("")
    return []


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--out", type=Path, default=REPO / "_site")
    a = p.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        problems = build(Path(tmp) / "site")
        if problems:
            for x in problems:
                print(x, file=sys.stderr)
            print(f"site not built: {len(problems)} problem(s)", file=sys.stderr)
            return 1
        if a.out.exists():
            shutil.rmtree(a.out)
        shutil.copytree(Path(tmp) / "site", a.out)
    n = sum(1 for _ in a.out.rglob("*") if _.is_file())
    print(f"site built: {a.out} ({n} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
