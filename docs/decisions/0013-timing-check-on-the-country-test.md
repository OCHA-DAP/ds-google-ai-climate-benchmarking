---
status: proposed
date: 2026-12-08
---

# 0013. A timing check on the country test: was the model in flood when the event happened

## Context and problem statement

The country test counts by country and calendar year. A model is credited
with a hit when it flags the year the record holds. Nothing checks that the model's rivers
were in flood in the same weeks as the recorded flood, so a March peak counts for an October
flood. The stored pull kept one number per point and year and could not say when.

`pull_spells.py` now stores, for every complete point, the runs of days at or above the
point's own level, for both models. The rule that turns those dates into a check has to be
fixed before all 59 countries are scored, so it is not tuned on the result.

## Considered options

1. Leave the test annual and state the limit.
2. Replace the annual test with a windowed one.
3. Keep the annual test and report beside it how many of its hits fall in a window around
   the event.

## Decision outcome

Option 3, proposed. The annual counts stay as they are. For each hit, a second count says
whether the model was in flood at the time.

The rule, for each model and each hit in the 5-year test:

- **In flood at the time.** Of the points the model flags in that country and year, the
  share with a day at or above their level inside the event's window. The hit is "in
  window" when that share is at least one half.
- **EM-DAT window.** From W days before the start date of an event to W days after its end
  date. A year with several events uses the union of their windows. An event with no start
  day uses the whole start month. Only events with people affected count.
- **CERF window.** The 2W days up to the first project approval date of an application,
  since an allocation follows the flood. The window may reach into the previous calendar
  year; the points counted are still those the model flags in the allocation's year. The
  12 anticipatory applications are left out of this check, because they were released on a
  forecast.
- **Two widths.** W = 30 and W = 60 days, both reported.
- **Same dates, other years.** Each window is also moved to the same calendar dates in
  every other year the model flags in that country that the record does not hold. How
  often the model is in window there is what the season alone produces.

Rejected:

- Option 1: the limit is large enough that the user could not tell what was being measured.
- Option 2: it would replace a simple count with one that depends on a window and a share,
  and it cannot be done for the place of a CERF allocation at all.

## Consequences

- Floods are seasonal, so a model in flood in the wet season will often be in window by
  chance. A high in-window share is weak evidence that the model saw the same flood. A low
  one is strong evidence that it did not. The page has to say this.
- Place is not checked. EM-DAT names admin units for 90% of events, so the same spells
  support a second check by place. CERF has no structured location.
- `results/` gains the months in which an EM-DAT flood with people affected started, for
  the six framework countries, to mark them on a timeline. Months, not event records: no
  event identifier, day, place or figure is stored.
- The half share and the two widths are judgement calls, fixed here before the full run.
