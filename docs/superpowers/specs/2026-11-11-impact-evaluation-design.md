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
  (team blob mirror, `ocha_stratus.emdat`; about a tenth of flood events carry no affected
  count, so a year whose only events lack it sums to zero like a year with no flood, and the
  event count is kept beside the total to tell them apart); CERF rapid-response flood US$ per country-year,
  2006 on, from the feed. EM-DAT is impact; a CERF allocation is a response decision that
  also depends on appeals and attention. They are reported separately and never summed.

## Points

The unit the impact record supports is the country-year, so each model is reduced to one
number per country and year from a set of river points.

1. Google's points are the sub-basin outlets in the country with predictions (about
   297,000 across the 61 countries; outlets are joined to countries by Natural Earth
   admin-0, as in `check_grrr_coverage.py`).
2. Each outlet is matched to the GloFAS land cell within 10 km whose upstream area is
   closest, in log ratio, to the sub-basin's HydroBASINS `UP_AREA` (ties by distance).
   Amended 11 November 2026: the first rule, the largest cell within 10 km as
   `map_stations.py` does for gauges, pulled 18,637 outlets on rivers of 1,000 km² and more
   onto a bigger neighbouring river and then dropped them as mismatched; a gauge sits on
   the big river, a sub-basin outlet has a known area, so the area is the better key. The
   change kept 75,191 points instead of 68,913. Under this rule a kept pair's area ratio
   near 1 is what the selection produces, not evidence that the pair is the same river;
   the independent match diagnostic is the share of kept points on rivers over 5,000 km²
   whose daily Spearman is under 0.3 (`agreement_summary.csv`, reported, never filtered on).
3. The pair is kept when the GloFAS cell's upstream area is at least 1,000 km² (the river
   network the mirror page shows) and the two models' drainage areas agree within a factor
   of two. Google's drainage area is `UP_AREA` from the HydroBASINS level-12 attribute
   table (the `subhybas_` id is the HydroBASINS id); the outlet file carries none, and the
   team blob held HydroBASINS only at levels 3 and 4, so level 12 is built once from the
   HydroSHEDS zips and published at `global/hydrobasins/v1c/processed/lev12_attributes.parquet`.
   When several outlets land on one cell, the one whose area agrees best keeps it and the
   rest are dropped as `cell_taken`, so a kept point is one river cell in both models. The
   drop count and reason are reported per country, because a mismatched pair poisons every
   statistic below and would do so silently. First run over the 61 countries: 296,925
   outlets, 75,191 kept, 207,473 under 1,000 km², 9,547 cell taken, 4,714 area mismatch.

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

- Both stores are chunked for exactly this access and are read from the laptop; no
  Databricks job. Measured on 11 November 2026, one thread: a Google 128-basin chunk
  (8.4 MB raw, the whole time axis) reads in 0.86 s from the public bucket; a GloFAS
  64-cell inner chunk in 0.27 s and a whole 4,096-cell shard in 1.8 s from the blob mirror.
  The 61 countries' 296,925 basins with predictions sit in 4,532 Google chunks (38 GB raw,
  about an hour single-threaded, a quarter of that with eight readers); their matched
  GloFAS cells at 1,000 km² and above (233,780 before the area check) sit in 854 of the
  store's 1,520 shard rows, so the GloFAS side is 8,540 whole-shard reads or 236,010
  inner-chunk reads, one to two hours with a handful of concurrent readers. Egress is
  within Azure's free monthly allowance and the Google bucket is public.
- The run is resumable by construction: one parquet per country written to the `global`
  container as each country finishes, and a rerun skips the countries whose file exists.
  A laptop that sleeps loses one country, not the run.
- Only reductions are kept: per point and year the annual maximum of each model, and per
  point the agreement statistics. The daily series are not copied out, because both stores
  already serve any point's history in under a second; that is what the mirror is for, and
  an upload from the laptop runs at 0.8 MB/s.
- A two-country dry run (Nepal and Somalia, where the framework stations give a check)
  ran first, 11 November 2026: 327 and 886 kept points in 33 and 53 seconds. Checks: the
  one-day stamp shift maximises the daily Spearman at Nepal's largest rivers (0.955, falling
  either side); at Chatara the mirror's Weibull levels at 2 and 5 years are 7,855 and
  9,837 m³/s against the Copernicus dashboard's 8,113 and 10,306 (different estimator and
  period), and Google's 5,591 against the earlier rescore's 5,555.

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
