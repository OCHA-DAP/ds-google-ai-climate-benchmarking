---
status: accepted
date: 2026-12-07
---

# 0012. In the framework test, every CERF flood allocation year is an impact year

## Context and problem statement

The year ledger scores each framework's models against two impact records. For both it
kept only the years whose amount reached the Weibull level at the framework's return
period. On CERF rapid-response flood US$ that left out Bangladesh's 2016 (US$1.8 million)
and 2017 (US$3.4 million) under a level of US$3.6 million, and no year in Nepal or Chad.
A model that flagged 2017 was scored a false alarm in a year CERF funded a flood response,
and the same year is an EM-DAT impact year in the same test. The country evaluation
already counts every allocation year.

## Considered options

1. Keep the size level on CERF US$.
2. Count every rapid-response flood allocation year.
3. Count an allocation year only when the framework's gauge also recorded a flood.

## Decision outcome

Option 2, decided with the user on 7 December 2026. An allocation is already a judgement
that a flood needed a response. The framework's own anticipatory years stay excluded.
EM-DAT keeps its level, because most years have some people affected.

- Option 1 rejected: the cut is on dollars, not on the river; it turns on small
  differences in amount and contradicts the EM-DAT side and the country evaluation.
- Option 3 rejected: it would address allocations being national while a framework watches
  one river, but it mixes this comparison with the gauge test, which is reported apart.

## Consequences

- Allocations are national and may be for a flood away from the framework's river. The
  page says so.
- `impact_threshold` is blank on CERF rows of `results/ledger/impact_corr.csv`.
