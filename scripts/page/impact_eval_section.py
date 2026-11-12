"""Section 4 of the working page: Google 2026 vs GloFAS v4 in every CERF rapid-response
flood country, against EM-DAT and CERF, and the agreement between the two models.

Built from outputs/impact_eval/ (scripts/impact_eval/*). Returns an HTML fragment; the
figures are inline SVG on the page's CSS tokens, as charts.py does. Google is the accent
colour and GloFAS the incumbent colour throughout, the convention of the rest of the page.
"""

from __future__ import annotations

import csv
import math
from pathlib import Path

import charts
from charts import INK, LINE, QUIET, esc

OUT = Path(charts.REPO) / "impact_eval"
GOOGLE, GLOFAS = "var(--accent)", "var(--inc)"
CLASSES = [("1k-5k", "1,000 to 5,000 km²"), ("5k-50k", "5,000 to 50,000 km²"), (">50k", "over 50,000 km²")]


SHORT = {
    "Democratic Republic of the Congo": "DR Congo",
    "Lao People's Democratic Republic": "Lao PDR",
    "Islamic Republic of Iran": "Iran",
    "Bolivia (Plurinational State of)": "Bolivia",
    "Venezuela (Bolivarian Republic of)": "Venezuela",
    "United Republic of Tanzania": "Tanzania",
    "Democratic People's Republic of Korea": "DPR Korea",
    "Syrian Arab Republic": "Syria",
    "Republic of Moldova": "Moldova",
    "Bosnia and Herzegovina": "Bosnia and Herz.",
    "Central African Republic": "Central African Rep.",
}


def rows(name):
    with open(OUT / name) as f:
        return list(csv.DictReader(f))


def fl(x):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(v) else v


def dumbbell_countries(stats, names, col_g, col_f, title, subtitle, xmin, xmax, ticks, fmt="{:.2f}"):
    """One row per country at RP 5, GloFAS to Google, sorted by the Google value."""
    r = []
    for s in stats:
        g, f = fl(s[col_g]), fl(s[col_f])
        if g is None and f is None:
            continue
        r.append((names.get(s["unit"], s["unit"]), f, g))
    r.sort(key=lambda t: (t[2] if t[2] is not None else -9), reverse=True)
    return charts.dumbbell(
        title,
        subtitle,
        [(lab, f, g, None, None, False) for lab, f, g in r],
        "GloFAS v4",
        xmin=xmin,
        xmax=xmax,
        ticks=ticks,
        label_w=140,
        width=760,
        fmt=fmt,
        inc_color=GLOFAS,
        show23=False,
        pub_label="",
    )


def hist(series, title, subtitle, xmin, xmax, bins, ticks, xlabel, log=False, width=760, height=230):
    """Stepped outlines, one per series ((label, colour, values)), density on a shared axis."""
    x0, x1, y0, y1 = 48, width - 16, 50, height - 44
    sx = lambda v: x0 + (v - xmin) / (xmax - xmin) * (x1 - x0)
    edges = [xmin + (xmax - xmin) * i / bins for i in range(bins + 1)]
    polys, peak = [], 0.0
    for lab, col, vals in series:
        vv = [math.log(v) if log else v for v in vals if v is not None and (not log or v > 0)]
        vv = [v for v in vv if not math.isnan(v)]
        counts = [0] * bins
        for v in vv:
            i = int((v - xmin) / (xmax - xmin) * bins)
            if 0 <= i < bins:
                counts[i] += 1
        n = max(len(vv), 1)
        dens = [c / n for c in counts]
        peak = max(peak, max(dens))
        polys.append((lab, col, dens, len(vv)))
    sy = lambda d: y1 - d / peak * (y1 - y0) if peak else y1
    out = [f"<svg viewBox='0 0 {width} {height}' role='img' aria-label='{esc(title)}' font-family='var(--body)' font-size='11'>"]
    out.append(f"<text x='8' y='18' font-size='14' font-weight='600' fill='{INK}'>{esc(title)}</text>")
    out.append(f"<text x='8' y='36' fill='{QUIET}'>{esc(subtitle)}</text>")
    for t in ticks:
        v = math.log(t) if log else t
        out.append(f"<line x1='{sx(v):.1f}' x2='{sx(v):.1f}' y1='{y0}' y2='{y1}' stroke='{LINE}'/>")
        out.append(f"<text x='{sx(v):.1f}' y='{y1 + 14}' text-anchor='middle' fill='{QUIET}' font-size='10'>{t:g}</text>")
    out.append(f"<line x1='{x0}' x2='{x1}' y1='{y1}' y2='{y1}' stroke='{LINE}'/>")
    out.append(f"<text x='{(x0 + x1) / 2:.0f}' y='{height - 6}' text-anchor='middle' fill='{QUIET}' font-size='10'>{esc(xlabel)}</text>")
    for lab, col, dens, n in polys:
        pts = []
        for i, d in enumerate(dens):
            pts.append(f"{sx(edges[i]):.1f},{sy(d):.1f}")
            pts.append(f"{sx(edges[i + 1]):.1f},{sy(d):.1f}")
        out.append(f"<polyline points='{' '.join(pts)}' fill='none' stroke='{col}' stroke-width='2' stroke-linejoin='round'><title>{esc(lab)}: {n:,} points</title></polyline>")
    lx = x0
    for lab, col, dens, n in polys:
        out.append(f"<line x1='{lx}' x2='{lx + 16}' y1='{y0 - 8}' y2='{y0 - 8}' stroke='{col}' stroke-width='2'/>")
        out.append(f"<text x='{lx + 22}' y='{y0 - 4}' fill='{QUIET}'>{esc(lab)} ({n:,})</text>")
        lx += 40 + 6.2 * len(f"{lab} ({n:,})")
    out.append("</svg>")
    return "".join(out)


def agreement_points():
    import pandas as pd

    return pd.read_parquet(OUT / "agreement_points.parquet")


def build():
    co = rows("countries.csv")
    names = {c["iso3"]: SHORT.get(c["country"], c["country"]) for c in co}
    st = rows("impact_stats.csv")
    pooled = {(s["measure"], s["rp"]): s for s in st if s["unit"].startswith("pooled")}
    per = [s for s in st if not s["unit"].startswith("pooled")]
    ag = rows("agreement_summary.csv")
    ps = rows("points_summary.csv")
    cy = rows("country_year.csv")
    top = rows("top_emdat_years.csv")
    n_countries = len({s["unit"] for s in per})
    n_points = sum(int(p["kept"]) for p in ps)
    n_outlets = sum(int(p["outlets"]) for p in ps)
    drops = {k: sum(int(p.get(k, 0) or 0) for p in ps) for k in ("uparea_below_min", "cell_taken", "area_mismatch", "no_cell_within_radius")}

    # pooled headline table
    def cell_rho(s, m):
        v, lo, hi = fl(s[f"rho_emdat_{m}"]), fl(s[f"rho_emdat_{m}_lo"]), fl(s[f"rho_emdat_{m}_hi"])
        return f"{v:.2f} <small>[{lo:.2f}, {hi:.2f}]</small>" if v is not None and lo is not None else "n/a"

    def two(s):
        return (
            f"<td class='num'>{int(float(s['hits_google']))} / {int(float(s['hits_glofas']))} of {int(float(s['n_impact_years']))}</td><td class='num'>{int(float(s['fa_google']))} / {int(float(s['fa_glofas']))}</td>"
            f"<td class='num'>{fl(s['csi_google']):.2f} / {fl(s['csi_glofas']):.2f} <small>[{fl(s['csi_diff_lo']):+.2f}, {fl(s['csi_diff_hi']):+.2f}]</small></td>"
        )

    prow_e, prow_c = [], []
    for rp in ("2", "5", "10"):
        e, c = pooled[("emdat_top_years", rp)], pooled[("cerf_allocation_year", rp)]
        prow_e.append(f"<tr><td class='num'>{rp}</td><td class='num'>{cell_rho(e, 'google')}</td><td class='num'>{cell_rho(e, 'glofas')}</td>{two(e)}</tr>")
        prow_c.append(f"<tr><td class='num'>{rp}</td>{two(c)}</tr>")
    e5, c5 = pooled[("emdat_top_years", "5")], pooled[("cerf_allocation_year", "5")]

    per5_e = [s for s in per if s["rp"] == "5" and s["measure"] == "emdat_top_years"]
    per5_c = [s for s in per if s["rp"] == "5" and s["measure"] == "cerf_allocation_year"]
    fig_rho = dumbbell_countries(per5_e, names, "rho_emdat_google", "rho_emdat_glofas", "Spearman of the country score against EM-DAT people affected, 2000 to 2024, at the 5-year level", "One row per country, GloFAS v4 to Google 2026; the number is Google's", -0.6, 1.0, (-0.5, -0.25, 0, 0.25, 0.5, 0.75, 1.0))
    fig_csi = dumbbell_countries(per5_c, names, "csi_google", "csi_glofas", "Critical success index against CERF rapid-response flood years, 2006 to 2024, at the 5-year level", "Hits over hits plus misses plus false alarms; countries with no allocation year in the window have no index", 0.0, 1.0, (0, 0.25, 0.5, 0.75, 1.0))
    wins = sum(1 for s in per5_e if fl(s["rho_emdat_google"]) is not None and fl(s["rho_emdat_glofas"]) is not None and fl(s["rho_emdat_google"]) > fl(s["rho_emdat_glofas"]))
    ties_n = sum(1 for s in per5_e if fl(s["rho_emdat_google"]) is not None and fl(s["rho_emdat_glofas"]) is not None)
    cwins = sum(1 for s in per5_c if fl(s["csi_google"]) is not None and fl(s["csi_glofas"]) is not None and fl(s["csi_google"]) > fl(s["csi_glofas"]))
    closs = sum(1 for s in per5_c if fl(s["csi_google"]) is not None and fl(s["csi_glofas"]) is not None and fl(s["csi_google"]) < fl(s["csi_glofas"]))
    cn = sum(1 for s in per5_c if fl(s["csi_google"]) is not None and fl(s["csi_glofas"]) is not None)

    # agreement
    pts = agreement_points()
    pts = pts[pts.complete]
    import pandas as pd

    pts["cls"] = pd.cut(pts.uparea_glofas_km2, [1000, 5000, 50000, float("inf")], labels=[c[0] for c in CLASSES])
    cols = ["var(--ok)", "#c9a227", "var(--warn)"]
    fig_rho_hist = hist(
        [(lab, cols[i], pts.loc[pts.cls == key, "rho_daily"].tolist()) for i, (key, lab) in enumerate(CLASSES)],
        "Daily agreement between the two reanalyses, by river size",
        "Spearman of the daily series at each kept point, 1981 to 2024, after the one-day stamp shift; share of points per bin",
        -0.2, 1.0, 48, (0, 0.25, 0.5, 0.75, 1.0), "daily Spearman correlation",
    )
    fig_ratio_hist = hist(
        [(lab, cols[i], pts.loc[pts.cls == key, "ratio_rp5"].tolist()) for i, (key, lab) in enumerate(CLASSES)],
        "How far apart the two models' 5-year levels are, by river size",
        "Google's 5-year Weibull level over GloFAS's at the same point; 1 means equal, the axis is logarithmic",
        math.log(0.1), math.log(10), 48, (0.1, 0.25, 0.5, 1, 2, 4, 10), "Google level / GloFAS level at 5 years", log=True,
    )
    arow = []
    for a in ag:
        if a["unit"] != "all":
            continue
        lab = "all rivers" if a["size_class"] == "all" else dict(CLASSES)[a["size_class"]]
        arow.append(
            f"<tr><td>{lab}</td><td class='num'>{int(a['n_points']):,}</td><td class='num'>{fl(a['rho_daily_median']):.2f}</td><td class='num'>{100 * fl(a['share_rho_daily_lt_0.3']):.0f}%</td><td class='num'>{fl(a['rho_amax_median']):.2f}</td><td class='num'>{fl(a['ratio_rp5_median']):.2f}</td><td class='num'>{100 * fl(a['ratio_rp5_within_1.5']):.0f}%</td><td class='num'>{fl(a['kappa_rp5_median']):.2f}</td><td class='num'>{int(float(a['both_rp5'])):,} / {int(float(a['google_only_rp5'])):,} / {int(float(a['glofas_only_rp5'])):,}</td></tr>"
        )
    a_all = next(a for a in ag if a["unit"] == "all" and a["size_class"] == "all")
    a_big = next(a for a in ag if a["unit"] == "all" and a["size_class"] == ">50k")
    a_small = next(a for a in ag if a["unit"] == "all" and a["size_class"] == "1k-5k")

    # worst EM-DAT years
    by_iso = {}
    for t in top:
        by_iso.setdefault(t["iso3"], []).append(t)
    trow = []
    for iso in sorted(by_iso, key=lambda i: names.get(i, i)):
        chips = []
        for t in sorted(by_iso[iso], key=lambda t: -float(t["emdat_affected"] or 0)):
            if float(t["emdat_affected"] or 0) <= 0:
                continue
            g, f = fl(t["score_google_rp5"]), fl(t["score_glofas_rp5"])
            aff = float(t["emdat_affected"])
            cerf = " · CERF" if fl(t["cerf_usd"]) and fl(t["cerf_usd"]) > 0 else ""
            chips.append(
                f"<span class='chip' title='{t['year']}: {aff:,.0f} affected{cerf}; share of points over the 5-year level: Google {g:.0%}, GloFAS {f:.0%}'>"
                f"<b>{t['year']}</b><i style='--g:{g:.3f};--f:{f:.3f}'></i>{'<u>C</u>' if cerf else ''}</span>"
            )
        trow.append(f"<tr><td>{esc(names.get(iso, iso))}</td><td class='chips'>{''.join(chips)}</td></tr>")

    # points audit
    prows = "".join(
        f"<tr><td class='iso'>{p['iso3']}</td><td>{esc(names.get(p['iso3'], p['iso3']))}</td><td class='num'>{int(p['outlets']):,}</td><td class='num'>{int(p['kept']):,}</td><td class='num'>{int(p.get('uparea_below_min', 0) or 0):,}</td><td class='num'>{int(p.get('cell_taken', 0) or 0):,}</td><td class='num'>{int(p.get('area_mismatch', 0) or 0):,}</td></tr>"
        for p in sorted(ps, key=lambda p: -int(p["kept"]))
    )
    usd = sum(float(c["usd"]) for c in co) / 1e6
    napp = sum(int(c["applications"]) for c in co)

    return f"""
<style>
.chips{{display:flex;flex-wrap:wrap;gap:6px}}
.chip{{display:inline-flex;align-items:center;gap:5px;font-size:12px;border:1px solid var(--line);border-radius:4px;padding:2px 6px;background:var(--panel);white-space:nowrap}}
.chip b{{font-weight:500}} .chip u{{text-decoration:none;color:var(--warn);font-size:10px;font-weight:600}}
.chip i{{display:inline-block;width:34px;height:10px;border:1px solid var(--line);border-radius:2px;background:linear-gradient(to right,var(--accent) calc(var(--g)*100%),transparent calc(var(--g)*100%)) top/100% 50% no-repeat,linear-gradient(to right,var(--inc) calc(var(--f)*100%),transparent calc(var(--f)*100%)) bottom/100% 50% no-repeat}}
.legend-chip{{display:inline-flex;align-items:center;gap:6px;margin-right:14px;font-size:12.5px;color:var(--muted)}}
.legend-chip i{{display:inline-block;width:14px;height:10px;border-radius:2px}}
</style>
<h2 id="countries">4. Every country CERF has funded a flood response in: the two reanalyses against the impact record, and against each other</h2>
<p>The frameworks above test the models at a handful of stations. This section asks the wider question the grant poses: across every country where CERF has actually paid for a flood, does either model's history of extreme years line up with the years people were affected and the years CERF paid, and do the two models agree with each other? It compares Google's November 2026 reanalysis with the GloFAS v4 reanalysis, 1981 to 2024, in the {len(co)} countries with at least one CERF rapid-response flood application since 2006 ({napp} applications, US${usd:,.0f}M). Reanalysis against reanalysis: no GloFAS reforecast is held, so the forecast-at-lead question is a follow-on.</p>
<p><strong>Points.</strong> Google's {n_outlets:,} sub-basin outlets in these countries were each matched to the GloFAS river cell within 10 km whose drainage area is closest to the sub-basin's HydroBASINS area, and kept when that cell drains at least 1,000 km² and the two areas agree within a factor of two: {n_points:,} points, one river cell in both models. Dropped: {drops['uparea_below_min']:,} under 1,000 km², {drops['cell_taken']:,} sharing a cell with a better-matched neighbour, {drops['area_mismatch']:,} with no cell of matching area in range. The table at the end gives the audit per country; {len(co) - n_countries} of the {len(co)} countries ({', '.join(sorted(names[c['iso3']] for c in co if c['iso3'] not in {s['unit'] for s in per}))}) have no river of 1,000 km² and drop out of everything below. Because the rule picks by area, a kept pair's area ratio is not evidence that it is the same river; the independent check is the share of points on rivers over 50,000 km² whose daily correlation is under 0.3, {100 * fl(a_big['share_rho_daily_lt_0.3']):.0f}% here, against {100 * fl(a_small['share_rho_daily_lt_0.3']):.0f}% on rivers under 5,000 km². Most of the small-river cases are Saharan channels in Algeria, Libya, Sudan, Niger and Chad where GloFAS keeps the channel dry (a mean flow of zero at nine in ten of the near-zero points) and Google does not, a model difference rather than a matching error.</p>
<p><strong>Scoring.</strong> One rule for both models and no shipped thresholds: at each point, the Weibull level at 2, 5 and 10 years from the model's own annual maxima over 1981 to 2024, a point-year flagged when its maximum reaches the level, and the country-year score the share of points flagged, a national flood-extent index. Impact is EM-DAT people affected by floods per year (2000 to 2024; about a tenth of events carry no count, and such a year reads as zero, so the event count is kept beside it) and CERF rapid-response flood funding per year (2006 on, from the public OneGMS feed). They are reported apart: EM-DAT records impact, a CERF allocation records a response decision. Two tests. The Spearman correlation of the score with EM-DAT affected, with a bootstrap 90% interval over years. And a 2x2 in the year-ledger convention: model years are the years whose score reaches the score's own Weibull level at the return period, impact years are either the years whose EM-DAT count reaches its own level at that return period or any year with a CERF rapid-response flood allocation; hits, false alarms and the critical success index (CSI, hits over hits plus misses plus false alarms), and the Google minus GloFAS difference with a bootstrap interval. The 2-year rows flag about half the years on each side by construction, so the 5-year rows are the ones to read. Levels are fitted on the same 1981 to 2024 years the flags are counted over, for both models alike, so these are in-sample hindcast rates that compare the two models; they are not forecast skill. Pooled rows rank score and impact within each country before pooling, so a large country does not dominate.</p>
<div class="finding"><strong>Across the {n_countries} countries, the two reanalyses are close on the humanitarian record; Google's is ahead on the CERF record and correlates more with EM-DAT, and on EM-DAT's worst years the difference is within noise.</strong> This is a national share-of-rivers index, not the frameworks' trigger points, so it is a wider and coarser test than the headline above. At the 5-year level, pooled over every country-year, the country score correlates with EM-DAT people affected at {fl(e5['rho_emdat_google']):.2f} [{fl(e5['rho_emdat_google_lo']):.2f}, {fl(e5['rho_emdat_google_hi']):.2f}] for Google against {fl(e5['rho_emdat_glofas']):.2f} [{fl(e5['rho_emdat_glofas_lo']):.2f}, {fl(e5['rho_emdat_glofas_hi']):.2f}] for GloFAS. Against the CERF allocation years Google's CSI is {fl(c5['csi_google']):.2f} to GloFAS's {fl(c5['csi_glofas']):.2f}, a difference of {fl(c5['csi_diff']):+.2f} with an interval of [{fl(c5['csi_diff_lo']):+.2f}, {fl(c5['csi_diff_hi']):+.2f}] that excludes zero; against EM-DAT's worst years it is {fl(e5['csi_google']):.2f} to {fl(e5['csi_glofas']):.2f}, [{fl(e5['csi_diff_lo']):+.2f}, {fl(e5['csi_diff_hi']):+.2f}], which does not. Country by country, Google's EM-DAT correlation is the higher in {wins} of {ties_n}, and its CERF CSI is higher in {cwins}, lower in {closs} and equal in {cn - cwins - closs} of {cn} countries with an allocation year in the window. Both correlations are modest: a national share-of-rivers index against a national affected count is a coarse pairing, and these records cannot resolve a small difference. The two models agree with each other far less than either agrees with the record's ranking: the median daily correlation between them is {fl(a_all['rho_daily_median']):.2f} ({fl(a_big['rho_daily_median']):.2f} on rivers over 50,000 km², {fl(a_small['rho_daily_median']):.2f} under 5,000 km²), their 5-year levels are within a factor 1.5 at {100 * fl(a_all['ratio_rp5_within_1.5']):.0f}% of points, and their 5-year exceedance years at a point have a kappa of {fl(a_all['kappa_rp5_median']):.2f}: of the point-years either model flags at 5 years, {100 * int(float(a_all['both_rp5'])) / (int(float(a_all['both_rp5'])) + int(float(a_all['google_only_rp5'])) + int(float(a_all['glofas_only_rp5']))):.0f}% are flagged by both.</div>
<div class="wrap"><table class="plan">
<tr><th class="num">Return period</th><th class="num">Spearman with EM-DAT affected, Google 2026 [90% interval]</th><th class="num">GloFAS v4 [90% interval]</th><th class="num">EM-DAT's worst years caught, Google / GloFAS</th><th class="num">false alarms</th><th class="num">CSI, Google / GloFAS [interval of the difference]</th></tr>
{''.join(prow_e)}
</table></div>
<div class="wrap"><table class="plan">
<tr><th class="num">Return period</th><th class="num">CERF allocation years caught, Google / GloFAS</th><th class="num">false alarms</th><th class="num">CSI, Google / GloFAS [interval of the difference]</th></tr>
{''.join(prow_c)}
</table></div>
<p class="note">Pooled over {n_countries} countries, each country-year ranked within its country first. EM-DAT: 2000 to 2024. CERF: 2006 to 2024, allocation years are any year with a rapid-response flood application; 2025 and 2026 applications fall outside the scored years.</p>
<figure class="fig">{fig_rho}</figure>
<figure class="fig">{fig_csi}</figure>
<h3>The two models against each other</h3>
<p>Per kept point over 1981 to 2024: the Spearman correlation of the two daily series after the one-day shift (GloFAS stamps the end of the 24-hour window, Google the start), the correlation of the annual maxima, the ratio of the two models' Weibull levels, and the concordance of the years each flags. Summarised by river size, because agreement should fall on small rivers, and it does. Medians across points; ρ is Spearman, κ is Cohen's kappa of the two models' yearly 5-year flags at a point.</p>
<div class="wrap"><table class="plan">
<tr><th>Rivers</th><th class="num">points</th><th class="num">daily ρ</th><th class="num">ρ under 0.3</th><th class="num">annual-max ρ</th><th class="num">5-yr level ratio</th><th class="num">within 1.5×</th><th class="num">5-yr κ</th><th class="num">5-yr point-years both / Google only / GloFAS only</th></tr>
{''.join(arow)}
</table></div>
<figure class="fig">{fig_rho_hist}</figure>
<figure class="fig">{fig_ratio_hist}</figure>
<h3>The worst EM-DAT years, and what each model saw</h3>
<p>Each country's five worst flood years by people affected since 2000, worst first. The bar under the year is the share of the country's points over the 5-year level that year, <span class="legend-chip"><i style="background:var(--accent)"></i>Google on top</span><span class="legend-chip"><i style="background:var(--inc)"></i>GloFAS below</span>; <span class="legend-chip"><u style="color:var(--warn);font-weight:600;text-decoration:none">C</u> marks a year CERF funded a rapid response</span>. Hover for the numbers.</p>
<div class="wrap"><table class="plan">{''.join(trow)}</table></div>
<details><summary>Point audit per country: outlets, kept, and the drops by reason</summary>
<div class="wrap"><table class="plan"><tr><th></th><th>Country</th><th class="num">Google outlets</th><th class="num">kept points</th><th class="num">under 1,000 km²</th><th class="num">cell taken</th><th class="num">area mismatch</th></tr>{prows}</table></div>
</details>
<p class="note">Method and parameters: <code>docs/superpowers/specs/2026-11-11-impact-evaluation-design.md</code>; code <code>scripts/impact_eval/</code>; per-point and per-country tables on the team blob under <code>projects/ds-google-ai-climate-benchmarking/processed/impact_eval/</code>. Both reanalyses are read in place, Google from its public bucket and GloFAS from the team's mirror (the GloFAS mirror page describes it); the full run over the 61 countries took about an hour and a half from a laptop. Open for the team: the score unit (country-year here, or EM-DAT events with a window), the reducer (share of points here, or the highest return period reached), and whether CERF years belong in the headline or as context.</p>
"""
