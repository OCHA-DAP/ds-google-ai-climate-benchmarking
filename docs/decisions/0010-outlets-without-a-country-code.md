---
status: proposed
date: 2026-12-04
---

# 0010. An outlet in a territory with no country code is counted with the country whose impact record covers it

## Context and problem statement

The country evaluation gives every Google outlet a country by joining it to Natural Earth's
1:50m polygons, then compares each country's rivers with that country's EM-DAT and CERF
records. Natural Earth gives four polygons no ISO code: Somaliland, Kosovo, Northern Cyprus
and the Siachen Glacier. Their outlets joined no country, so Somalia was scored without
1,333 of its 5,025 outlets and Serbia without 78 of its 688, while EM-DAT files the floods
of both territories under Somalia and Serbia. A code review found it on 3 December 2026.

## Considered options

- Leave the four polygons unassigned
- Count each with the scored country whose impact record covers it, and leave the others
  unassigned
- Replace Natural Earth with a boundary set that has no such polygons

## Decision

Chosen option: count each with the scored country whose impact record covers it.
`check_grrr_coverage.NE_NO_ISO` lists the four polygons one by one, and a Natural Earth file
with a fifth stops the run. Somaliland's outlets are counted with Somalia and Kosovo's with
Serbia, because EM-DAT files their floods there (the comment beside each names two events).
Northern Cyprus stays unassigned because Cyprus is not one of the scored countries. The
Siachen Glacier stays unassigned because it lies between two countries that are.

This is a rule for pairing rivers with the impact record that covers them. It says nothing
about the status of any territory, and the site's footer carries the disclaimer. The Natural
Earth file is pinned to a commit and checked by hash, so the join cannot change under the
benchmark.

### Consequences

- Good: a country's rivers and its impact record cover the same ground.
- Good: a new polygon without a code cannot join the analysis unnoticed.
- Bad: the grouping follows a disaster database's bookkeeping, and the names on the site are
  Natural Earth's. Both are conveniences, and the footer says so.
- Bad: a change to this list changes which points a country has, and the per-country files
  have to be pulled again. `impact_eval/common.check_points` refuses to score a country whose
  files do not match the points table.
- What moved: Somalia has 5,025 outlets and 1,138 matched points, from 3,692 and 886. Serbia
  has 688 and 233, from 610 and 214. All countries together have 75,462 points, from 75,191.
  Pooled at the 5-year level Google catches 80 of 146 CERF allocation years, from 81, against
  68 for GloFAS v4. In Somalia alone the two models are now level on EM-DAT's worst years at
  the 5-year level, 3 of 5 each, where Google had 3 against 2.

## Pros and cons of the options

### Leave the four polygons unassigned

- Good, because the benchmark takes no position on any of them.
- Bad, because Somalia and Serbia are then scored on part of the territory their impact
  records describe, for both models alike.

### Count each with the country whose impact record covers it

- Good, because the comparison is then like with like.
- Bad, because it needs a hand-kept list.

### Replace Natural Earth

- Good, because a United Nations boundary set would follow United Nations practice.
- Bad, because it is a larger change than the fault called for, and every country's points
  would have to be checked again. Worth doing if the country evaluation is published beyond
  this site.
