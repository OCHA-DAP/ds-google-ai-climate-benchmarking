---
status: proposed
date: 2026-11-11
---

# Google 2026 vs GloFAS v4 against the humanitarian impact record, every CERF rapid-response flood country

Step 3 of the plan agreed on 4 November 2026, widened from the five framework countries to
every country CERF has funded a rapid-response flood in, and extended with a model-to-model
agreement analysis. Proposed; the team has not settled the protocol questions in the
stock-take, so every rule below is a parameter with a stated default.

## Question

Across the countries where CERF has actually paid for flood response, does either model's
history of extreme years line up with the years people were affected and the years CERF
paid, and do the two models agree with each other on which years and which rivers were
extreme?

## Scope

- **Countries:** the 61 with at least one CERF rapid-response application of emergency type
  Flood, 2006 to 2026 (176 applications, US$738M), from the public OneGMS feed
  (`cerfgms-webapi.unocha.org/v1/application/All.json`, keyed on `applicationCode`). Storm
  and "multiple emergencies" applications are not counted as floods.
- **Models:** Google `distributed_model_2026_11` reanalysis (daily, every HydroBasins
  sub-basin) and the GloFAS v4 consolidated reanalysis from the team mirror
  (`global/glofas/v4/reanalysis/q.zarr`, every land cell). Reanalysis against reanalysis
  only: no GloFAS reforecast is held, and Google's per-lead proxy check has only run at the
  framework stations. The reforecast question is a follow-on.
- **Years:** 1981 to 2024, the period both reanalyses cover. 2025 is not scored: Google has
  it and the mirror does not, and a one-sided year would read as disagreement.
- **Impact record:** EM-DAT flood events, total affected per country-year, 2000 to 2024
  (team blob mirror, `ocha_stratus.emdat`); CERF rapid-response flood US$ per country-year,
  2006 on, from the feed. EM-DAT is impact; a CERF allocation is a response decision that
  also depends on appeals and attention. They are reported separately and never summed.

## Points

The unit the impact record supports is the country-year, so each model is reduced to one
number per country and year from a set of river points.

1. Google's points are the sub-basin outlets in the country with predictions (about
   297,000 across the 61 countries; outlets are joined to countries by Natural Earth
   admin-0, as in `check_grrr_coverage.py`).
2. Each outlet is matched to the GloFAS cell with the largest upstream area within 10 km
   (the rule `map_stations.py` uses for gauges).
3. The pair is kept when the GloFAS cell's upstream area is at least 1,000 km² (the river
   network the mirror page shows) and the two models' drainage areas agree within a factor
   of two. Google's drainage area is `UP_AREA` from the HydroBASINS level-12 attribute
   table (the `subhybas_` id is the HydroBASINS id); the outlet file carries none. The drop
   count and reason are reported per country, because a mismatched pair poisons every
   statistic below and would do so silently.

The threshold, the search radius and the area tolerance are parameters.

## Scoring

Same code path for both models, with no shipped thresholds on one side:

- Per point and model, the Weibull level at return periods 2, 5 and 10 years from the
  annual maxima over 1981 to 2024 (`grrr_releases.weibull_threshold`). A point-year is
  flagged when its annual maximum reaches the level.
- Country-year score per model and return period: the share of kept points flagged. This
  is a national flood-extent index; alternatives the team may prefer (the maximum return
  period reached at any point, a population-weighted share) are the same table with a
  different reducer and will be kept behind a parameter.
- Against impact, per country and pooled: Spearman of the score against EM-DAT affected
  (2000 to 2024); the 2x2 of score above a cut against "any CERF rapid-response flood
  allocation that year" (2006 to 2024), with phi, POD and false-alarm rate and bootstrap
  intervals, reusing `year_ledger.impact_stats` and `_paired_row`; the top-five EM-DAT
  years per country and which model flagged them.
- Time stamps: GloFAS stamps the end of the 24-hour window, Google the start, so GloFAS
  stamp T+1 is paired with Google day T before any daily statistic. Annual maxima do not
  depend on this; daily correlations do.

## Agreement between the models

Per kept point over 1981 to 2024: daily Spearman after the stamp shift, annual-maximum
Spearman, exceedance-year concordance at each return period (Cohen's kappa and the
both-flag, Google-only, GloFAS-only counts), and the ratio of the two models' levels at
each return period. Summarised by country and by upstream-area class (1,000 to 5,000,
5,000 to 50,000, over 50,000 km²), since agreement is expected to fall on smaller rivers.

## Compute and data flow

- The Google reanalysis is read in its 128-basin chunks (about 2,300 chunks for the point
  set, about 20 GB from the public bucket), keeping only the kept basins; GloFAS from the
  mirror by whole shards for the matched cells (a few GB). Both are too large for a laptop
  pull and run as a Databricks single-node job on the pattern of the mirror loader, writing
  the per-point annual maxima and daily statistics to the `global` container as parquet.
  Scoring and figures run anywhere from those parquets.
- A two-country dry run (Nepal and Somalia, where the framework stations give a check)
  runs locally first.

## Outputs

`outputs/impact_eval/`: `countries.csv` (the 61, applications and US$), `points.parquet`
(every outlet, its GloFAS cell, both areas, kept or dropped and why), `point_year.parquet`
(annual maxima and flags per point, model and year), `country_year.csv` (scores, EM-DAT
affected, CERF US$), `impact_stats.csv`, `agreement_points.parquet`,
`agreement_summary.csv`, and a section on the working page drawn from them.

## Open questions for the team

1. Score unit: country-year as here, or EM-DAT events with a matching window (the
   stock-take's open question on event matching)?
2. The reducer: share of points over the level, or maximum return period reached?
3. Whether CERF allocation years belong in the headline or only as context.
