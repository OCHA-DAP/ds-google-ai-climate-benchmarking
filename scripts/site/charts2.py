"""The larger figures: the year ledger, the paired comparison, the gauge tests, and the
country panels of the 61-country evaluation. Drawing only; see charts.py."""

from __future__ import annotations

import load
from charts import C23, C26, INC, INK, LINE, QUIET, dumbbell, esc, head, svg_open, wrap
from load import opt

OLD = "var(--old)"  # Google's earlier model as the incumbent, in the per-station gauge chart

LEDGER_COLS = [
    ("framework_fired", "framework\nbacktest", "flag"),
    ("incumbent", "designed on\n{inc}", "flag"),
    ("grrr_2026", "GRRR\n2026", "flag"),
    ("observed", "gauge\n{obs}", "flag"),
    ("grrr_2023", "GRRR 2023\n{g23}", "flag"),
    ("emdat_basin", "EM-DAT basin\naffected", "num"),
    ("cerf_total_usd", "CERF flood\nUS$", "cerf"),
]
RATE_KEY = {
    "framework_fired": ("fired_n", "baseline_years"),
    "incumbent": ("incumbent_n", "incumbent_years"),
    "grrr_2023": ("grrr_2023_n", "grrr_2023_years"),
    "grrr_2026": ("grrr_2026_n", "baseline_years"),
    "observed": ("observed_n", "observed_years"),
}


def fmt_big(v) -> str:
    if v >= 1e6:
        return f"{v / 1e6:.1f}M"
    if v >= 1e3:
        return f"{v / 1e3:.0f}k"
    return f"{v:.0f}"


def short(fw: str) -> str:
    return fw.replace(" (Chatara)", "").replace(" (Bahadurabad)", "")


def panel_caption(rt: dict, ref: dict) -> str:
    """One line under a ledger panel's title: what the trigger reads and what its own backtest
    covered, both from reference/frameworks.toml."""
    reads = ref[rt["ref_key"]]["runs_on"]["value"]
    if opt(rt["backtest_start"]) is None:
        back = "No backtest years published for this version."
    else:
        back = f"Its own backtest covers {float(rt['backtest_start']):.0f} to {float(rt['backtest_end']):.0f}."
    return f"Trigger reads {reads}. {back}"


def ledger() -> str:
    rows = load.rows("ledger/year_ledger.csv")
    rates = {r["framework"]: r for r in load.rows("ledger/rates.csv")}
    ref = load.ref("frameworks")
    corr = {
        (r["framework"], r["column"], r["impact"]): r for r in load.rows("ledger/impact_corr.csv")
    }
    CORR_ROWS = [
        ("emdat_basin", "rho", "ρ vs EM-DAT basin"),
        ("cerf_flood_usd", "rho", "ρ vs CERF RR US$"),
        ("emdat_basin", "hmf", "EM-DAT hit/miss/FA"),
        ("cerf_flood_usd", "hmf", "CERF RR hit/miss/FA"),
    ]
    fws = list(dict.fromkeys(r["framework"] for r in rows))
    years = sorted({int(r["year"]) for r in rows})
    cw, rh = 80, 15
    hd = 118  # title, trigger line, column headers, rates
    panel_w = 70 + cw * len(LEDGER_COLS)
    per_row = 2
    panel_h = hd + rh * len(years) + 10 + 4 * rh + 14 + 26
    w = 24 + per_row * (panel_w + 24)
    nrows = (len(fws) + per_row - 1) // per_row
    h = 112 + nrows * (panel_h + 16)
    title = "Year by year: the framework's backtest, the model it was designed on, GRRR 2026, the observed record, impact and CERF funding"
    out = [svg_open(w, h, title, 10.5)]
    out += head(
        "Year by year: who said flood, and what followed",
        "Key pair bracketed: the model each framework was designed on against GRRR 2026. One rule for every model and gauge column: Weibull level at the framework's return period on the same baseline years.",
        "Under each header: flags in the baseline and the implied return period. Each panel's second line: what the trigger reads and the years its own backtest covered.",
        "Bottom rows: each column's yearly flags against EM-DAT people affected in events touching the basin, and CERF rapid-response flood US$:",
        "Spearman with half the bootstrap 90% interval, then hits / misses / false alarms against the impact years. Anticipatory years are out of the statistics; CERF cells: orange rapid response, green anticipatory.",
        "Dashed cell: no record for that year. Outlined box: the baseline years the levels were fitted on.",
    )
    for fi, fw in enumerate(fws):
        px = 24 + (fi % per_row) * (panel_w + 24)
        py = 112 + (fi // per_row) * (panel_h + 16)
        d = {int(r["year"]): r for r in rows if r["framework"] == fw}
        rt = rates[fw]
        inc = rt["incumbent_label"]
        same23 = inc == "GRRR 2023"
        out.append(
            f"<text x='{px}' y='{py + 14}' font-size='12.5' font-weight='600' fill='{INK}'>{esc(short(fw))}</text>"
        )
        out.append(
            f"<text x='{px + panel_w - 4}' y='{py + 14}' text-anchor='end' fill='{QUIET}' font-size='9.5'>Weibull RP{float(rt['rp']):g} on {rt['baseline_start']}–{rt['baseline_end']}</text>"
        )
        for li, line in enumerate(wrap(panel_caption(rt, ref), 150)[:2]):
            out.append(
                f"<text x='{px}' y='{py + 29 + li * 11}' fill='{INK}' font-size='9'>{esc(line)}</text>"
            )
        hy = py + 62
        bx0, bx1 = px + 70 + 1 * cw + 3, px + 70 + 3 * cw - 3
        out.append(
            f"<path d='M{bx0} {hy - 4} v-4 H{bx1} v4' fill='none' stroke='var(--accent)' stroke-width='1.2'/>"
        )
        out.append(
            f"<text x='{(bx0 + bx1) / 2}' y='{hy - 11}' text-anchor='middle' fill='var(--accent)' font-size='8.5' font-weight='600'>key comparison</text>"
        )
        nums = {}
        for key, _lab, kind in LEDGER_COLS:
            if kind == "num":
                vals = [opt(d[y][key]) for y in years]
                nums[key] = max([v for v in vals if v is not None] or [1])
        for ci, (key, lab, _kind) in enumerate(LEDGER_COLS):
            cx = px + 70 + ci * cw + cw / 2
            lab = lab.format(
                inc=inc, g23="(= designed on)" if same23 else "secondary", obs=rt["observed_label"]
            )
            if key == "incumbent" and ", " in inc:
                # one model per season: the two names take the two header lines
                lab = "\n".join(part.replace(" in ", " ") for part in inc.split(", "))
            strong = key in ("incumbent", "grrr_2026")
            for li, line in enumerate(lab.split("\n")):
                out.append(
                    f"<text x='{cx}' y='{hy + li * 11}' text-anchor='middle' fill='{INK if strong else QUIET}' font-size='9.5' font-weight='{600 if strong and li == 1 else 400}'>{esc(line)}</text>"
                )
            if key in RATE_KEY and not (key == "grrr_2023" and same23):
                n, N = opt(rt[RATE_KEY[key][0]]), opt(rt[RATE_KEY[key][1]])
                if n is not None and N:
                    out.append(
                        f"<text x='{cx}' y='{hy + 22}' text-anchor='middle' fill='{INK}' font-size='8.5' font-weight='600'>{n:.0f} of {N:.0f}</text>"
                    )
                    if n:
                        out.append(
                            f"<text x='{cx}' y='{hy + 32}' text-anchor='middle' fill='{INK}' font-size='8.5'>1-in-{N / n:.1f}</text>"
                        )
        b0, b1 = int(rt["baseline_start"]), int(rt["baseline_end"])
        nflag = sum(
            1 for k, _l, kd in LEDGER_COLS if kd == "flag" and not (k == "grrr_2023" and same23)
        )
        by0 = py + hd - 12 + years.index(b0) * rh
        out.append(
            f"<rect x='{px + 70 - 1}' y='{by0 - 1}' width='{cw * nflag + 2}' height='{rh * (b1 - b0 + 1) + 2}' rx='3' fill='var(--fg)' fill-opacity='0.035' stroke='var(--fg)' stroke-opacity='0.35' stroke-width='1'/>"
        )
        for yi, y in enumerate(years):
            ry = py + hd - 12 + yi * rh
            out.append(
                f"<text x='{px + 62}' y='{ry + 11}' text-anchor='end' fill='{INK}' font-size='9.5'>{y}</text>"
            )
            for ci, (key, _lab, kind) in enumerate(LEDGER_COLS):
                cx = px + 70 + ci * cw
                if key == "grrr_2023" and same23:
                    continue
                v = opt(d[y][key])
                if v is None:
                    out.append(
                        f"<rect x='{cx + 1}' y='{ry + 1}' width='{cw - 2}' height='{rh - 2}' fill='none' stroke='{LINE}' stroke-dasharray='2 2'/>"
                    )
                    continue
                if kind == "cerf":
                    rr, aa = opt(d[y]["cerf_flood_usd"]) or 0, opt(d[y]["cerf_aa_usd"]) or 0
                    if rr and aa:
                        out.append(
                            f"<rect x='{cx + 1}' y='{ry + 1}' width='{cw / 2 - 1}' height='{rh - 2}' rx='2' fill='var(--warn)' fill-opacity='0.75'/>"
                        )
                        out.append(
                            f"<rect x='{cx + cw / 2}' y='{ry + 1}' width='{cw / 2 - 1}' height='{rh - 2}' rx='2' fill='var(--ok)' fill-opacity='0.75'/>"
                        )
                    else:
                        out.append(
                            f"<rect x='{cx + 1}' y='{ry + 1}' width='{cw - 2}' height='{rh - 2}' rx='2' fill='{'var(--ok)' if aa else 'var(--warn)'}' fill-opacity='0.75'/>"
                        )
                    out.append(
                        f"<text x='{cx + cw / 2}' y='{ry + 11}' text-anchor='middle' fill='{INK}' font-size='9' font-weight='600'>{fmt_big(v)}</text>"
                    )
                elif kind == "flag":
                    fill = "var(--accent)" if v >= 1 else "var(--line)"
                    op = (0.9 if v >= 1 else 0.5) * (0.55 if key == "grrr_2023" else 1)
                    out.append(
                        f"<rect x='{cx + 1}' y='{ry + 1}' width='{cw - 2}' height='{rh - 2}' rx='2' fill='{fill}' fill-opacity='{op:.2f}'/>"
                    )
                else:
                    frac = v / nums[key] if nums[key] else 0
                    out.append(
                        f"<rect x='{cx + 1}' y='{ry + 1}' width='{cw - 2}' height='{rh - 2}' rx='2' fill='var(--warn)' fill-opacity='{0.12 + 0.75 * frac:.2f}'/>"
                    )
                    out.append(
                        f"<text x='{cx + cw / 2}' y='{ry + 11}' text-anchor='middle' fill='{INK}' font-size='9'>{fmt_big(v)}</text>"
                    )
        cy0 = py + hd - 12 + len(years) * rh + 10
        out.append(
            f"<line x1='{px}' x2='{px + panel_w - 4}' y1='{cy0 - 4}' y2='{cy0 - 4}' stroke='{LINE}'/>"
        )
        for ri, (imp, stat, lab) in enumerate(CORR_ROWS):
            ry = cy0 + ri * rh
            out.append(
                f"<text x='{px + 62}' y='{ry + 11}' text-anchor='end' fill='{INK}' font-size='8.5'>{esc(lab)}</text>"
            )
            n_shown = max(
                (
                    int(c["n"]) if stat == "rho" else int(c["n_scored"])
                    for (f_, _k, i_), c in corr.items()
                    if f_ == fw and i_ == imp
                ),
                default=None,
            )
            for ci, (key, _lab, kind) in enumerate(LEDGER_COLS):
                cx = px + 70 + ci * cw
                if kind != "flag" or (key == "grrr_2023" and same23):
                    if (
                        key in (imp, "cerf_total_usd" if imp == "cerf_flood_usd" else imp)
                        and n_shown
                    ):
                        out.append(
                            f"<text x='{cx + cw / 2}' y='{ry + 11}' text-anchor='middle' fill='{QUIET}' font-size='8.5'>n = {n_shown}</text>"
                        )
                    continue
                c = corr.get((fw, key, imp))
                strong = key in ("incumbent", "grrr_2026")
                dashed = f"<rect x='{cx + 1}' y='{ry + 1}' width='{cw - 2}' height='{rh - 2}' fill='none' stroke='{LINE}' stroke-dasharray='2 2'/>"
                if stat == "rho":
                    r = opt(c["r"]) if c else None
                    if r is None:
                        out.append(dashed)
                        continue
                    lo, hi = opt(c["r_lo"]), opt(c["r_hi"])
                    half = (hi - lo) / 2 if lo is not None and hi is not None else None
                    fill = "var(--accent)" if r >= 0 else "var(--warn)"
                    out.append(
                        f"<rect x='{cx + 1}' y='{ry + 1}' width='{cw - 2}' height='{rh - 2}' rx='2' fill='{fill}' fill-opacity='{0.08 + 0.7 * min(abs(r), 1):.2f}'/>"
                    )
                    txt = f"{r:+.2f}" + (f" ±{half:.2f}" if half is not None else "")
                    out.append(
                        f"<text x='{cx + cw / 2}' y='{ry + 11}' text-anchor='middle' fill='{INK}' font-size='8.5' font-weight='{600 if strong else 400}'>{txt}</text>"
                    )
                else:
                    if not c or not int(c["n_scored"]):
                        out.append(dashed)
                        continue
                    hh, m, f = int(c["hits"]), int(c["misses"]), int(c["false_alarms"])
                    score = hh / (hh + m) if hh + m else 0
                    out.append(
                        f"<rect x='{cx + 1}' y='{ry + 1}' width='{cw - 2}' height='{rh - 2}' rx='2' fill='var(--accent)' fill-opacity='{0.08 + 0.6 * score:.2f}'/>"
                    )
                    out.append(
                        f"<text x='{cx + cw / 2}' y='{ry + 11}' text-anchor='middle' fill='{INK}' font-size='9' font-weight='{600 if strong else 400}'>{hh} / {m} / {f}</text>"
                    )
        fy = cy0 + len(CORR_ROWS) * rh + 12
        ce = corr.get((fw, "grrr_2026", "emdat_basin")) or {}
        cc = corr.get((fw, "grrr_2026", "cerf_flood_usd")) or {}
        aa = (ce.get("aa_years_excluded") or "").replace(",", ", ") or "none"
        out.append(
            f"<text x='{px}' y='{fy}' fill='{QUIET}' font-size='8.5'>Impact years on the baseline: EM-DAT basin at Weibull RP{float(rt['rp']):g}, {(ce.get('impact_years') or 'none').replace(',', ', ')}; every CERF rapid-response year, {(cc.get('impact_years') or 'none').replace(',', ', ')}.</text>"
        )
        out.append(
            f"<text x='{px}' y='{fy + 12}' fill='{QUIET}' font-size='8.5'>Anticipatory years out of every statistic: {esc(aa)}. ± is half the bootstrap 90% interval; columns closer than that are not distinguishable.</text>"
        )
    out.append("</svg>")
    return "".join(out)


def paired(L: dict) -> str:
    """GRRR 2026 minus the incumbent on the framework-years of each window: impact years caught,
    false alarms and the critical success index, each with a bootstrap 90% interval."""
    rows = load.rows("ledger/paired.csv")
    fws = list(dict.fromkeys(r["framework"] for r in rows))
    measures = [
        ("emdat_basin", "EM-DAT basin, people affected"),
        ("cerf_flood_usd", "CERF rapid response, US$"),
    ]
    panels = [
        ("diff", "impact years caught", -10, 6, 2),
        ("fa_diff", "false alarms", -10, 6, 2),
        ("csi_diff", "CSI, hits / (hits + misses + false alarms)", -0.75, 0.5, 0.25),
    ]
    w, rh, label_w, pw, gap = 1250, 20, 170, 240, 22
    y0 = 84
    h = y0 + (len(fws) * rh + 44) * len(measures) + 26
    title = "GRRR 2026 minus the model each framework was designed on, at the framework's own level, against the impact record"
    out = [svg_open(w, h, title)]
    out += head(
        title,
        "Over all framework-years of each comparison window: impact years caught, false alarms (years flagged that were not impact years) and the critical success index.",
        "Bar: bootstrap 90% interval over the window years; the pooled row sums the same resamples across frameworks. Left of zero: fewer with the 2026 model.",
        "Fewer impact years caught is worse, fewer false alarms is better, lower CSI is worse. Right: CSI 2026 v incumbent, impact years caught of N, false alarms, framework-years.",
    )
    y = y0
    for key, mtitle in measures:
        out.append(f"<text x='8' y='{y}' font-weight='600' fill='{INK}'>{esc(mtitle)}</text>")
        y += 10
        for p, (dk, ptitle, xmin, xmax, step) in enumerate(panels):
            x0 = label_w + 10 + p * (pw + gap)
            x1 = x0 + pw
            sx = lambda v, x0=x0, x1=x1, xmin=xmin, xmax=xmax: (
                x0 + (v - xmin) / (xmax - xmin) * (x1 - x0)
            )
            out.append(
                f"<text x='{x0}' y='{y - 2}' fill='{QUIET}' font-size='10'>{esc(ptitle)}</text>"
            )
            tick = xmin
            while tick <= xmax + 1e-9:
                out.append(
                    f"<line x1='{sx(tick):.1f}' x2='{sx(tick):.1f}' y1='{y + 4}' y2='{y + 4 + rh * len(fws)}' stroke='{LINE}' stroke-opacity='{1 if abs(tick) < 1e-9 else 0.5}'/>"
                )
                lab = f"{tick:+.2f}".rstrip("0").rstrip(".") if step < 1 else f"{int(tick):+d}"
                out.append(
                    f"<text x='{sx(tick):.1f}' y='{y + rh * len(fws) + 16}' text-anchor='middle' fill='{QUIET}' font-size='9'>{lab if abs(tick) > 1e-9 else '0'}</text>"
                )
                tick += step
            for i, fw in enumerate(fws):
                r = load.one(rows, "paired", framework=fw, impact=key)
                cy = y + 4 + i * rh + rh / 2
                pooled = fw.startswith("All")
                if p == 0:
                    out.append(
                        f"<text x='{x0 - 10}' y='{cy + 4:.1f}' text-anchor='end' fill='{INK}' font-weight='{600 if pooled else 400}'>{esc(short(fw))}</text>"
                    )
                lo, hi, d = (opt(r[dk + s]) for s in ("_lo", "_hi", ""))
                if lo is not None and hi is not None:
                    out.append(
                        f"<line x1='{sx(max(lo, xmin)):.1f}' x2='{sx(min(hi, xmax)):.1f}' y1='{cy:.1f}' y2='{cy:.1f}' stroke='{C26}' stroke-width='{5 if pooled else 3}' stroke-opacity='0.45' stroke-linecap='round'/>"
                    )
                out.append(
                    f"<circle cx='{sx(max(min(d, xmax), xmin)):.1f}' cy='{cy:.1f}' r='{5 if pooled else 4}' fill='{C26}'/>"
                )
                if p == 2:
                    out.append(
                        f"<text x='{x1 + 10}' y='{cy + 4:.1f}' fill='{INK}' font-size='10'>CSI {float(r['csi_grrr_2026']):.2f} v {float(r['csi_incumbent']):.2f} · {r['hits_grrr_2026']} v {r['hits_incumbent']} of {r['n_impact_years']} · FA {r['fa_grrr_2026']} v {r['fa_incumbent']} · {r['n_years']} yrs</text>"
                    )
        y += rh * len(fws) + 44
    out.append("</svg>")
    return "".join(out)


def gauge(G: dict) -> str:
    """GRRR 2026 against the incumbent on each gauge test, per station: rank correlation with
    the observed record, share of observed events caught, false-alarm ratio and CSI. Point
    results, no intervals, and no pooled row because the event units differ."""
    rows = G["used"]
    panels = [
        ("rho", "rank ρ with the observed record"),
        ("pod", "observed events caught, share of N"),
        ("far", "false-alarm ratio, FA / (hits + FA)"),
        ("csi", "CSI, hits / (hits + misses + FA)"),
    ]

    def vals(r):
        return {
            "rho": (r["rho_inc"], r["rho26"]),
            "pod": (r["h_inc"] / r["n"], r["h26"] / r["n"]),
            "far": (
                r["fa_inc"] / (r["h_inc"] + r["fa_inc"]) if r["h_inc"] + r["fa_inc"] else None,
                r["fa26"] / (r["h26"] + r["fa26"]) if r["h26"] + r["fa26"] else None,
            ),
            "csi": (r["csi_inc"], r["csi26"]),
        }

    w, rh, label_w, pw, gap = 1250, 20, 215, 185, 18
    y0 = 82
    h = y0 + rh * len(rows) + 50
    title = "Gauge tests: GRRR 2026 against the model each framework was designed on, per station"
    out = [svg_open(w, h, title)]
    out += head(
        title,
        "Per station: rank correlation with the observed record where the test reports one, observed events caught, false alarms (model events matching none) and the critical success index.",
        "The segment joins the incumbent to GRRR 2026; right of the incumbent is better except for the false-alarm ratio. Both models of a pair on one threshold convention. Point results, no intervals.",
        "Right: CSI 2026 v incumbent, events caught of N, false alarms. No pooled row: episodes, crossings, severe floods and peak years are different units.",
    )
    y = y0
    for p, (_dk, ptitle) in enumerate(panels):
        x0 = label_w + 10 + p * (pw + gap)
        x1 = x0 + pw
        out.append(f"<text x='{x0}' y='{y - 4}' fill='{QUIET}' font-size='10'>{esc(ptitle)}</text>")
        for t in (0, 0.25, 0.5, 0.75, 1):
            tx = x0 + t * (x1 - x0)
            out.append(
                f"<line x1='{tx:.1f}' x2='{tx:.1f}' y1='{y + 2}' y2='{y + 2 + rh * len(rows)}' stroke='{LINE}' stroke-opacity='{1 if t in (0, 1) else 0.5}'/>"
            )
            out.append(
                f"<text x='{tx:.1f}' y='{y + rh * len(rows) + 14}' text-anchor='middle' fill='{QUIET}' font-size='9'>{t:g}</text>"
            )
    xr = label_w + 10 + len(panels) * (pw + gap) - gap + 12
    prev = None
    for i, r in enumerate(rows):
        cy = y + 2 + i * rh + rh / 2
        fw = r["framework"]
        if fw != prev:
            if i:
                out.append(
                    f"<line x1='8' x2='{w - 8}' y1='{cy - rh / 2:.1f}' y2='{cy - rh / 2:.1f}' stroke='{LINE}'/>"
                )
            out.append(
                f"<text x='8' y='{cy + 4:.1f}' fill='{INK}' font-weight='600'>{esc(fw)}</text>"
            )
            first = True
            prev = fw
        out.append(
            f"<text x='{label_w}' y='{cy + 4:.1f}' text-anchor='end' fill='{INK}'>{esc(r['station'])}</text>"
        )
        v = vals(r)
        composite = ", " in r["incumbent"]  # one model per season (Somalia)
        inc_col = OLD if r["incumbent"].startswith("GRRR") else INC
        for p, (dk, _) in enumerate(panels):
            x0 = label_w + 10 + p * (pw + gap)
            sx = lambda t, x0=x0: x0 + t * pw
            vi, v6 = v[dk]
            if vi is None and v6 is None:
                if first:
                    out.append(
                        f"<text x='{x0 + pw / 2:.1f}' y='{cy + 4:.1f}' text-anchor='middle' fill='{QUIET}' font-size='9'>not in this test</text>"
                    )
                continue
            if vi is not None and v6 is not None:
                out.append(
                    f"<line x1='{sx(vi):.1f}' x2='{sx(v6):.1f}' y1='{cy:.1f}' y2='{cy:.1f}' stroke='{QUIET}' stroke-width='2' stroke-opacity='0.6'/>"
                )
            # GRRR 2026 filled, the incumbent an open ring on top, so a tie shows both
            if v6 is not None:
                out.append(f"<circle cx='{sx(v6):.1f}' cy='{cy:.1f}' r='4.5' fill='{C26}'/>")
            if vi is not None:
                dash = " stroke-dasharray='2.2 1.6'" if composite else ""
                col = INC if composite else inc_col
                out.append(
                    f"<circle cx='{sx(vi):.1f}' cy='{cy:.1f}' r='5.5' fill='none' stroke='{col}' stroke-width='2.4'{dash}/>"
                )
        first = False
        out.append(
            f"<text x='{xr}' y='{cy + 4:.1f}' fill='{INK}' font-size='10'>CSI {r['csi26']:.2f} v {r['csi_inc']:.2f} · {r['h26']} v {r['h_inc']} of {r['n']} · FA {r['fa26']} v {r['fa_inc']}</text>"
        )
    ly = y + 2 + rh * len(rows) + 36
    out.append(
        f"<circle cx='16' cy='{ly - 4}' r='5.5' fill='none' stroke='{INC}' stroke-width='2.4'/><text x='28' y='{ly}' fill='{QUIET}'>GloFAS v4</text>"
    )
    out.append(
        f"<circle cx='110' cy='{ly - 4}' r='5.5' fill='none' stroke='{OLD}' stroke-width='2.4'/><text x='122' y='{ly}' fill='{QUIET}'>GRRR 2023, Google's earlier model (Nigeria)</text>"
    )
    out.append(
        f"<circle cx='400' cy='{ly - 4}' r='5.5' fill='none' stroke='{INC}' stroke-width='2.4' stroke-dasharray='2.2 1.6'/><text x='412' y='{ly}' fill='{QUIET}'>Somalia: GRRR 2023 for Gu, GloFAS v5 for Deyr</text>"
    )
    out.append(
        f"<circle cx='720' cy='{ly - 4}' r='4.5' fill='{C26}'/><text x='730' y='{ly}' fill='{QUIET}'>GRRR November 2026</text>"
    )
    out.append("</svg>")
    return "".join(out)


SHORT_NAMES = {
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
    "Republic of the Sudan": "Sudan",
    "Republic of Congo": "Congo",
}


def country_name(name: str) -> str:
    return SHORT_NAMES.get(name, name)


def countries(
    per: dict, names: dict, key_g: str, key_f: str, title: str, subtitle: str, xmin, xmax, ticks
) -> str:
    """One row per country at the 5-year level, GloFAS to Google, sorted by Google's value."""
    r = [
        (country_name(names[u]), v[key_f], v[key_g])
        for u, v in per.items()
        if not (v[key_g] is None and v[key_f] is None)
    ]
    r.sort(key=lambda t: t[2] if t[2] is not None else -9, reverse=True)
    return dumbbell(
        title,
        subtitle,
        [(lab, f, g, None, None, False) for lab, f, g in r],
        "GloFAS v4",
        xmin=xmin,
        xmax=xmax,
        ticks=ticks,
        label_w=140,
        show23=False,
        pub_label="",
        legend26="Google 2026",
    )
