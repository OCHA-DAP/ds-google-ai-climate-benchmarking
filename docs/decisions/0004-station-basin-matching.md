---
status: superseded by [0006](0006-station-basin-rule.md)
date: 2026-11-17
---

# 0004. Match a gauge to a Google sub-basin by drainage area against the GloFAS grid, and audit every match

## Context and problem statement

Evaluation 1 scores GRR 2026 against the model each framework runs on at the framework's own
gauges. The Google release is keyed by HydroBASINS level-12 sub-basin and ships an unofficial
outlet file; the frameworks' gauges are known by coordinates (DHM, DRE, FFWC, ABN, GRDC, SWALIM)
or by a Flood Hub gauge id. A gauge sits on one reach, and on a large river the sub-basin
outlets are 10 to 30 km apart with tributaries joining between them. The first rule, the
largest basin within 10 km of the gauge, put N'Djamena on the Chari above the Logone confluence
(515k km²) when the gauge and the GloFAS cell carry the combined 603k km², and the Nigeria
notebook's hand mapping put Lokoja above the Benue confluence and Wuroboki 47 km from the GRDC
station. Nothing in the pipeline would have shown this. How should a gauge be matched to a
basin, and how is the match verified?

## Considered options

- Largest basin within 10 km (the first rule)
- Nearest outlet
- Closest drainage area to an independent reference (the GloFAS v4 upstream-area grid at the
  gauge), within 25 km, ties by distance; every match audited with a map and a verdict
- Hand mapping per station, as the spoke notebooks did

## Decision

Chosen option: closest drainage area to the GloFAS reference within 25 km, ties within 0.05 in
log ratio broken by distance, because drainage area is the one property a gauge, a GloFAS cell
and a HydroBASINS sub-basin all carry, the GloFAS grid is independent of Google's basins, and the
rule is the one `impact_eval/points.py` already applies to the 61-country run. Every station
is then audited by `scripts/audit_stations.py`: one map and one row per gauge, with a verdict
(`ok` within 10% of the reference, `check` within 25%, `fail` beyond that or when a candidate
basin matches the reference clearly better). Only `ok` stations carry a comparison in the main
text; `check` stations are shown with the reason. For a virtual Flood Hub gauge, which has no
independent location, the audit only tests that a GloFAS reach of that area exists at the
outlet.

### Consequences

- Good: a wrong reach is visible before it is scored, and the paper can show the maps.
- Good: the same rule for the framework gauges and for the 61-country points.
- Bad: HydroBASINS and GloFAS disagree on drainage area by up to 10% on some rivers (Koshi at
  Chatara 48k against 54k), so the 10% band is a convention, not a proof of the same reach;
  the map decides those.
- Bad: the mirror cell index (6.2 million cells) has to be loaded to map or audit; cache it.

## Pros and cons of the options

### Largest basin within 10 km

- Good, because it rejects small tributaries.
- Bad, because the combined reach's outlet is often more than 10 km away, so it picks the
  reach above a confluence (N'Djamena).

### Nearest outlet

- Bad, because the nearest outlet is usually a small tributary draining past the gauge.

### Closest drainage area to the GloFAS reference, audited

- Good, because it uses the quantity the gauge is defined by and an independent grid.
- Bad, because area conventions differ between the two drainage models; needs the map.

### Hand mapping per station

- Good, because a hydrologist's eye catches what a rule cannot.
- Bad, because it is not reproducible; the audit contradicts it at Lokoja, Wuroboki and Ibi
  (Lokoja on the GloFAS reference alone, since the GRDC file carries no catchment area; to
  confirm with the Nigeria spoke owner or the GRDC catalogue).
