---
status: proposed
date: 2026-12-03
---

# 0006. A station is compared on the framework's own basin; otherwise on the basin its GloFAS cell falls in, checked by drainage area

Supersedes [0004](0004-station-basin-matching.md).

## Context and problem statement

A gauge test compares two models at one station, so both series must be the same stretch of
river. Google's release is keyed by HydroBASINS sub-basin; the frameworks know their stations
as a GloFAS grid cell, a gauge, or a Google basin id. Decision 0004 chose the basin by closest
drainage area within 25 km of the gauge. Reviewing its maps raised two objections: the rule
could pick a basin the framework does not use even where the framework states one, and
"closest area nearby" does not say why a basin is the right one.

## Considered options

- Closest drainage area within 25 km (decision 0004)
- The basin recorded in the framework's repository, wherever one is recorded
- The framework's own basin where it triggers on Google; otherwise the basin whose polygon
  contains the framework's reference point, accepted only if its drainage area agrees

## Decision

Chosen option: the third.

1. Where the framework triggers on Google basins, its basins are used as they are.
2. Otherwise the starting point is the basin whose polygon contains the framework's
   reference point: the GloFAS cell its series comes from, or the gauge where it has no
   model cell.
3. That basin is accepted when its upstream area is within 10% of the GloFAS upstream area
   at the reference. Otherwise a confluence or a grid offset sits between the two, and the
   adjacent basin (up or down the network, or an outlet within 25 km) whose area matches is
   taken, with the reason recorded.
4. Each station gets a verdict: `ok` within 10%, `check` within 25% or when a gauge sits
   within its own coordinate precision of a confluence that brings at least 5% of the area,
   `fail` beyond.
5. A basin recorded elsewhere for the station is scored beside the rule's choice, so a
   published number can be reproduced on the basin it was computed on.

`scripts/basins.py` implements the rule, `scripts/map_stations.py` writes the one station
table every script reads (`results/stations/stations.csv`) and the map data for the audit page.

### Consequences

- Good: the comparison is on what the framework uses. At all 17 stations whose basin is the
  framework's own, the rule applied independently lands on the same basin.
- Good: containment gives a reason (a polygon's outlet is downstream of everything in it),
  and the area check catches a cell centre that lands in a neighbouring tributary.
- Good: where the rule and a recorded basin differ, both are scored and the difference is
  visible. Chatara is the case: the Nepal repository's basin ends above the Tamor, the
  framework's GloFAS cell is below it.
- Bad: a gauge at a confluence cannot be settled by geometry. Lokoja was settled with
  observed flow; Yidere Bode is left as `check`.
- Bad: HydroBASINS and GloFAS areas differ by up to 10% on the same reach, so the band is a
  convention.

## Pros and cons of the options

### Closest drainage area within 25 km

- Good, because one quantity decides.
- Bad, because it can move a station off the framework's own basin, and "nearby" has no
  hydrological meaning.

### The recorded basin wherever one exists

- Good, because it reproduces published numbers.
- Bad, because a recorded basin can be wrong (Chatara, Lokoja), and most stations have none.

### Framework's basin, else containment with an area check

- Good, because it follows the framework first and gives a checkable reason otherwise.
- Bad, because it needs the HydroBASINS polygons and the GloFAS cell index to run.
