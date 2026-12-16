---
status: proposed
date: 2026-12-15
---

# 0014. Question 1 without a trigger level: rank correlations with the gauge, not R² or discharge scores

## Context and problem statement

Question 1 compares the models by flood events caught and false alarms at each framework's
own level. Those counts are small (5 to 34 floods per mechanism) and depend on where the level
sits. The reviewer asked for objective, threshold-free measures against the gauges as well:
correlation, Spearman, R². The year ledger already gives ROC AUC by year.

Every Question 1 gauge records water level, not discharge: N'Djamena (DRE), Chatara (DHM),
Bahadurabad (FFWC) and the seven SWALIM gauges. The models give discharge.

## Considered options

1. Pearson correlation and R² of model flow against gauge level.
2. Discharge skill scores (NSE, KGE).
3. Rank (Spearman) correlations: day by day in the flood season, and of the season's peak
   across seasons, with a bootstrap interval on the difference between the models.

## Decision outcome

Option 3, in `scripts/gauge_skill.py`, shown in Appendix A and one paragraph of Question 1.

- Level and flow are tied by a rating curve that is not a straight line. Options 1 and 2
  would partly measure that curve, and option 2 also needs discharge on both sides.
- A trigger compares each model only with its own level, so a model that runs high or low
  throughout does not change when it fires. A rank measure is blind to that too, as the
  trigger is. NSE and KGE penalise it.
- Seasonal peaks are what a trigger reads. The daily correlation says how closely the model
  follows the river; the peak correlation says whether it ranks the flood seasons right.
- The daily correlation is taken at the best shift from 10 days behind to 45 ahead, because
  the models' flood wave at N'Djamena arrives about a month before the gauge's. Both models
  are read on the same days of the same counted seasons.

### Consequences

- Bangladesh gets no peak correlation: before 2016 the FFWC file holds only days above the
  danger level, which leaves 5 complete seasons.
- Nigeria's GRDC gauges do record discharge, so options 1 and 2 would be meaningful there.
  Nigeria is not in Question 1 (its trigger does not run on GloFAS) and is not scored here.
- A gauge whose record changes partway through can dominate a correlation over the whole
  record. Chatara's flood years all fall in 1999 to 2003 and none after; the page says so
  beside its numbers. The table carries a drift measure (the gauge's season ranks against
  each model's, over the years), but it is not shown: on 15 to 36 seasons it swings with no
  interval, as Chad's opposite signs for the two models show, so it is not a reliable
  general check.
