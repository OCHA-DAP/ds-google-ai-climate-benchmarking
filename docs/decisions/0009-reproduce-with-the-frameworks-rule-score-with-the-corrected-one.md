---
status: proposed
date: 2026-12-04
---

# 0009. Where a framework's own method has a flaw, reproduce with its rule and score with the corrected one

## Context and problem statement

The gauge tests rerun each framework's own evaluation, through the framework's own method,
on its incumbent model and on GRRR 2026. A code review on 3 December 2026 found two places
where the method copied from a framework repository does something its author did not
intend:

- Nepal's event rule measures the gap between events from the first day of the last event,
  so one exceedance longer than a week is counted as several events, and several false
  alarms. The benchmark had reused the rule for Bangladesh, where nothing is reproduced.
- Somalia's best-lag correlation shifts the gauge record by rows after its missing days are
  dropped, so across a gap a lag of three is not three days.

Both are needed to reproduce the frameworks' published numbers. Neither should decide which
model looks better.

## Considered options

- Keep the framework's rule everywhere, as "the framework's own test"
- Replace the rule and drop the framework's
- Compute both: the framework's rule for the reproduction check, the corrected rule for
  every number the benchmark reports

## Decision

Chosen option: compute both. The framework's rule is kept in the results beside the
corrected one and is used for one thing, checking the published numbers:

- Nepal: `n_matched_book` and `false_alarms_book` in `results/rescore/npl_*.csv`. The
  reported counts are spells: a new event starts when more than seven days pass without an
  exceedance.
- Somalia: `daily_rho_ref_rowshift` in `results/rescore/som_2023.csv`. The reported
  correlations shift the gauge by calendar days.
- Bangladesh has no published number, so it carries the corrected rule alone. Its observed
  floods are merged the same way: two runs seven days or fewer apart are one flood.

A best lag that sits on the edge of the range searched is marked (`lag_ref_at_bound`,
`lag_own_at_bound`) and the site does not present it as a measured lag.

### Consequences

- Good: the reproduction check still compares like with like, so it still shows the code is
  the framework's.
- Good: a model with longer spells above its level is not charged a false alarm for each
  extra week.
- Bad: two conventions sit in the same table, and a reader has to know which one a number
  uses. The site's Nepal table shows both.
- Bad: the benchmark's false-alarm counts for Nepal no longer equal what the Nepal repository
  would print.
- What moved: 
  - Nepal: the crossings caught are the same in all 44 rows and the false alarms are lower
    in 22. At Chisapani at the 2-year level GRRR 2026 has 21 and GloFAS v4 has 26, where the
    book's rule gives 32 and 32.
  - Bangladesh: the record holds six severe floods, not seven (14 and 23 July 2020 are one).
    GRRR 2026 catches 1 of 6 at its own quantile and 2 at the shipped level, where it caught
    2 and 3 of seven. GloFAS v4 catches 3 either way.
  - Somalia: no daily correlation moves by more than 0.008, the best lag changes in 7 of 42
    station-season rows, and no episode count changes. On the spoke's convention the
    published correlations are reproduced within 0.005 at 12 of 14 station-seasons, as before.

## Pros and cons of the options

### Keep the framework's rule everywhere

- Good, because every number is exactly what the framework's code gives.
- Bad, because the false-alarm comparison between two models then depends on how long each
  stays above its level, which is not what a false alarm is.

### Replace the rule and drop the framework's

- Good, because there is one convention.
- Bad, because the published numbers could no longer be checked on the convention that
  produced them, and a difference from them could not be told from a bug.

### Compute both

- Good, because each number is on the convention that suits its purpose.
- Bad, because it is more code and more columns.
