---
status: proposed
date: 2026-12-07
---

# 0011. The results answer two questions, each Google against GloFAS; Google's own update is an appendix

## Context and problem statement

The results page opened on a summary that compared GRRR 2026 with "the incumbent", which
decision 0007 defines as the model each design was scored on. That made one summary out of
three kinds of comparison: against GloFAS, against Google's own earlier model (Nigeria's
action trigger and Somalia's Gu windows were designed on it), and against an observed gauge
(Niger). The headline tallies were mostly not comparisons with GloFAS: 3 of the 14 gauge-test
stations, and 7 of the 16 CERF years in the year ledger. The project lead, reviewing the page
on 4 to 7 December 2026, could not tell which two models a sentence compared, and said the
point of the work was never to compare Google's two releases.

## Considered options

- Keep the pooled summary, with the note at the top on what "incumbent" means
- Keep one summary and split each pooled tally by comparator
- Open on two questions, each Google against GloFAS, and move Google's own update to an
  appendix

## Decision

Chosen option: two questions. The project lead asked for this framing on 7 December 2026:
the two questions, each Google against GloFAS, with Google's own update in an appendix. The
rest of this record is proposed and has not been reviewed: which mechanisms count under the
first question, and the rule that gives each one its word.

1. If a framework swapped GloFAS for Google's model, would it be better? Answered for each
   mechanism that runs on GloFAS and has a gauge test: Chad, Nepal and Bangladesh on GloFAS
   v4, and Somalia's Deyr windows on GloFAS v5. The word given to each (better, worse, no
   better) comes from two counts alone, observed events caught and false alarms
   (`facts._verdict`), and the years each model flags at the framework's threshold are set
   against the CERF and EM-DAT record for the three GloFAS v4 frameworks.
2. Across every country CERF has funded a flood response in, which model is closer to what
   happened? Google's 2026 model against GloFAS v4, whether or not the country has a
   framework.

Nigeria's action trigger and Somalia's Gu windows enter neither answer. They are in an
appendix on what Google's update changed for the mechanisms already on Google, with the note
on what is live. Niger and Uganda are named as not compared. Decision 0007 still defines the
"incumbent" of the appendix's gauge figure and year ledger, and where those pool across
comparators the page says so and gives the split.

### Consequences

- Good: each headline sentence names its two models, and the first screen is two answers and
  three figures.
- Good: the page answers the grant's question, where an AI model adds value against what the
  frameworks use, and not a question about Google's releases.
- Bad: the first answer rests on four mechanisms with 5, 34, 9 and 6 observed events. The
  earlier headline looked larger because it pooled.
- Bad: the year-ledger counts for the three GloFAS v4 frameworks (3 against 4 of 8 CERF
  years; 3 against 5 of 10 since decision 0012) carry no interval. The bootstrap in `year_ledger.py` is run for each framework and
  for all six, not for this subset.
- Bad: the word for a mechanism is a convention. On the critical success index, which the
  appendix reports, Nepal is "lower" where the first screen says "no better": both models
  catch 1 of 9 crossings and Google's raises more false alarms.
- Bad: a word describes the gauge test only. Chad is "better" at N'Djamena, and at its
  threshold both models flag the same CERF and EM-DAT years, Google's with more false alarms
  on the CERF record. The first screen says so beside the word.
- The paper outline keeps its summary lines, which still quote the pooled tallies. The
  project lead asked for it to be left as it is; it should follow this decision when its
  per-framework verdicts are written.

## Pros and cons of the options

### Keep the pooled summary

- Good, because one tally is short.
- Bad, because its first reader could not say what it compared, and most of it was not
  against GloFAS.

### One summary, tallies split by comparator

- Good, because nothing is mixed.
- Bad, because the reader still meets Google's own update before the question they came
  with.

### Two questions against GloFAS

- Good, because each answer can be said in a sentence.
- Bad, because the mechanisms already on Google are out of the headline, and a reader who
  runs one has to go to the appendix.
