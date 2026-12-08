---
status: proposed
date: 2026-12-08
---

# 0013. A timing and place check on the country test: was the model in flood when and where the event happened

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
- **In place, EM-DAT only.** Added on 8 December 2026 at the user's direction, after the
  time-only numbers for nine countries were on the page: the points that count have to be
  in the right place, not anywhere in the country. EM-DAT names the admin units of a flood
  by GAUL 2015 code. A hit is "in place" when, of the river points that lie in the units
  the year's floods name, at least one half have a day at or above their level inside that
  flood's own window. One flood's units are never paired with another flood's dates. A
  year is not checked for place when one of its floods names no unit (39% of country-years
  in 2020 to 2024, at most 4% before), or when the named units hold no river point.
- **CERF has no place.** The feed records no location, and its descriptive text is filled
  on 55% of applications. CERF hits are checked for time only.
- **Two widths.** W = 30 and W = 60 days, both reported.
- **Comparisons: same dates, other years.** Each hit's check is also moved to the same
  calendar dates, and for EM-DAT the same admin units, in every other year the model flags
  in that country that is not an impact year of the record. One hit against one such year
  is one comparison. A year is compared once for every hit of its country, so comparisons
  are not a count of years and a country with many hits weighs more. On CERF a comparison
  year has no allocation. On EM-DAT it is outside the highest years and may still hold a
  smaller flood; the comparisons with such a year are counted apart.

The half is of the river points in the named units, not of the points the model flags in
the whole country. The second reading was the first one tried. In the first four countries
scored (Angola, Burundi, Benin, Burkina Faso), the named units held fewer than half as many
river points as the model flagged nationwide in 11 of 13 hits, so that reading could not be
met whatever the model did: it measured the size of the named area. Burundi 2020 is the
example: the named units hold 4 river points and Google's model flags 39 in the country.
Both counts are stored for every hit. The half and the two widths did not move.

Rejected:

- Option 1: the limit is large enough that the user could not tell what was being measured.
- Option 2: it would replace a simple count with one that depends on a window and a share,
  and it cannot be done for the place of a CERF allocation at all.

## Consequences

- Floods are seasonal, so a model in flood in the wet season will often be in window by
  chance. A high in-window share is weak evidence that the model saw the same flood. A low
  one is strong evidence that it did not. The page has to say this.
- Boundaries are FAO's GAUL 2015 level 2, read from FAO's public WFS and kept on the
  project blob (`admin_units.py`). The team's standard boundaries are FieldMaps by pcode,
  which would need EM-DAT's unit names matched to them; EM-DAT's codes are GAUL's, and all
  but 2 of the codes named in 1,841 events are in the layer.
- Place could be borrowed for CERF from the EM-DAT floods that overlap an allocation's
  window. Not done: it would mix the two records.
- `results/` gains the months in which an EM-DAT flood with people affected started, for
  the six framework countries, to mark them on a timeline. Months, not event records: no
  event identifier, day, place or figure is stored.
- The half share and the two widths are judgement calls, fixed here before the full run.
