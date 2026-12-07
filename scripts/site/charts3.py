"""The figures the results page opens on. Drawing only, like `charts.py`.

Two forms. `caught` is a list of paired bars: for each row, how many of the observed events
each of two models catches, with its false alarms printed beside it. `split` is a segmented
bar: one whole (the countries) cut into the parts that favour one model, neither, or the other.
Every bar carries its model's name and its count in text, so nothing is read from colour alone.
"""

from __future__ import annotations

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
    model is not `names[1]`. `what` heads the bars. The first model is Google's."""
    w, rh = 760, 56
    top = 46 + 14 * len(subtitles)
    x0, x1, xfa = 340, 612, 728
    h = top + rh * len(rows) + 30
    out = [svg_open(w, h, title, size=12), *head(title, *subtitles)]
    out.append(f"<text x='{x0}' y='{top - 8}' fill='{QUIET}' font-size='11'>{esc(what)}</text>")
    out.append(
        f"<text x='{xfa}' y='{top - 8}' fill='{QUIET}' font-size='11' text-anchor='middle'>false alarms</text>"
    )
    for i, r in enumerate(rows):
        y = top + i * rh
        # the row's label shares its line with the model's name: stop if it would run into it
        # (widths estimated from the character count: about 6.6 units a character in the
        # name's size and weight, 5.7 in the smaller text, 6 in the model's name)
        room = x0 - 8 - 6.0 * max(len(names[0]), len(r.get("gl_name", names[1]))) - 18
        if 5.7 * len(r["sub"]) > room or 6.6 * len(r["name"]) > room:
            raise ValueError(f"{r['name']!r} / {r['sub']!r}: too long for the label column")
        out.append(f"<line x1='8' x2='{w - 8}' y1='{y}' y2='{y}' stroke='{LINE}'/>")
        out.append(
            f"<text x='8' y='{y + 23}' fill='{INK}' font-size='13' font-weight='600'>{esc(r['name'])}</text>"
        )
        out.append(f"<text x='8' y='{y + 40}' fill='{QUIET}' font-size='11'>{esc(r['sub'])}</text>")
        pair = (
            (names[0], C26, r["g"], r["fa_g"], y + 12),
            (r.get("gl_name", names[1]), INC, r["gl"], r["fa_gl"], y + 32),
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
