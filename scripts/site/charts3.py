"""The figures the results page opens on. Drawing only, like `charts.py`.

Five forms. `auc` is a dot and its interval per model on a 0 to 1 scale, one panel per set of
event years. `passes` is paired bars of how many of a model's hits pass a check, over how
many of a comparison set do. `timeline` is a strip per country of the share of its river points in flood by
day, with the months floods were recorded and the dates CERF approved funding marked on it.
`caught` is a list of paired bars: for each row, how many of the observed events
each of two models catches, with its false alarms printed beside it. `split` is a segmented
bar: one whole (the countries) cut into the parts that favour one model, neither, or the other.
Every bar carries its model's name and its count in text, so nothing is read from colour alone.
"""

from __future__ import annotations

import datetime as dt

from charts import C26, INC, INK, LINE, QUIET, esc, head, svg_open


def _bar(x: float, y: float, w: float, h: float, fill: str, r: float = 4) -> str:
    """A bar from its baseline at `x`: square there, rounded at the data end."""
    if w <= 0:
        return ""
    r = min(r, w, h / 2)
    return (
        f"<path d='M{x:.1f},{y:.1f} H{x + w - r:.1f} Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} "
        f"V{y + h - r:.1f} Q{x + w:.1f},{y + h:.1f} {x + w - r:.1f},{y + h:.1f} H{x:.1f} Z' fill='{fill}'/>"
    )


def caught(
    title: str, subtitles: tuple[str, ...], rows: list[dict], what: str, names: tuple[str, str]
) -> str:
    """rows: name, sub, n, g, gl, fa_g, fa_gl, and optionally gl_name for a row whose second
    model is not `names[1]`. `sub` says in plain words what is counted and has a line to
    itself. `what` heads the bars. The first model is Google's."""
    w, rh = 760, 90
    top = 46 + 14 * len(subtitles)
    x0, x1, xfa = 104, 560, 700
    h = top + rh * len(rows) + 30
    out = [svg_open(w, h, title, size=12), *head(title, *subtitles)]
    out.append(f"<text x='{x0}' y='{top - 8}' fill='{QUIET}' font-size='11'>{esc(what)}</text>")
    out.append(
        f"<text x='{xfa}' y='{top - 8}' fill='{QUIET}' font-size='11' text-anchor='middle'>false alarms</text>"
    )
    for i, r in enumerate(rows):
        y = top + i * rh
        # widths are estimated from the character count, about 5.7 units a character at this size
        if 5.7 * len(r["sub"]) > w - 16:
            raise ValueError(f"{r['name']!r}: its description is too long for one line")
        out.append(f"<line x1='8' x2='{w - 8}' y1='{y}' y2='{y}' stroke='{LINE}'/>")
        out.append(
            f"<text x='8' y='{y + 22}' fill='{INK}' font-size='13' font-weight='600'>{esc(r['name'])}</text>"
        )
        out.append(f"<text x='8' y='{y + 39}' fill='{QUIET}' font-size='11'>{esc(r['sub'])}</text>")
        pair = (
            (names[0], C26, r["g"], r["fa_g"], y + 50),
            (r.get("gl_name", names[1]), INC, r["gl"], r["fa_gl"], y + 68),
        )
        for label, col, k, fa, by in pair:
            bw = (x1 - x0) * k / r["n"]
            tip = f"{r['name']}: {label} catches {k} of {r['n']}, with {fa} false alarms"
            out.append(f"<g><title>{esc(tip)}</title>")
            out.append(
                f"<text x='{x0 - 8}' y='{by + 10}' text-anchor='end' fill='{QUIET}' font-size='11'>{esc(label)}</text>"
            )
            out.append(
                f"<rect x='{x0}' y='{by}' width='{x1 - x0}' height='12' rx='2' fill='{LINE}' fill-opacity='0.45'/>"
            )
            out.append(_bar(x0, by, bw, 12, col))
            out.append(
                f"<text x='{x1 + 8}' y='{by + 10}' fill='{INK}' font-size='12'>{k} of {r['n']}</text>"
            )
            out.append(
                f"<text x='{xfa}' y='{by + 10}' text-anchor='middle' fill='{INK}' font-size='12'>{fa}</text>"
            )
            out.append("</g>")
    yb = top + rh * len(rows)
    out.append(f"<line x1='8' x2='{w - 8}' y1='{yb}' y2='{yb}' stroke='{LINE}'/>")
    ly = yb + 20
    out.append(
        f"<circle cx='14' cy='{ly - 4}' r='5' fill='{C26}'/><text x='24' y='{ly}' fill='{QUIET}' font-size='11'>Google's 2026 model (GRRR 2026)</text>"
    )
    out.append(
        f"<circle cx='234' cy='{ly - 4}' r='5' fill='{INC}'/><text x='244' y='{ly}' fill='{QUIET}' font-size='11'>GloFAS</text>"
    )
    out.append("</svg>")
    return "".join(out)


def split(
    title: str, subtitles: tuple[str, ...], rows: list[dict], legend: tuple[str, str, str]
) -> str:
    """rows: label, and the counts for, neither, against (Google's model closer, no
    difference, GloFAS closer). One bar per row, each cut into those three parts."""
    w, rh = 760, 46
    top = 36 + 14 * len(subtitles)
    x0, x1, gap, bh = 230, 752, 2, 28
    h = top + rh * len(rows) + 24
    out = [svg_open(w, h, title, size=12), *head(title, *subtitles)]
    fills = (C26, LINE, INC)
    inks = ("var(--panel)", INK, "var(--panel)")
    for i, r in enumerate(rows):
        y = top + i * rh
        parts = (r["for"], r["neither"], r["against"])
        total = sum(parts)
        out.append(
            f"<text x='8' y='{y + bh / 2 + 4:.1f}' fill='{INK}' font-size='12'>{esc(r['label'])}</text>"
        )
        shown = [p for p in parts if p]
        scale = (x1 - x0 - gap * (len(shown) - 1)) / total
        x = x0
        for p, fill, ink, name in zip(parts, fills, inks, legend, strict=True):
            if not p:
                continue
            bw = p * scale
            out.append(f"<g><title>{esc(r['label'])}: {esc(name)} in {p} of {total}</title>")
            out.append(
                f"<rect x='{x:.1f}' y='{y}' width='{bw:.1f}' height='{bh}' rx='4' fill='{fill}'/>"
            )
            if bw >= 26:
                out.append(
                    f"<text x='{x + 8:.1f}' y='{y + bh / 2 + 4.5:.1f}' fill='{ink}' font-size='13' font-weight='600'>{p}</text>"
                )
            out.append("</g>")
            x += bw + gap
    ly = top + rh * len(rows) + 12
    lx = x0
    for fill, name in zip(fills, legend, strict=True):
        out.append(
            f"<rect x='{lx}' y='{ly - 9}' width='10' height='10' rx='2' fill='{fill}'/><text x='{lx + 16}' y='{ly}' fill='{QUIET}' font-size='11'>{esc(name)}</text>"
        )
        lx += 26 + 6.4 * len(name)
    out.append("</svg>")
    return "".join(out)


MONTHS = [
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


def timeline(
    title: str,
    subtitles: tuple[str, ...],
    countries: list[dict],
    years: tuple[int, int],
    per_strip: int = 13,
) -> str:
    """countries: name, n_points, google and glofas as lists of (ISO date, share) for the days
    the share is above zero, and marks as (kind, ISO date). One block per country, cut into
    strips of `per_strip` years so a month is wide enough to read. The vertical scale is each
    country's own, printed at the left of its strips."""
    w, x0, x1 = 1250, 44, 1240
    sh, pad, label_h, name_h = 60, 12, 16, 24  # strip height, room for the triangles, year labels
    starts = list(range(years[0], years[1] + 1, per_strip))
    block = name_h + len(starts) * (sh + label_h + 6)
    top = 46 + 14 * len(subtitles)
    h = top + block * len(countries) + 30
    out = [svg_open(w, h, title, size=11), *head(title, *subtitles)]
    day = (x1 - x0) / (per_strip * 365.25)

    def run_paths(series, first: dt.date, last: dt.date, yb: float, scale: float) -> str:
        """Path over the runs of consecutive days above zero, each closed down to the baseline."""
        d, cur, prev = [], {}, None
        for iso, v in series:
            t = dt.date.fromisoformat(iso)
            if not first <= t <= last:
                continue
            if prev is not None and (t - prev).days > 1 and cur:
                d.append(cur)
                cur = {}
            x = round((x0 + (t - first).days * day) * 2) / 2
            cur[x] = max(cur.get(x, 0.0), v)
            prev = t
        if cur:
            d.append(cur)
        segs = []
        for r in d:
            xs = sorted(r)
            pts = " ".join(f"L{x:.1f},{yb - r[x] * scale:.1f}" for x in xs)
            segs.append(f"M{xs[0]:.1f},{yb:.1f} {pts} L{xs[-1]:.1f},{yb:.1f}")
        return " ".join(segs)

    for ci, c in enumerate(countries):
        y = top + ci * block
        vmax = max(v for m in ("google", "glofas") for _, v in c[m])
        out.append(f"<line x1='8' x2='{w - 8}' y1='{y}' y2='{y}' stroke='{LINE}'/>")
        out.append(
            f"<text x='8' y='{y + 17}' fill='{INK}' font-size='13' font-weight='600'>{esc(c['name'])}</text>"
            f"<text x='{16 + 7.6 * len(c['name'])}' y='{y + 17}' fill='{QUIET}'>{c['n_points']:,} river points. The top of each strip is {vmax:.0%} of them in flood.</text>"
        )
        for si, y0s in enumerate(starts):
            ys = y + name_h + si * (sh + label_h + 6)
            yb = ys + sh
            first, last = dt.date(y0s, 1, 1), dt.date(min(y0s + per_strip - 1, years[1]), 12, 31)
            xe = x0 + ((last - first).days + 1) * day
            for kind, iso in c["marks"]:
                t = dt.date.fromisoformat(iso)
                if kind != "emdat_flood_start_month" or not first <= t <= last:
                    continue
                nxt = dt.date(t.year + (t.month == 12), t.month % 12 + 1, 1)
                xa, xb = x0 + (t - first).days * day, x0 + (nxt - first).days * day
                out.append(
                    f"<rect x='{xa:.1f}' y='{ys}' width='{xb - xa:.1f}' height='{sh}' fill='var(--warn)' fill-opacity='0.2'>"
                    f"<title>{esc(c['name'])}: an EM-DAT flood with people affected started in {MONTHS[t.month - 1]} {t.year}</title></rect>"
                )
            for yr in range(first.year, last.year + 2):
                xg = x0 + (dt.date(yr, 1, 1) - first).days * day
                out.append(
                    f"<line x1='{xg:.1f}' x2='{xg:.1f}' y1='{ys}' y2='{yb + 4}' stroke='{LINE}'/>"
                )
                if yr <= last.year:
                    out.append(
                        f"<text x='{xg + 182.6 * day:.1f}' y='{yb + 14}' text-anchor='middle' fill='{QUIET}' font-size='10'>{yr}</text>"
                    )
            out.append(f"<line x1='{x0}' x2='{xe:.1f}' y1='{yb}' y2='{yb}' stroke='{QUIET}'/>")
            out.append(
                f"<text x='{x0 - 5}' y='{ys + pad + 4}' text-anchor='end' fill='{QUIET}' font-size='10'>{vmax:.0%}</text>"
                f"<text x='{x0 - 5}' y='{yb + 3}' text-anchor='end' fill='{QUIET}' font-size='10'>0</text>"
            )
            scale = (sh - pad) / vmax
            for m, col in (("glofas", INC), ("google", C26)):
                d = run_paths(c[m], first, last, yb, scale)
                if d:
                    out.append(
                        f"<path d='{d}' fill='{col}' fill-opacity='0.18' stroke='{col}' stroke-width='1.1' stroke-linejoin='round'/>"
                    )
            for kind, iso in c["marks"]:
                t = dt.date.fromisoformat(iso)
                if kind == "emdat_flood_start_month" or not first <= t <= last:
                    continue
                xm = x0 + (t - first).days * day
                aa = kind == "cerf_anticipatory"
                what = "anticipatory" if aa else "rapid-response"
                out.append(
                    f"<path d='M{xm - 4.5:.1f},{ys} H{xm + 4.5:.1f} L{xm:.1f},{ys + 9} Z' fill='{'var(--ok)' if aa else INK}' stroke='var(--panel)' stroke-width='1'>"
                    f"<title>{esc(c['name'])}: CERF {what} flood allocation approved {t.day} {MONTHS[t.month - 1]} {t.year}</title></path>"
                )
    ly = top + block * len(countries) + 18
    out.append(f"<line x1='8' x2='{w - 8}' y1='{ly - 18}' y2='{ly - 18}' stroke='{LINE}'/>")
    lx = 8
    for col, name in ((C26, "Google's 2026 model (GRRR 2026)"), (INC, "GloFAS v4")):
        out.append(
            f"<line x1='{lx}' x2='{lx + 18}' y1='{ly - 4}' y2='{ly - 4}' stroke='{col}' stroke-width='2'/>"
            f"<text x='{lx + 24}' y='{ly}' fill='{QUIET}'>{esc(name)}</text>"
        )
        lx += 40 + 5.6 * len(name)
    name = "month an EM-DAT flood with people affected started"
    out.append(
        f"<rect x='{lx}' y='{ly - 10}' width='14' height='12' fill='var(--warn)' fill-opacity='0.2'/>"
        f"<text x='{lx + 20}' y='{ly}' fill='{QUIET}'>{name}</text>"
    )
    lx += 36 + 5.6 * len(name)
    for fill, name in (
        (INK, "CERF rapid-response approval"),
        ("var(--ok)", "CERF anticipatory approval"),
    ):
        out.append(
            f"<path d='M{lx},{ly - 9} H{lx + 9} L{lx + 4.5},{ly} Z' fill='{fill}'/>"
            f"<text x='{lx + 15}' y='{ly}' fill='{QUIET}'>{name}</text>"
        )
        lx += 31 + 5.6 * len(name)
    out.append("</svg>")
    return "".join(out)


def passes(title: str, subtitles: tuple[str, ...], sections: list[dict]) -> str:
    """How many of a set pass a check, beside how many of a comparison set do.

    sections: name, subs (lines saying what passing means), compare (what the pale bar is),
    foot (what was not checked), and groups: model, colour, k of n (the model's hits that
    pass) and bk of bn (the comparisons that pass: a hit's check moved to another year). Each group is a solid bar over a pale
    one on the same 0 to 100% track, so the two lengths compare directly. Counts and shares
    are printed beside every bar."""
    w, x0, x1 = 760, 232, 560
    bh, pitch, gap = 12, 19, 12
    top = 46 + 14 * len(subtitles)
    h = top + 8
    for sec in sections:
        h += 26 + 14 * len(sec["subs"]) + len(sec["groups"]) * (2 * pitch + gap) + 22
    for line in subtitles:
        if 5.7 * len(line) > w - 16:
            raise ValueError(f"a subtitle line is too long for the figure: {line!r}")
    out = [svg_open(w, h, title, size=12), *head(title, *subtitles)]
    y = top
    for sec in sections:
        out.append(f"<line x1='8' x2='{w - 8}' y1='{y}' y2='{y}' stroke='{LINE}'/>")
        out.append(
            f"<text x='8' y='{y + 20}' fill='{INK}' font-size='13' font-weight='600'>{esc(sec['name'])}</text>"
        )
        for i, line in enumerate(sec["subs"]):
            if 5.7 * len(line) > w - 16:
                raise ValueError(f"{sec['name']!r}: a description line is too long for the figure")
            out.append(
                f"<text x='8' y='{y + 36 + 14 * i}' fill='{QUIET}' font-size='11'>{esc(line)}</text>"
            )
        y += 26 + 14 * len(sec["subs"]) + 6
        for g in sec["groups"]:
            rows = (
                (f"{g['model']}: its hits", g["k"], g["n"], 1.0, "of its hits pass"),
                (
                    sec["compare"],
                    g["bk"],
                    g["bn"],
                    0.35,
                    "comparisons pass",
                ),
            )
            for i, (label, k, n, alpha, what) in enumerate(rows):
                if n <= 0:
                    raise ValueError(f"{sec['name']!r}, {g['model']}: nothing to take a share of")
                by = y + i * pitch
                out.append(
                    f"<g><title>{esc(sec['name'])}. {esc(g['model'])}: {k} of {n} {what}</title>"
                )
                out.append(
                    f"<text x='{x0 - 8}' y='{by + 10}' text-anchor='end' fill='{INK if i == 0 else QUIET}' font-size='11'>{esc(label)}</text>"
                )
                out.append(
                    f"<rect x='{x0}' y='{by}' width='{x1 - x0}' height='{bh}' rx='2' fill='{LINE}' fill-opacity='0.45'/>"
                )
                bar = _bar(x0, by, (x1 - x0) * k / n, bh, g["colour"])
                out.append(bar.replace("/>", f" fill-opacity='{alpha}'/>") if bar else "")
                out.append(
                    f"<text x='{x1 + 8}' y='{by + 10}' fill='{INK}' font-size='12'>{k} of {n}</text>"
                    f"<text x='{w - 12}' y='{by + 10}' text-anchor='end' fill='{QUIET}' font-size='12'>{k / n:.0%}</text>"
                )
                out.append("</g>")
            y += 2 * pitch + gap
        out.append(
            f"<text x='8' y='{y + 4}' fill='{QUIET}' font-size='11'>{esc(sec['foot'])}</text>"
        )
        if 5.7 * len(sec["foot"]) > w - 16:
            raise ValueError(f"{sec['name']!r}: its footnote is too long for the figure")
        y += 22
    out.append("</svg>")
    return "".join(out)


def auc(title: str, subtitles: tuple[str, ...], rows: list[dict], events: tuple) -> str:
    """rows: name, incumbent, and cells per set of event years with g and inc as (value, low,
    high) or None, n_events and n_years. One panel per set of event years, one band per
    framework with GRRR 2026 above the incumbent, each a dot on its 90% interval. The scale
    is 0 to 1 with the chance line at 0.5 drawn through every panel."""
    w, label_w, gap = 960, 190, 26
    pw = (w - 16 - label_w - gap * (len(events) - 1)) / len(events)
    rh = 40
    for line in subtitles:
        if 5.7 * len(line) > w - 16:
            raise ValueError(f"a subtitle line is too long for the figure: {line!r}")
    top = 46 + 14 * len(subtitles) + 22
    h = top + rh * len(rows) + 58
    out = [svg_open(w, h, title, size=11), *head(title, *subtitles)]
    yb = top + rh * len(rows)
    for i, r in enumerate(rows):
        y = top + i * rh
        out.append(f"<line x1='8' x2='{w - 8}' y1='{y}' y2='{y}' stroke='{LINE}'/>")
        out.append(
            f"<text x='8' y='{y + 17}' fill='{INK}' font-size='12' font-weight='600'>{esc(r['name'])}</text>"
            f"<text x='8' y='{y + 31}' fill='{QUIET}' font-size='10'>v {esc(r['incumbent'])}</text>"
        )
    out.append(f"<line x1='8' x2='{w - 8}' y1='{yb}' y2='{yb}' stroke='{LINE}'/>")
    for p, (key, ptitle) in enumerate(events):
        x0 = 8 + label_w + p * (pw + gap)
        x1 = x0 + pw - 62  # room for the count of event years at the right of each panel

        def sx(v: float, x0=x0, x1=x1) -> float:
            return x0 + v * (x1 - x0)

        out.append(
            f"<text x='{x0}' y='{top - 8}' fill='{INK}' font-size='12' font-weight='600'>{esc(ptitle)}</text>"
        )
        for tick, lab in ((0.0, "0"), (0.5, "0.5, chance"), (1.0, "1")):
            out.append(
                f"<line x1='{sx(tick):.1f}' x2='{sx(tick):.1f}' y1='{top}' y2='{yb + 4}' stroke='{QUIET if tick == 0.5 else LINE}' "
                f"stroke-dasharray='{'3 3' if tick == 0.5 else 'none'}'/>"
                f"<text x='{sx(tick):.1f}' y='{yb + 16}' text-anchor='middle' fill='{QUIET}' font-size='10'>{lab}</text>"
            )
        for i, r in enumerate(rows):
            c = r["cells"][key]
            y = top + i * rh
            out.append(
                f"<text x='{x1 + 8}' y='{y + rh / 2 + 4}' fill='{QUIET}' font-size='10'>{c['n_events']} of {c['n_years']} yrs</text>"
            )
            for k, who, col, dy in (("g", "GRRR 2026", C26, 13), ("inc", r["incumbent"], INC, 27)):
                if c[k] is None:
                    continue
                v, lo, hi = c[k]
                cy = y + dy
                tip = f"{r['name']}, {ptitle.lower()}: {who} {v:.2f}"
                if lo is not None and hi is not None:
                    tip += f", 90% interval {lo:.2f} to {hi:.2f}"
                    out.append(
                        f"<line x1='{sx(lo):.1f}' x2='{sx(hi):.1f}' y1='{cy}' y2='{cy}' stroke='{col}' stroke-width='3' stroke-opacity='0.4' stroke-linecap='round'/>"
                    )
                out.append(
                    f"<circle cx='{sx(v):.1f}' cy='{cy}' r='4.5' fill='{col}' stroke='var(--panel)' stroke-width='1'><title>{esc(tip)}, {c['n_events']} event years of {c['n_years']}</title></circle>"
                )
    ly = yb + 40
    out.append(
        f"<circle cx='14' cy='{ly - 4}' r='4.5' fill='{C26}'/><text x='24' y='{ly}' fill='{QUIET}'>Google's 2026 model (GRRR 2026)</text>"
        f"<circle cx='234' cy='{ly - 4}' r='4.5' fill='{INC}'/><text x='244' y='{ly}' fill='{QUIET}'>the model the framework was designed on, named under each framework</text>"
        f"<line x1='640' x2='668' y1='{ly - 4}' y2='{ly - 4}' stroke='{QUIET}' stroke-width='3' stroke-opacity='0.4' stroke-linecap='round'/><text x='676' y='{ly}' fill='{QUIET}'>90% interval</text>"
    )
    out.append("</svg>")
    return "".join(out)


def worked(
    title: str,
    subtitles: tuple[str, ...],
    years: list[int],
    models: list[tuple[str, str, list[float], list[int]]],
    record: tuple[str, list[int]],
) -> str:
    """One country's years as columns. For each model (name, colour, share, flag) a bar per year
    of the share of its river points in flood, solid where it flags the year and pale where it
    does not; then a row marking the record's years, shaded down through the model rows so a
    hit is a solid bar in a shaded column. The counts per model are printed at the right."""
    rec_name, rec = record
    if any(len(m[2]) != len(years) or len(m[3]) != len(years) for m in models) or len(rec) != len(
        years
    ):
        raise ValueError("every series must have one value per year")
    w, x0, x1 = 760, 120, 600
    top = 46 + 14 * len(subtitles)
    bh, gap, rrow = 56, 18, 22
    cw = (x1 - x0) / len(years)
    peak = max(max(m[2]) for m in models)
    h = top + len(models) * (bh + gap) + rrow + 34
    out = [svg_open(w, h, title, size=12), *head(title, *subtitles)]
    y_end = top + len(models) * (bh + gap) + rrow
    for j, r in enumerate(rec):
        if r:
            out.append(
                f"<rect x='{x0 + j * cw + 1:.1f}' y='{top - 4}' width='{cw - 2:.1f}' height='{y_end - top + 4}' fill='{QUIET}' fill-opacity='0.12' rx='3'/>"
            )
    for i, (name, col, share, flag) in enumerate(models):
        y = top + i * (bh + gap)
        base = y + bh
        out.append(f"<text x='8' y='{y + bh / 2 + 4}' fill='{INK}' font-weight='600'>{esc(name)}</text>")
        out.append(f"<line x1='{x0}' x2='{x1}' y1='{base}' y2='{base}' stroke='{LINE}'/>")
        for j, (s, f) in enumerate(zip(share, flag, strict=True)):
            bhj = max(bh * s / peak, 1.5)
            op = "1" if f else "0.28"
            out.append(
                f"<rect x='{x0 + j * cw + cw * 0.18:.1f}' y='{base - bhj:.1f}' width='{cw * 0.64:.1f}' height='{bhj:.1f}' fill='{col}' fill-opacity='{op}' rx='2'/>"
            )
        hits = sum(1 for f, r in zip(flag, rec, strict=True) if f and r)
        fa = sum(1 for f, r in zip(flag, rec, strict=True) if f and not r)
        out.append(
            f"<text x='{x1 + 14}' y='{y + bh / 2 - 2}' fill='{INK}'>{hits} of {sum(rec)} {esc(rec_name)} years</text>"
        )
        out.append(
            f"<text x='{x1 + 14}' y='{y + bh / 2 + 14}' fill='{QUIET}'>{fa} other year{'' if fa == 1 else 's'} flagged</text>"
        )
    y = top + len(models) * (bh + gap)
    out.append(f"<text x='8' y='{y + 15}' fill='{INK}' font-weight='600'>{esc(rec_name)} year</text>")
    for j, r in enumerate(rec):
        if r:
            cx = x0 + j * cw + cw / 2
            out.append(
                f"<path d='M{cx:.1f},{y + 4} l6,7 l-6,7 l-6,-7 z' fill='{INK}'/>"
            )
    for j, yr in enumerate(years):
        out.append(
            f"<text x='{x0 + j * cw + cw / 2:.1f}' y='{y_end + 16}' fill='{QUIET}' font-size='10' text-anchor='middle'>{'’' + str(yr)[2:] if j else yr}</text>"
        )
    out.append("</svg>")
    return "".join(out)
