"""Maps for the site, as inline SVG.

`station(u, data)` draws one station of the audit from results/stations/maps/<slug>.json: the
GloFAS river network, the polygon of the basin scored, any other basin recorded for the
station, the framework's GloFAS cell at its true size, the gauge, and every outlet nearby.
`country(points, grid)` draws the kept points of one country of the 61-country evaluation.

Equirectangular, scaled so a kilometre is the same length east-west and north-south at the
map's centre. No basemap and no boundaries are drawn.
"""

from __future__ import annotations

import math

from charts import esc

W = 520
CELL = 0.05  # GloFAS grid, degrees
BASIN, OTHER, CELLC, NET, FAINT = (
    "var(--accent)",
    "var(--warn)",
    "var(--inc)",
    "var(--net)",
    "var(--muted)",
)


def station(u: dict, data: dict) -> str:
    lat0, lon0 = data["center"]
    half = data["half_deg"]
    k = math.cos(math.radians(lat0))
    H = round(W / k) if k > 0.5 else W * 2
    sx = lambda lon: (lon - (lon0 - half)) / (2 * half) * W
    sy = lambda lat: ((lat0 + half) - lat) / (2 * half) * H
    out = [
        f"<svg viewBox='0 0 {W} {H}' role='img' aria-label='{esc(u['station'])}: river network, basin scored and reference point' font-family='var(--body)' font-size='11'>",
        f"<defs><clipPath id='c-{u['slug']}'><rect width='{W}' height='{H}'/></clipPath></defs>",
        f"<rect width='{W}' height='{H}' fill='var(--panel)'/>",
        f"<g clip-path='url(#c-{u['slug']})'>",
    ]

    def poly(hid: str, **style) -> str:
        d = "".join(
            "M" + "L".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in ring) + "Z"
            for ring in data["polygons"][hid]
        )
        st = " ".join(f"{a.replace('_', '-')}='{v}'" for a, v in style.items())
        return f"<path d='{d}' {st}/>"

    recorded = [x for x in u["recorded"] if x["hybas"] != u["hybas"]]
    show_containing = u["containing"] != u["hybas"] and u["containing"] not in {
        x["hybas"] for x in recorded
    }
    out.append(poly(u["hybas"], fill=BASIN, fill_opacity="0.16", stroke=BASIN, stroke_width="1.4"))
    for x in recorded:
        out.append(
            poly(
                x["hybas"],
                fill=OTHER,
                fill_opacity="0.07",
                stroke=OTHER,
                stroke_width="1.4",
                stroke_dasharray="5 3",
            )
        )
    if show_containing:
        out.append(
            poly(
                u["containing"],
                fill="none",
                stroke=FAINT,
                stroke_width="1.2",
                stroke_dasharray="2 3",
            )
        )
    # river network: each cell to the cell it drains to, width by drainage area
    for x1, y1, x2, y2, km2 in data["network"]:
        wd = 0.4 + 1.5 * max(math.log10(km2) - 2.5, 0) / 3.5
        out.append(
            f"<line x1='{sx(x1):.1f}' y1='{sy(y1):.1f}' x2='{sx(x2):.1f}' y2='{sy(y2):.1f}' stroke='{NET}' stroke-width='{wd:.2f}' stroke-linecap='round'/>"
        )
    box = data.get("search_box_deg")
    rlat, rlon = u["ref"]
    if box and u["ref_kind"] == "gauge":
        out.append(
            f"<rect x='{sx(rlon - box):.1f}' y='{sy(rlat + box):.1f}' width='{sx(rlon + box) - sx(rlon - box):.1f}' height='{sy(rlat - box) - sy(rlat + box):.1f}' fill='none' stroke='{FAINT}' stroke-dasharray='6 4'/>"
        )
    shown = {u["hybas"], *(x["hybas"] for x in recorded)}
    for lon, lat, hid, _ in data["outlets"]:
        if str(hid) not in shown:
            out.append(
                f"<circle cx='{sx(lon):.1f}' cy='{sy(lat):.1f}' r='2' fill='{FAINT}' fill-opacity='0.7'/>"
            )
    for x in recorded:
        la, lo = x["outlet"]
        out.append(
            f"<circle cx='{sx(lo):.1f}' cy='{sy(la):.1f}' r='6' fill='var(--panel)' stroke='{OTHER}' stroke-width='2'/>"
        )
    la, lo = u["outlet"]
    out.append(f"<circle cx='{sx(lo):.1f}' cy='{sy(la):.1f}' r='6' fill='{BASIN}'/>")
    if u["cell"]:
        la, lo = u["cell"]
        out.append(
            f"<rect x='{sx(lo - CELL / 2):.1f}' y='{sy(la + CELL / 2):.1f}' width='{sx(lo + CELL / 2) - sx(lo - CELL / 2):.1f}' height='{sy(la - CELL / 2) - sy(la + CELL / 2):.1f}' fill='{CELLC}' fill-opacity='0.12' stroke='{CELLC}' stroke-width='2'/>"
        )
    if u["gauge"]:
        la, lo = u["gauge"]
        x, y = sx(lo), sy(la)
        out.append(
            f"<polygon points='{x:.1f},{y - 8:.1f} {x - 7:.1f},{y + 5:.1f} {x + 7:.1f},{y + 5:.1f}' fill='var(--fg)' stroke='var(--panel)' stroke-width='1'/>"
        )
    out.append("</g>")
    # 10 km scale bar
    bar = 10 / (111.32 * k) / (2 * half) * W
    out.append(
        f"<line x1='{W - 16 - bar:.1f}' x2='{W - 16}' y1='{H - 14}' y2='{H - 14}' stroke='var(--fg)' stroke-width='2'/>"
    )
    out.append(
        f"<text x='{W - 16 - bar / 2:.1f}' y='{H - 20}' text-anchor='middle' fill='var(--fg)' font-size='10'>10 km</text>"
    )
    out.append(f"<rect width='{W}' height='{H}' fill='none' stroke='var(--line)'/>")
    out.append("</svg>")
    legend = [
        f"<span><i class='sw sw-basin'></i>basin scored for GRRR 2026 ({u['hybas']})</span>",
        "<span><i class='sw sw-dot'></i>outlet of that basin, at its downstream end</span>",
    ]
    for x in recorded:
        legend.append(
            f"<span><i class='sw sw-ring'></i>outlet of the basin recorded by {esc(x['label'])} ({x['hybas']}); its polygon dashed</span>"
        )
    if show_containing:
        what = "cell" if u["cell"] else "gauge"
        legend.append(
            f"<span><i class='sw sw-cont'></i>polygon the {what} falls in ({u['containing']})</span>"
        )
    if u["cell"]:
        legend.append(
            "<span><i class='sw sw-cell'></i>the GloFAS cell the framework's series comes from, at its size</span>"
        )
    if u["gauge"]:
        legend.append("<span><i class='sw sw-gauge'></i>gauge</span>")
    if box and u["ref_kind"] == "gauge":
        legend.append(
            "<span><i class='sw sw-box'></i>where the GloFAS reference area is read (0.1° around the gauge)</span>"
        )
    legend.append(
        "<span><i class='sw sw-net'></i>GloFAS river network, wider with drainage area</span>"
    )
    legend.append("<span><i class='sw sw-out'></i>other outlets of the release</span>")
    return "".join(out) + f"<div class='maplegend'>{''.join(legend)}</div>"


RHO_BINS = [
    (30, "var(--bad)", "under 0.3"),
    (60, "var(--warn)", "0.3 to 0.6"),
    (80, "var(--mid)", "0.6 to 0.8"),
    (101, "var(--accent)", "0.8 and over"),
]
PANEL = 330


def country(points: list[dict], grid: dict) -> tuple[str, dict]:
    """The kept points of one country coloured by the two models' daily correlation there.
    Returns the SVG and the counts per correlation class."""
    res = grid["res"]
    lats = [grid["lat0"] - int(p["row"]) * res for p in points]
    lons = [grid["lon0"] + int(p["col"]) * res for p in points]
    la0, la1, lo0, lo1 = min(lats) - 0.3, max(lats) + 0.3, min(lons) - 0.3, max(lons) + 0.3
    k = max(math.cos(math.radians((la0 + la1) / 2)), 0.2)
    span_x, span_y = (lo1 - lo0) * k, la1 - la0
    scale = PANEL / max(span_x, span_y)
    w, h = max(span_x * scale, 40), max(span_y * scale, 40)
    px = max(res * scale, 1.5)
    paths: dict[int, list[str]] = {i: [] for i in range(len(RHO_BINS))}
    counts = [0] * len(RHO_BINS)
    for p, la, lo in zip(points, lats, lons, strict=True):
        rho = int(p["rho"])
        b = next(i for i, (edge, _, _) in enumerate(RHO_BINS) if rho < edge)
        s = px * (1.0 if p["size"] == "1" else (1.5 if p["size"] == "2" else 2.2))
        x, y = (lo - lo0) * k * scale - s / 2, (la1 - la) * scale - s / 2
        paths[b].append(f"M{x:.1f},{y:.1f}h{s:.1f}v{s:.1f}h-{s:.1f}z")
        counts[b] += 1
    out = [
        f"<svg viewBox='0 0 {w:.0f} {h:.0f}' width='{w:.0f}' height='{h:.0f}' role='img' aria-label='kept points'>"
    ]
    for i in (3, 2, 1, 0):  # the low-correlation points on top, where they can be seen
        if paths[i]:
            out.append(f"<path d='{''.join(paths[i])}' fill='{RHO_BINS[i][1]}'/>")
    out.append("</svg>")
    return "".join(out), {"n": len(points), "low": counts[0], "counts": counts}


def points_plain(points: list[dict], grid: dict, label: str) -> str:
    """The kept points of one country in one colour, bigger for bigger rivers: what a river
    point is, for a reader meeting the word. Sizes follow the three river-size classes."""
    res = grid["res"]
    lats = [grid["lat0"] - int(p["row"]) * res for p in points]
    lons = [grid["lon0"] + int(p["col"]) * res for p in points]
    la0, la1, lo0, lo1 = min(lats) - 0.3, max(lats) + 0.3, min(lons) - 0.3, max(lons) + 0.3
    k = max(math.cos(math.radians((la0 + la1) / 2)), 0.2)
    span_x, span_y = (lo1 - lo0) * k, la1 - la0
    scale = PANEL / max(span_x, span_y)
    w, h = max(span_x * scale, 40), max(span_y * scale, 40)
    radius = {"1": 1.1, "2": 1.8, "3": 2.6}
    dots = []
    for p, la, lo in zip(points, lats, lons, strict=True):
        x, y = (lo - lo0) * k * scale, (la1 - la) * scale
        r = radius[p["size"]]
        dots.append(f"M{x - r:.1f},{y:.1f}a{r},{r} 0 1,0 {2 * r},0a{r},{r} 0 1,0 -{2 * r},0")
    return (
        f"<svg viewBox='0 0 {w:.0f} {h:.0f}' width='{w:.0f}' height='{h:.0f}' role='img'"
        f" aria-label='{label}'><path d='{''.join(dots)}' fill='var(--accent)'/></svg>"
    )


def points_flagged(points: list[dict], grid: dict, key: str, colour: str, label: str) -> str:
    """One country's points for one year and model: grey where the point stayed under its own
    5-year level, in the model's colour where its highest flow reached it. Step 1 of the
    country test, drawn."""
    res = grid["res"]
    lats = [grid["lat0"] - int(p["row"]) * res for p in points]
    lons = [grid["lon0"] + int(p["col"]) * res for p in points]
    la0, la1, lo0, lo1 = min(lats) - 0.3, max(lats) + 0.3, min(lons) - 0.3, max(lons) + 0.3
    k = max(math.cos(math.radians((la0 + la1) / 2)), 0.2)
    span_x, span_y = (lo1 - lo0) * k, la1 - la0
    scale = PANEL / max(span_x, span_y)
    w, h = max(span_x * scale, 40), max(span_y * scale, 40)
    radius = {"1": 1.1, "2": 1.8, "3": 2.6}
    paths = {"0": [], "1": []}
    for p, la, lo in zip(points, lats, lons, strict=True):
        x, y = (lo - lo0) * k * scale, (la1 - la) * scale
        r = radius[p["size"]]
        paths[p[key]].append(f"M{x - r:.1f},{y:.1f}a{r},{r} 0 1,0 {2 * r},0a{r},{r} 0 1,0 -{2 * r},0")
    return (
        f"<svg viewBox='0 0 {w:.0f} {h:.0f}' width='{w:.0f}' height='{h:.0f}' role='img'"
        f" aria-label='{label}'><path d='{''.join(paths['0'])}' fill='var(--line)'/>"
        f"<path d='{''.join(paths['1'])}' fill='{colour}'/></svg>"
    )
