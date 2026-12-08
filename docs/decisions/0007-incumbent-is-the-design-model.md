---
status: proposed
date: 2026-12-03
---

# 0007. "Incumbent" is the model a framework's design was scored on, season by season where the design says so

## Context and problem statement

Every comparison is GRRR 2026 against an incumbent. Two things made "the model the framework
runs on" ambiguous. Somalia's adopted mechanism gives each season's windows one model, Google
in Gu and GloFAS v5 in Deyr, and the benchmark had been comparing against GloFAS v5 in both
seasons, following an earlier design. And on 30 November 2026 Google's live service moved to
GRRR 2026, so for Nigeria and for Somalia's Gu windows the model that runs today is the one
under test.

## Considered options

- The model that is live today
- One model per framework, the one that carries most of its trigger
- The model each part of the design was scored on when it was calibrated, by season where
  the design assigns models by season

## Decision

Chosen option: the model the design was scored on. Which model that is comes from
`reference/frameworks.toml` (`runs_on`, and for Somalia `gu_model` and `deyr_model`), each
with its quote. For Somalia the incumbent is GRRR 2023 on Gu and GloFAS v5 on Deyr: in the
year ledger by the season of the maximum, in the gauge table by the season an episode starts
in. What is live today is stated separately on the site, with the date it was read, and is
not what the comparisons are against.

### Consequences

- Good: the comparison answers the question a framework owner has: what changes relative to
  the model the thresholds and the backtest came from.
- Good: scored this way, Somalia's incumbent column in the year ledger flags exactly the
  mechanism's own eight backtest years, which the earlier definition did not.
- Bad: the Somalia incumbent has no record after 2023, because the earlier Google model's
  reanalysis ends there.
- Bad: "incumbent" no longer means "what would be replaced" for the two mechanisms already
  on the new model. The site said so at the top until 7 December 2026. Since
  [decision 0011](0011-two-questions-against-glofas.md) those two mechanisms are in an
  appendix of their own and enter neither headline answer.
- The numbers moved when this was applied: on the gauge table GRRR 2026 has the higher
  critical success index at 5 of 14 stations, lower at 6 and equal at 3 (it was 4, 8 and 2).

## Pros and cons of the options

### The model that is live today

- Bad, because for Nigeria and Somalia's Gu windows it is the model under test, so there is
  nothing to compare.

### One model per framework

- Good, because it is simple.
- Bad, because for Somalia it scores Gu floods against a model the mechanism does not use in
  Gu.

### The model the design was scored on

- Good, because it is a fact about each design that a source states.
- Bad, because it needs a per-season reading for Somalia.
