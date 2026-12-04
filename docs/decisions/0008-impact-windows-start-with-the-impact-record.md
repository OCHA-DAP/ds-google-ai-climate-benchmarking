---
status: proposed
date: 2026-12-04
---

# 0008. An impact window starts where the impact record starts: EM-DAT from 2000

## Context and problem statement

The year ledger scores each model's flagged years against EM-DAT. Its baseline starts in
1998, and its EM-DAT window did too. The team's EM-DAT loader returns events from 2000 on:
by default it leaves out the events EM-DAT's own `Historic` column marks, which are the ones
before 2000. A year with no event in the table was scored as a year with no impact, so 1998
and 1999 counted as impact-free years in Nigeria, Nepal, Bangladesh and Niger. The 1998
Bangladesh flood was one of them. A code review found it on 3 December 2026.

## Considered options

- Start the EM-DAT window in 2000, where the loaded record starts
- Load the historic events too and keep the window at 1998

## Decision

Chosen option: start the window in 2000. `year_ledger.EMDAT_FROM` holds the year, the loader
is checked against it on every run, and 1998 and 1999 are blank in the EM-DAT columns and
are not scored. The rule is general: an impact window starts with the first year its source
covers, as the CERF window already does (2006).

The choice rests on what the two halves of the benchmark already did, not on which option
favours a model: the country evaluation (`impact_eval/score.py`) has scored EM-DAT from 2000
since it was written, and the loader's default is the team's standing convention for this
dataset.

### Consequences

- Good: both halves of the benchmark read EM-DAT over the same years, through the loader's
  default.
- Good: a year is scored as "no impact" only where the record could have held an event.
- Bad: two years fewer per framework on the EM-DAT side, and the largest flood in
  Bangladesh's record, 1998, is outside the comparison.
- What moved, pooled over the six frameworks, EM-DAT side: GRRR 2026 catches 15 of 28 impact years against the incumbents' 17, with 11 false
  alarms against 13, a critical success index of 0.38 against 0.41, and an interval of the
  difference of [-0.18, +0.11]. It was 15 against 17 of 29, with 15 false alarms against 17, and 0.34 against 0.37. The CERF
  side does not change in its counts.

## Pros and cons of the options

### Start the window in 2000

- Good, because it matches the country evaluation and the loader's default.
- Bad, because it drops two years the models do have.

### Load the historic events and keep 1998

- Good, because it keeps the 1998 Bangladesh flood, which GRRR 2026 flags and GloFAS v4 does
  not.
- Bad, because the ledger would read a different EM-DAT record from the country evaluation.
- Bad, because its effect is known: it moves the pooled comparison towards GRRR 2026, so
  choosing it now would not be a neutral choice.
- Measured once on 4 December 2026 and not regenerated: 17 against 18 of 29 impact
  years, 13 false alarms against 16, a critical success index of 0.41 against 0.40, interval
  of the difference [-0.12, +0.14]; Bangladesh 3 against 3 of 5.
