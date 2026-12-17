"""Inline SVG figures for the site. Drawing only.

Every function takes the facts it draws (from `facts.py`) and returns an SVG string. Titles say
what is plotted; what the data show is said in the text beside the figure, where each
statement is tied to a check. Colours come from the page's CSS tokens, so they follow the theme.
No library, and nothing is read from disk here.
"""

from __future__ import annotations

import math

INK, QUIET, LINE = "var(--fg)", "var(--muted)", "var(--line)"
C23, C26, PUB, INC = "var(--muted)", "var(--accent)", "var(--fg)", "var(--inc)"
AMBER, RED = "#c9a227", "#b23a3a"


def esc(s) -> str:
    return (
        str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("'", "&#39;")
    )


def tone(v, good=0.95, mid=0.9, bad=0.5) -> str:
    """Fill for a correlation cell."""
    if v is None:
        return "var(--line)"
    if v >= good:
        return "var(--ok)"
    if v >= mid:
        return AMBER
    if v >= bad:
        return "var(--warn)"
    return RED


def svg_open(w, h, label, size=11) -> str:
    return f"<svg viewBox='0 0 {w} {h}' role='img' aria-label='{esc(label)}' font-family='var(--body)' font-size='{size}'>"


def head(title, *subtitles) -> list[str]:
    out = [f"<text x='8' y='18' font-size='14' font-weight='600' fill='{INK}'>{esc(title)}</text>"]
    for i, s in enumerate(subtitles):
        out.append(f"<text x='8' y='{36 + 14 * i}' fill='{QUIET}'>{esc(s)}</text>")
    return out


def wrap(text, n):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        if len(cur) + len(w_) + 1 > n and cur:
            lines.append(cur)
            cur = w_
        else:
            cur = (cur + " " + w_).strip()
    if cur:
        lines.append(cur)
    return lines


# ----------------------------------------------------------------------------- reforecast against reanalysis
def proxy_heatmap(P: dict) -> str:
    rows = P["table"]
    leads = list(range(1, 11))
    x0, y0, cw, rh = 232, 68, 42, 19
    w, h = x0 + cw * len(leads) + 130, y0 + rh * len(rows) + 44
    title = "Reforecast against reanalysis: rank correlation of seasonal peaks, by station and lead"
    out = [svg_open(w, h, title)]
    out += head(
        title,
        f"Cell: Spearman ρ of seasonal peaks, reforecast against reanalysis on the same day, issues from {P['first_issue_year']}.",
        "Right: reforecast ÷ reanalysis on days above the 2-year level at lead 7.",
    )
    for j, L in enumerate(leads):
        out.append(
            f"<text x='{x0 + j * cw + cw / 2}' y='{y0 - 6}' text-anchor='middle' fill='{QUIET}'>lead {L}</text>"
        )
    out.append(
        f"<text x='{x0 + cw * len(leads) + 12}' y='{y0 - 6}' fill='{QUIET}'>ratio, lead 7</text>"
    )
    prev = None
    for i, r in enumerate(rows):
        y = y0 + i * rh
        if prev is not None and r["framework"] != prev:
            out.append(f"<line x1='8' x2='{w - 8}' y1='{y - 1}' y2='{y - 1}' stroke='{LINE}'/>")
        prev = r["framework"]
        label = r["label"].replace("NGA ", "Benue ").replace(" (tributary outlier)", " (tributary)")
        out.append(
            f"<text x='{x0 - 8}' y='{y + 13}' text-anchor='end' fill='{INK}'>{esc(label[:34])}</text>"
        )
        for j, L in enumerate(leads):
            v = r["rho"][L]
            x = x0 + j * cw
            out.append(
                f"<rect x='{x + 1}' y='{y + 1}' width='{cw - 2}' height='{rh - 2}' rx='2' fill='{tone(v)}' fill-opacity='0.85'/>"
            )
            out.append(
                f"<text x='{x + cw / 2}' y='{y + 13}' text-anchor='middle' fill='#fff' font-size='10'>{v:.2f}</text>"
            )
        r7 = r["ratio"][7]
        bx = x0 + cw * len(leads) + 12
        if r7 is not None:
            bw = min(r7, 1.2) / 1.2 * 90
            out.append(
                f"<rect x='{bx}' y='{y + 5}' width='{bw:.1f}' height='{rh - 10}' fill='{C26}' fill-opacity='0.7'/>"
            )
            out.append(
                f"<text x='{bx + 100}' y='{y + 13}' fill='{INK}' font-size='10'>{r7:.2f}</text>"
            )
        else:
            out.append(
                f"<text x='{bx}' y='{y + 13}' fill='{QUIET}' font-size='10'>no days above 2-yr</text>"
            )
    one = x0 + cw * len(leads) + 12 + 1 / 1.2 * 90
    out.append(
        f"<line x1='{one:.1f}' x2='{one:.1f}' y1='{y0}' y2='{y0 + rh * len(rows)}' stroke='{INK}' stroke-dasharray='3 3' stroke-opacity='0.5'/>"
    )
    ly = y0 + rh * len(rows) + 22
    for k, (c, t) in enumerate(
        [
            ("var(--ok)", "ρ ≥ 0.95"),
            (AMBER, "0.90 to 0.95"),
            ("var(--warn)", "0.50 to 0.90"),
            (RED, "below 0.50"),
        ]
    ):
        out.append(
            f"<rect x='{8 + k * 150}' y='{ly - 10}' width='14' height='12' rx='2' fill='{c}' fill-opacity='0.85'/><text x='{26 + k * 150}' y='{ly}' fill='{QUIET}'>{t}</text>"
        )
    out.append(f"<text x='{8 + 4 * 150}' y='{ly}' fill='{QUIET}'>Dashed line: ratio 1.0.</text>")
    out.append("</svg>")
    return "".join(out)


def proxy_summary(P: dict) -> str:
    rows = P["leads"]
    LMAX = 16
    x0, x1, y0, rh, w = 200, 560, 88, 46, 760
    h = y0 + rh * len(rows) + 58
    sx = lambda L: x0 + L / LMAX * (x1 - x0)
    title = "Leads where the reanalysis stands in for the reforecast, against each framework's lead time"
    out = [svg_open(w, h, title, 11.5)]
    out += head(
        title,
        f"Green bar: leads where every trigger station of the framework keeps seasonal-peak ρ ≥ {P['holds']}; lighter: some stations only.",
        "Markers: the framework's action lead (filled) and readiness lead (hollow). Grey: beyond the Google reforecast's 10 days.",
    )
    out.append(
        f"<rect x='{sx(10):.1f}' y='{y0 - 8}' width='{sx(LMAX) - sx(10):.1f}' height='{rh * len(rows) + 8}' fill='{LINE}' fill-opacity='0.35'/>"
    )
    for L in range(0, LMAX + 1, 2):
        out.append(
            f"<line x1='{sx(L):.1f}' x2='{sx(L):.1f}' y1='{y0 - 8}' y2='{y0 + rh * len(rows)}' stroke='{LINE}'/>"
        )
        out.append(
            f"<text x='{sx(L):.1f}' y='{y0 - 12}' text-anchor='middle' fill='{QUIET}' font-size='10'>{L} d</text>"
        )
    for i, g in enumerate(rows):
        lo, hi = g["lo"], g["hi"]
        y = y0 + i * rh + rh / 2
        out.append(
            f"<text x='{x0 - 10}' y='{y - 2:.1f}' text-anchor='end' fill='{INK}' font-weight='600'>{esc(g['framework'])}</text>"
        )
        out.append(
            f"<text x='{x0 - 10}' y='{y + 12:.1f}' text-anchor='end' fill='{QUIET}' font-size='9.5'>{esc(g['note'])}</text>"
        )
        out.append(
            f"<rect x='{sx(0):.1f}' y='{y - 9:.1f}' width='{max(sx(hi) - sx(0), 2):.1f}' height='18' rx='3' fill='var(--ok)' fill-opacity='0.25'/>"
        )
        out.append(
            f"<rect x='{sx(0):.1f}' y='{y - 9:.1f}' width='{max(sx(lo) - sx(0), 2):.1f}' height='18' rx='3' fill='var(--ok)' fill-opacity='0.75'/>"
        )
        n = g["n_stations"]
        lab = (
            f"{n} station{'s' if n > 1 else ''} to {lo} d"
            if lo == hi
            else f"{lo} to {hi} d, weakest {g['weakest'].split(' (')[0].replace('NGA ', 'Benue ')}"
        )
        out.append(
            f"<text x='{sx(hi) + 8:.1f}' y='{y + 4:.1f}' fill='{INK}' font-size='10'>{esc(lab)}</text>"
        )
        for lead, filled in [(g["action"], True), (g["readiness"], False)]:
            if lead is None:
                continue
            col = "var(--ok)" if lead <= lo else (AMBER if lead <= hi else "var(--warn)")
            px = sx(lead)
            tri = f"{px:.1f},{y - 12:.1f} {px - 6:.1f},{y - 22:.1f} {px + 6:.1f},{y - 22:.1f}"
            out.append(
                f"<polygon points='{tri}' fill='{col if filled else 'var(--panel)'}' stroke='{col}' stroke-width='1.5'/>"
            )
    ly = y0 + rh * len(rows) + 18
    out.append(
        f"<text x='8' y='{ly}' fill='{QUIET}'>Marker colour: green inside the range for every station, amber for some, orange outside it. Readiness legs past 10 days run on GloFAS.</text>"
    )
    out.append("</svg>")
    return "".join(out)


# ----------------------------------------------------------------------------- dumbbell
def dumbbell(
    title,
    subtitle,
    rows,
    inc_label,
    xmin=0.0,
    xmax=1.0,
    ticks=(0, 0.25, 0.5, 0.75, 1.0),
    label_w=190,
    width=760,
    note=None,
    pub_label="published",
    fmt="{:.2f}",
    inc_color=INC,
    show23=True,
    legend26="GRRR November 2026",
) -> str:
    """rows: (label, v_incumbent, v26, v_published or None, v23 or None, rule above the row).

    The segment joins the incumbent (the model the framework was designed on) to GRRR 2026: that is the
    comparison. GRRR 2023 is a small grey dot where it is not the incumbent; a published value a ring.
    """
    rh = 22
    x0, x1 = label_w + 10, width - 70
    y0 = 58
    notes = wrap(note, 125) if note else []
    h = y0 + rh * len(rows) + 40 + 14 * len(notes)
    sx = lambda v: x0 + (v - xmin) / (xmax - xmin) * (x1 - x0)
    out = [svg_open(width, h, title)]
    out += head(title, subtitle)
    for t in ticks:
        out.append(
            f"<line x1='{sx(t):.1f}' x2='{sx(t):.1f}' y1='{y0 - 6}' y2='{y0 + rh * len(rows)}' stroke='{LINE}'/>"
        )
        out.append(
            f"<text x='{sx(t):.1f}' y='{y0 - 10}' text-anchor='middle' fill='{QUIET}' font-size='10'>{t:g}</text>"
        )
    for i, (label, vinc, v26, vpub, v23, brk) in enumerate(rows):
        y = y0 + i * rh + rh / 2
        if brk:
            out.append(
                f"<line x1='8' x2='{width - 8}' y1='{y - rh / 2:.1f}' y2='{y - rh / 2:.1f}' stroke='{LINE}'/>"
            )
        out.append(
            f"<text x='{x0 - 10}' y='{y + 4:.1f}' text-anchor='end' fill='{INK}'>{esc(label)}</text>"
        )
        if vinc is not None and v26 is not None:
            out.append(
                f"<line x1='{sx(vinc):.1f}' x2='{sx(v26):.1f}' y1='{y:.1f}' y2='{y:.1f}' stroke='{QUIET}' stroke-width='2' stroke-opacity='0.6'/>"
            )
        if vpub is not None:
            out.append(
                f"<circle cx='{sx(vpub):.1f}' cy='{y:.1f}' r='7' fill='none' stroke='{PUB}' stroke-width='1.5'/>"
            )
        if show23 and v23 is not None:
            out.append(f"<circle cx='{sx(v23):.1f}' cy='{y:.1f}' r='3.5' fill='{C23}'/>")
        if vinc is not None:
            out.append(f"<circle cx='{sx(vinc):.1f}' cy='{y:.1f}' r='5' fill='{inc_color}'/>")
        if v26 is not None:
            out.append(f"<circle cx='{sx(v26):.1f}' cy='{y:.1f}' r='5' fill='{C26}'/>")
            out.append(
                f"<text x='{x1 + 10}' y='{y + 4:.1f}' fill='{INK}' font-size='10'>{fmt.format(v26)}</text>"
            )
    ly = y0 + rh * len(rows) + 22
    lx = 16
    out.append(
        f"<circle cx='{lx}' cy='{ly - 4}' r='5' fill='{inc_color}'/><text x='{lx + 10}' y='{ly}' fill='{QUIET}'>{esc(inc_label)}</text>"
    )
    lx += 24 + 6.2 * len(inc_label)
    out.append(
        f"<circle cx='{lx}' cy='{ly - 4}' r='5' fill='{C26}'/><text x='{lx + 10}' y='{ly}' fill='{QUIET}'>{esc(legend26)}</text>"
    )
    lx += 24 + 6.2 * len(legend26)
    if show23:
        out.append(
            f"<circle cx='{lx}' cy='{ly - 4}' r='3.5' fill='{C23}'/><text x='{lx + 10}' y='{ly}' fill='{QUIET}'>GRRR 2023 bucket</text>"
        )
        lx += 130
    if pub_label:
        out.append(
            f"<circle cx='{lx}' cy='{ly - 4}' r='7' fill='none' stroke='{PUB}' stroke-width='1.5'/><text x='{lx + 12}' y='{ly}' fill='{QUIET}'>{esc(pub_label)}</text>"
        )
    for i, line in enumerate(notes):
        out.append(f"<text x='8' y='{ly + 18 + 14 * i}' fill='{QUIET}'>{esc(line)}</text>")
    out.append("</svg>")
    return "".join(out)


# ----------------------------------------------------------------------------- Somalia
def som_corr(S: dict) -> str:
    rows, last = [], None
    for r in S["corr"]:
        rows.append(
            (
                f"{r['station']} {r['season']}",
                r["v5"],
                r["g26"],
                r["pub"],
                r["g23"],
                last is not None and r["river"] != last,
            )
        )
        last = r["river"]
    return dumbbell(
        "Somalia: daily rank correlation with the river's reference gauge",
        "Best-lag Spearman ρ of daily reanalysis against the reference gauge level (Luuq for the Juba, Belet Weyne for the Shabelle), 1998 to 2023. Juba first.",
        rows,
        "GloFAS v5",
        xmin=0.3,
        xmax=1.0,
        ticks=(0.3, 0.5, 0.7, 0.9, 1.0),
        label_w=150,
        note="Rings are the spoke's own table for the 2023 bucket; the grey dot is the same model through this code. The mechanism's model is Google's in Gu (the grey dot, before the refit) and GloFAS v5 in Deyr.",
        pub_label="published (spoke table)",
    )


def som_pod(S: dict) -> str:
    e = S["eps"]
    a = dumbbell(
        "Somalia: share of gauge RP3 episodes caught, per gauge",
        "Model episodes at its RP3 against gauge episodes at the post-2000 RP3 level, 2002 to 2023, 14-day recession, 7-day tolerance. Google at the levels each release ships.",
        [
            (r["station"], r["v5"]["pod"], r["g26"]["pod"], r["pub"]["pod"], r["g23"]["pod"], False)
            for r in e
        ],
        "GloFAS v5 (own quantile)",
        label_w=110,
        pub_label="published (spoke table)",
    )
    b = dumbbell(
        "Somalia: false-alarm ratio per gauge (lower is better)",
        "Share of model episodes with no gauge episode within 7 days.",
        [
            (r["station"], r["v5"]["far"], r["g26"]["far"], r["pub"]["far"], r["g23"]["far"], False)
            for r in e
        ],
        "GloFAS v5 (own quantile)",
        label_w=110,
        pub_label="published (spoke table)",
    )
    return a + b


# ----------------------------------------------------------------------------- Nepal
def npl(N: dict) -> str:
    s = [r for r in N["table"] if r["conv"] in ("quantile_full", "dashboard")]
    groups = [("Chatara", 2), ("Chatara", 5), ("Chisapani", 2), ("Chisapani", 5)]
    w, h = 760, 334
    title = "Nepal: DHM danger-level crossings matched by each model, with false alarms"
    out = [svg_open(w, h, title)]
    out += head(
        title,
        f"Bars: share of DHM danger-level crossings matched within 7 days (Chatara {N['chatara_n']} crossings to {N['chatara_end']}, Chisapani {N['chisapani_n']} to {N['chisapani_end']}).",
        "Under each bar: false alarms (model events with no crossing within 7 days). Chatara is the 2025 trigger station.",
    )
    gx0, gw, bw, gap = 60, 160, 40, 12
    base, top = 236, 80
    for gi, (st, rp) in enumerate(groups):
        x = gx0 + gi * (gw + 20)
        out.append(
            f"<text x='{x + gw / 2}' y='{base + 48}' text-anchor='middle' fill='{INK}' font-weight='600'>{st} RP{rp}</text>"
        )
        bars = [
            ("GloFAS", INC, "GloFAS v4", "m26"),
            ("2026", C26, "GRRR", "m26"),
            ("2023", C23, "GRRR", "m23"),
        ]
        for bi, (lab, col, src, key) in enumerate(bars):
            r = next(q for q in s if q["station"] == st and q["rp"] == rp and q["source"] == src)[
                key
            ]
            bx = x + bi * (bw + gap)
            bh = (base - top) * r["matched"] / r["n"]
            out.append(
                f"<rect x='{bx}' y='{base - bh:.1f}' width='{bw}' height='{bh:.1f}' fill='{col}' fill-opacity='{0.6 if lab == '2023' else 0.85}'/>"
            )
            out.append(
                f"<text x='{bx + bw / 2}' y='{base - bh - 4:.1f}' text-anchor='middle' fill='{INK}' font-size='10'>{r['matched']} of {r['n']}</text>"
            )
            out.append(
                f"<text x='{bx + bw / 2}' y='{base + 14}' text-anchor='middle' fill='{QUIET}' font-size='10'>{r['fa']} FA</text>"
            )
            out.append(
                f"<text x='{bx + bw / 2}' y='{base + 28}' text-anchor='middle' fill='{QUIET}' font-size='9'>{lab}</text>"
            )
    out.append(f"<line x1='{gx0 - 10}' x2='{w - 20}' y1='{base}' y2='{base}' stroke='{LINE}'/>")
    out.append(
        f"<text x='8' y='{h - 20}' fill='{QUIET}'>GloFAS v4 at the Copernicus dashboard levels the framework uses.</text>"
    )
    out.append(
        f"<text x='8' y='{h - 7}' fill='{QUIET}'>GRRR levels: quantile 1 − 1/RP of annual maxima over the full reanalysis (the spoke's convention).</text>"
    )
    out.append("</svg>")
    return "".join(out)


# ----------------------------------------------------------------------------- Nigeria
def nga(G: dict) -> str:
    s = [r for r in G["table"] if not r["excluded"]]
    lab = lambda r: r["station"] if r["role"] == "used" else f"{r['station']}, notebook's basin"
    a = dumbbell(
        "Nigeria: annual-peak rank correlation with GRDC discharge",
        "Spearman ρ of wet-season (July to November) annual maxima, reanalysis against observed discharge; years passing the completeness filters.",
        [
            (
                lab(r),
                r["peak_rho23"],
                r["peak_rho26"],
                None,
                None,
                r["role"] == "used" and i > 0,
            )
            for i, r in enumerate(s)
        ],
        "GRRR 2023 (the model the framework was designed on)",
        label_w=200,
        note="Each station on the basin its coordinates fall in, then on the basin the spoke's notebook used.",
        inc_color=C23,
        show23=False,
        pub_label="",
    )
    b = dumbbell(
        "Nigeria: critical success index on 3-year exceedance years",
        "Each side flags years above its own empirical 3-year level; hits over hits plus misses plus false alarms.",
        [
            (lab(r), r["csi23"], r["csi26"], None, None, r["role"] == "used" and i > 0)
            for i, r in enumerate(s)
        ],
        "GRRR 2023 (the model the framework was designed on)",
        label_w=200,
        pub_label="",
        inc_color=C23,
        show23=False,
    )
    return a + b


# ----------------------------------------------------------------------------- Chad
def tcd(T: dict) -> str:
    g, r26, r23 = T["gl"], T["g26"], T["g23"]
    n = T["n_obs"]
    panels = [
        (
            f"Observed 4-year flood years flagged, of {n}",
            0,
            n,
            tuple(range(n + 1)),
            g["hits"],
            r26["hits"],
            r23["hits"],
            T["pub_hits"],
            "{:.0f}",
        ),
        (
            "Rank correlation of annual peaks (ρ)",
            0.4,
            1.0,
            (0.4, 0.6, 0.8, 1.0),
            g["rho"],
            r26["rho"],
            r23["rho"],
            None,
            "{:.2f}",
        ),
        (
            "Days the model peak comes before the observed peak",
            0,
            40,
            (0, 10, 20, 30, 40),
            g["early"],
            r26["early"],
            r23["early"],
            T["pub_early"],
            "{:.0f}",
        ),
    ]
    w, rh, y0 = 760, 46, 58
    h = y0 + rh * len(panels) + 32
    x0, x1 = 300, w - 70
    title = "Chad: N'Djamena on the framework's annex test"
    out = [svg_open(w, h, title)]
    out += head(
        title,
        f"DRE observed level against model annual peak at N'Djamena, {g['n']} years {T['first']} to {T['last']}, each side at its own 4-year quantile.",
    )
    for i, (label, xmin, xmax, ticks, vinc, v26, v23, vpub, fmt) in enumerate(panels):
        y = y0 + i * rh + rh / 2
        sx = lambda v, xmin=xmin, xmax=xmax: x0 + (v - xmin) / (xmax - xmin) * (x1 - x0)
        out.append(
            f"<text x='{x0 - 12}' y='{y + 4}' text-anchor='end' fill='{INK}'>{esc(label)}</text>"
        )
        out.append(f"<line x1='{x0}' x2='{x1}' y1='{y}' y2='{y}' stroke='{LINE}'/>")
        for t in ticks:
            out.append(
                f"<line x1='{sx(t):.1f}' x2='{sx(t):.1f}' y1='{y - 4}' y2='{y + 4}' stroke='{LINE}'/>"
            )
            out.append(
                f"<text x='{sx(t):.1f}' y='{y + 17}' text-anchor='middle' fill='{QUIET}' font-size='9'>{t:g}</text>"
            )
        out.append(
            f"<line x1='{sx(vinc):.1f}' x2='{sx(v26):.1f}' y1='{y}' y2='{y}' stroke='{QUIET}' stroke-width='2' stroke-opacity='0.6'/>"
        )
        if vpub is not None:
            out.append(
                f"<circle cx='{sx(vpub):.1f}' cy='{y}' r='7' fill='none' stroke='{PUB}' stroke-width='1.5'/>"
            )
        out.append(f"<circle cx='{sx(v23):.1f}' cy='{y}' r='3.5' fill='{C23}'/>")
        out.append(f"<circle cx='{sx(vinc):.1f}' cy='{y}' r='5' fill='{INC}'/>")
        out.append(f"<circle cx='{sx(v26):.1f}' cy='{y}' r='5' fill='{C26}'/>")
        out.append(
            f"<text x='{x1 + 10}' y='{y + 4}' fill='{INK}' font-size='10'>{fmt.format(v26)}</text>"
        )
    ly = y0 + rh * len(panels) + 18
    out.append(
        f"<circle cx='16' cy='{ly - 4}' r='5' fill='{INC}'/><text x='26' y='{ly}' fill='{QUIET}'>GloFAS v4</text>"
    )
    out.append(
        f"<circle cx='110' cy='{ly - 4}' r='5' fill='{C26}'/><text x='120' y='{ly}' fill='{QUIET}'>GRRR November 2026</text>"
    )
    out.append(
        f"<circle cx='260' cy='{ly - 4}' r='3.5' fill='{C23}'/><text x='270' y='{ly}' fill='{QUIET}'>GRRR 2023 bucket</text>"
    )
    out.append(
        f"<circle cx='390' cy='{ly - 4}' r='7' fill='none' stroke='{PUB}' stroke-width='1.5'/><text x='402' y='{ly}' fill='{QUIET}'>published (framework document, for GloFAS)</text>"
    )
    out.append("</svg>")
    return "".join(out)


# ----------------------------------------------------------------------------- Bangladesh
def bgd(B: dict) -> str:
    w, h = 760, 258
    title = "Bangladesh: FFWC severe floods at Bahadurabad matched by each model"
    out = [svg_open(w, h, title)]
    yrs = ", ".join(
        f"{y}" + (f" ({c} events)" if c > 1 else "")
        for y, c in sorted(
            {int(d[:4]): sum(1 for e in B["events"] if e[:4] == d[:4]) for d in B["events"]}.items()
        )
    )
    out += head(
        title,
        f"Observed: water level at or above the danger level + 0.85 m for 3 days: {yrs}.",
        "Model events: reanalysis above its 5-year level, 7-day gap, matched within 7 days.",
    )
    gx0, bw, gap = 90, 56, 22
    base, top = 196, 82
    groups = [
        (
            "5-year level as the quantile of own annual maxima",
            [
                ("GloFAS v4", INC, B["gl"]),
                ("GRRR 2026", C26, B["g26q"]),
                ("GRRR 2023", C23, B["g23q"]),
            ],
        ),
        (
            "5-year level from each release's table",
            [("GRRR 2026", C26, B["g26s"]), ("GRRR 2023", C23, B["g23s"])],
        ),
    ]
    x = gx0
    for gtitle, bars in groups:
        gw = len(bars) * (bw + gap) - gap
        out.append(
            f"<text x='{x + gw / 2}' y='{base + 44}' text-anchor='middle' fill='{INK}' font-weight='600'>{gtitle}</text>"
        )
        for bi, (lab, col, r) in enumerate(bars):
            bx = x + bi * (bw + gap)
            bh = (base - top) * r["matched"] / r["n"]
            out.append(
                f"<rect x='{bx}' y='{base - bh:.1f}' width='{bw}' height='{bh:.1f}' fill='{col}' fill-opacity='{0.6 if '2023' in lab else 0.85}'/>"
            )
            out.append(
                f"<text x='{bx + bw / 2}' y='{base - bh - 4:.1f}' text-anchor='middle' fill='{INK}' font-size='10'>{r['matched']} of {r['n']}</text>"
            )
            out.append(
                f"<text x='{bx + bw / 2}' y='{base + 14}' text-anchor='middle' fill='{QUIET}' font-size='10'>{r['fa']} FA</text>"
            )
            out.append(
                f"<text x='{bx + bw / 2}' y='{base + 28}' text-anchor='middle' fill='{QUIET}' font-size='9'>{lab.replace('GRRR ', '').replace('GloFAS v4', 'GloFAS')}</text>"
            )
        x += gw + 130
    out.append(f"<line x1='{gx0 - 10}' x2='{w - 20}' y1='{base}' y2='{base}' stroke='{LINE}'/>")
    out.append("</svg>")
    return "".join(out)


# ----------------------------------------------------------------------------- stepped histogram
def hist(series, title, subtitle, edges, ticks, xlabel, log=False, width=760, height=250) -> str:
    """Histograms as stepped outlines, one per series (label, colour, counts per bin, points).
    The height is the share of the series' own points in the bin, on a shared, labelled axis.
    `edges` are the bin edges in the axis's own units."""
    x0, x1, y0, y1 = 48, width - 16, 68, height - 44
    tx = (lambda v: math.log(v)) if log else (lambda v: v)
    lo, hi = tx(edges[0]), tx(edges[-1])
    sx = lambda v: x0 + (tx(v) - lo) / (hi - lo) * (x1 - x0)
    dens = [(lab, col, [c / n for c in counts], n) for lab, col, counts, n in series]
    peak = max(max(d) for _, _, d, _ in dens)
    sy = lambda d: y1 - d / peak * (y1 - y0)
    out = [svg_open(width, height, title)]
    out += head(title, subtitle)
    # the vertical axis: the share of a series' points in a bin, at up to five round steps
    step = next(s for s in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5) if peak / s <= 5)
    for i in range(1, int(peak / step) + 1):
        out.append(
            f"<line x1='{x0}' x2='{x1}' y1='{sy(i * step):.1f}' y2='{sy(i * step):.1f}' stroke='{LINE}'/>"
        )
        out.append(
            f"<text x='{x0 - 6}' y='{sy(i * step) + 3.5:.1f}' text-anchor='end' fill='{QUIET}' font-size='10'>{100 * i * step:g}%</text>"
        )
    ym = (y0 + y1) / 2
    out.append(
        f"<text x='11' y='{ym:.0f}' transform='rotate(-90 11 {ym:.0f})' text-anchor='middle' fill='{QUIET}' font-size='10'>share of points</text>"
    )
    for t in ticks:
        out.append(f"<line x1='{sx(t):.1f}' x2='{sx(t):.1f}' y1='{y0}' y2='{y1}' stroke='{LINE}'/>")
        out.append(
            f"<text x='{sx(t):.1f}' y='{y1 + 14}' text-anchor='middle' fill='{QUIET}' font-size='10'>{t:g}</text>"
        )
    out.append(f"<line x1='{x0}' x2='{x1}' y1='{y1}' y2='{y1}' stroke='{LINE}'/>")
    out.append(
        f"<text x='{(x0 + x1) / 2:.0f}' y='{height - 6}' text-anchor='middle' fill='{QUIET}' font-size='10'>{esc(xlabel)}</text>"
    )
    for lab, col, d, n in dens:
        pts = []
        for i, v in enumerate(d):
            pts.append(f"{sx(edges[i]):.1f},{sy(v):.1f}")
            pts.append(f"{sx(edges[i + 1]):.1f},{sy(v):.1f}")
        out.append(
            f"<polyline points='{' '.join(pts)}' fill='none' stroke='{col}' stroke-width='2' stroke-linejoin='round'><title>{esc(lab)}: {n:,} points</title></polyline>"
        )
    lx = x0
    for lab, col, _, n in dens:
        text = f"{lab} ({n:,})"
        out.append(
            f"<line x1='{lx}' x2='{lx + 16}' y1='{y0 - 8}' y2='{y0 - 8}' stroke='{col}' stroke-width='2'/>"
        )
        out.append(f"<text x='{lx + 22}' y='{y0 - 4}' fill='{QUIET}'>{esc(text)}</text>")
        lx += 40 + 6.2 * len(text)
    out.append("</svg>")
    return "".join(out)
