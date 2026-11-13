# Evaluating Google's GRR 2026 release for CERF flood anticipatory action — paper outline

Status: outline for discussion, 13 November 2026. An evaluation of GRR 2026 set inside a
humanitarian framing. Audience: decision makers at CERF, OCHA and Google.org. Main text short,
with a handful of key figures; everything technical in annexes.

## 1. Summary

- The question: can GRR 2026 take over, or add to, the forecast arm of our flood frameworks, and
  does it serve the humanitarian purpose better than what each framework runs today?
- The answer in three lines: where it differs from the incumbent, where it does not, and what we
  cannot yet say (forecast skill).
- One table: each framework, the model it runs on, what the evidence suggests.

## 2. Where flood anticipatory action stands today

- OCHA/CERF flood frameworks run on a patchwork of observational and forecast data. GloFAS v4
  carries most of the forecast arm; GRR 2023 is used in a few; GeoGloWS has been evaluated.
- National and local gauge data serve the observational arm of triggers and are what each
  framework evaluated its chosen forecast against.
- One table: framework, country, forecast source, observational source, trigger, lead time.

## 3. Why GRR 2026, and what an evaluation can and cannot show

- Google released GRR 2026 in November: global, free, with a basin in every CERF country and
  coverage of ungauged rivers. We evaluate it for potential use in our frameworks.
- These models predict streamflow, not humanitarian impact. Impact is governed by exposure,
  vulnerability, response and reporting, so a perfect flow model need not line up with it.
- Capturing humanitarian impact is still our target, so we look from that lens as well. Two
  evaluations follow: hydrological, within our context; humanitarian relevance.
- ECMWF and Google publish their own, more comprehensive hydrological skill analyses. We cite
  them and do not redo them.
- Scope: reanalysis against reanalysis. Forecast skill is untested because no GloFAS reforecast
  is held.

## 4. Evaluation 1: hydrological, within our frameworks

- Against the gauges our frameworks were built on (Nepal, Bangladesh, Chad, Niger, Uganda,
  Somalia): the models' return-period levels and flagged years versus the observed record.
  Key figure: per-station comparison, GRR 2026 and the incumbent.
- Against the incumbent itself: how different GRR 2026 is from GloFAS v4 by river size, and
  where they disagree (small rivers, dry channels). Switching changes which years a trigger
  would have fired in, even where the two look similar on average. Key figure: agreement by
  river size.
- Public gauge sets (GRDC-Caravan) could widen this, but they hold almost nothing in our
  countries and sit inside both models' training data; noted, not done.

## 5. Evaluation 2: relevance to the humanitarian record

- All 61 countries CERF has funded a flood rapid response in: do the years each model flags
  line up with EM-DAT affected and with CERF allocation years? Key figure: per-country
  comparison and the pooled table at the 5-year level.
- Read with section 3's caveat: a small, consistent edge for GRR 2026, in sample, on evidence
  that shows relevance rather than skill.

## 6. What this means for the frameworks

- Per framework: keep, add, or switch, with the operational factors that weigh as much as skill
  (data access, latency, support, continuity of thresholds).
- Costs of switching: thresholds and historical validation redone; a mixed portfolio is possible.

## 7. Limits and next steps

- Reanalysis not forecast; in sample; gauge-sparse regions; GloFAS v5 not yet compared.
- Next: forecast skill once a GloFAS reforecast is available; v5; independent flood records
  (CEMS archive, Floodscan) as a third line of evidence.

## Annexes

- A. Methods: station matching, return-period levels, scoring, agreement metrics.
- B. Data: the two stores, the GloFAS mirror, HydroBASINS, EM-DAT, the CERF feed, blob paths.
- C. Per-country tables and figures.
- D. Point audit and model-agreement detail.
- E. Reproducibility: code, commands, run times.

## Key figures for the main text (target four or five)

1. Frameworks, their data sources and triggers (table).
2. Per-station comparison at framework gauges.
3. Model agreement by river size.
4. Humanitarian-record comparison per country.
5. Recommendation table per framework.

## Open check

- [ ] Confirm the ECMWF (GloFAS v4 calibration and verification) and Google (Nature 2024 and
  the 2026 release) skill analyses to cite in section 3.
