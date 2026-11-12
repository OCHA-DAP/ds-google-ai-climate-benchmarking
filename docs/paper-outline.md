# Benchmarking Google's flood model against GloFAS for CERF anticipatory action — outline

Status: outline for discussion, 12 November 2026. Audience: decision makers at CERF, OCHA and
Google.org. Main text short, with a handful of key figures; everything technical in annexes.

## 1. Summary

- The question: for CERF flood frameworks, is Google's model a better, worse or equivalent basis
  for a trigger than GloFAS?
- The answer in three lines: where the two models differ, where they do not, and what we cannot
  yet say (forecast skill).
- One table: each framework, the model it runs on, what the evidence suggests.

## 2. Why this matters

- CERF flood frameworks and what they run on today (country, model, trigger, lead time).
- Google's model is global, free and covers ungauged rivers; the model choice shapes every future
  flood framework and the thresholds already in use.

## 3. What was compared, and what counts as evidence

- Releases compared: Google November 2026 release against the GloFAS version each framework used.
- Three kinds of evidence, in order of how much they prove about the models:
  1. River gauges: the objective test. Flow models are built to predict flow.
  2. Flood records: extent and climate data, a step removed from flow.
  3. Humanitarian impact (EM-DAT, CERF allocations): neither model predicts this, and a perfect
     flow model need not line up with it, since impact depends on exposure, vulnerability and
     reporting. We use it as a check of relevance to CERF's use, not as proof of skill.
- Scope limit: reanalysis against reanalysis. Forecast skill is untested because no GloFAS
  reforecast is held.

## 4. Against observed river flow (framework gauges)

- Results at the stations the frameworks were built on (Nepal, Bangladesh, Nigeria, ...).
- Key figure: per-station skill, both models.
- Wider gauge set: the team holds more gauge data than the framework stations; the objective
  comparison can be extended there. <!-- TODO: name the repo/database; not found in the KB -->

## 5. Against flood records

- What we hold that is independent of both models (CEMS flood archive, Floodscan).
- What is done and what is not; key figure if any.

## 6. Relevance to the humanitarian record (61 CERF flood countries)

- Do the years each model flags line up with EM-DAT and CERF years? Key figure: per-country
  comparison and the pooled table at the 5-year level.
- Read with the caveat from section 3: a small, consistent edge for Google, in sample, on
  evidence that proves relevance rather than skill.

## 7. How different the two models are

- Agreement between the models by river size; where they disagree (small rivers, dry channels).
- Implication: switching models changes which years a trigger would have fired in, even when
  both look similar on average.

## 8. What this means for CERF frameworks

- Per framework: keep, add, or switch, with the operational factors that weigh as much as skill
  (data access, latency, support, continuity of thresholds).
- Costs of switching: thresholds and historical validation redone; a mixed portfolio is possible.

## 9. Limits and next steps

- Reanalysis not forecast; in-sample; gauge-sparse regions; GloFAS v5 not yet compared.
- Next: forecast skill once a reforecast is available; the wider gauge evaluation; v5.

## Annexes

- A. Methods: station matching, return-period levels, scoring, agreement metrics.
- B. Data: the two stores, the GloFAS mirror, HydroBASINS, EM-DAT, the CERF feed, blob paths.
- C. Per-country tables and figures.
- D. Point audit and model-agreement detail.
- E. Reproducibility: code, commands, run times.

## Key figures for the main text (target four or five)

1. Frameworks and their models (table).
2. Gauge skill, both models, per station.
3. Humanitarian-record comparison per country.
4. Model agreement by river size.
5. Recommendation table per framework.
