# Flood model benchmark paper outline

Mirror of the Claude Doc "Flood model benchmark paper outline" (rev 933, 17 Nov 2026). The doc is the working copy; this file is the committed record. Figures are named by the function that draws them in `scripts/page/charts.py` and `scripts/page/impact_eval_section.py`.

An evaluation of Google's GRR 2026 release for use in OCHA/CERF flood anticipatory action, set inside a humanitarian framing. Audience: decision makers at CERF, OCHA and Google.org. Main text short, with a handful of key figures; everything technical in annexes.

## 1. Summary

- The question: can GRR 2026 take over, or add to, the forecast arm of our flood frameworks, and does it serve the humanitarian purpose better than what each framework runs today?
- The answer in three lines: where it differs from the incumbent, where it does not, and what we cannot yet say (forecast skill).
- One table: each framework, the model it runs on, what the evidence suggests.

*Figure status: the summary table is section 6's recommendation table condensed to framework, model it runs on, and verdict. Not drawn separately.*

## 2. Where flood anticipatory action stands today

- OCHA/CERF flood frameworks run on a patchwork of observational and forecast data. GloFAS v4 carries most of the forecast arm; GRR 2023 is used in a few; GeoGloWS has been evaluated.
- National and local gauge data serve the observational arm of triggers and are what each framework evaluated its chosen forecast against.
- One table: framework, country, forecast source, observational source, trigger, lead time.

**Table 1, draft.** Rows from the benchmark page's framework review (section 2 there, `F` in `scripts/page/build.py`); lead times and record lengths still to confirm against each KB page. Rain-only and judgement-only frameworks (Burkina Faso 2025, Yemen 2023, South Sudan 2022) are listed once and sit outside both evaluations.

| Framework | Forecast source (model arm) | Observational source | Trigger | Lead time |
|---|---|---|---|---|
| Nepal 2025 | GloFAS v4, ≥50% over RP5 at Chatara (readiness) | DHM 3-day bulletin (action); DHM danger levels at Chatara 7.0 m and Chisapani 10.5 m for evaluation | model readiness, bulletin action | 7 d readiness, 3 d action |
| Bangladesh 2025 | GloFAS RP5 at Bahadurabad and Baruria (readiness); calibrated on v3.1, runs on v4 | FFWC forecast danger level + 0.85 / 0.5 m at Bahadurabad and Mawa (action); FFWC observed levels for evaluation | model readiness, FFWC action | to confirm |
| Chad 2025 | GloFAS v4 ensemble mean at N'Djamena, 4,542 m³/s | DRE observed level at N'Djamena, evaluation only | model | 10 d action, 14 d readiness |
| Niger 2025 | none | ABN observed level at Niamey, 592 cm mobilisation, 604 cm action | gauge | 0 d |
| Nigeria 2026 | GRR 2023 bucket, 6 of 10 Benue gauges over own 4-yr level (action); GloFAS v4 at Wuroboki (readiness) | FloodScan extent and GRDC flow at 5 stations, evaluation only | model | 12 d readiness |
| Uganda (in development) | GloFAS v4, CHIRPS-GEFS rain, lake altimetry | FloodScan per district, scoring record | mixed, four zones | to confirm (catch windows 30 / 45 / 150 d) |
| Somalia (analysis, no framework yet) | GRR 2023, GloFAS v5 and GeoGloWS vote at SWALIM gauges | FAO SWALIM river levels, 7 of 16 gauges | model consensus | to confirm |
| Burkina Faso 2025, Yemen 2023, South Sudan 2022 | rain (SEAS5, CHIRPS-GEFS) or none | none | rain or judgement | n/a |

## 3. Why GRR 2026, and what an evaluation can and cannot show

- Google released GRR 2026 in November: global, free, with a basin in every CERF country and coverage of ungauged rivers. We evaluate it for potential use in our frameworks.
- These models predict streamflow, not humanitarian impact. Impact is governed by exposure, vulnerability, response and reporting, so a perfect flow model need not line up with it.
- Capturing humanitarian impact is still our target, so we look from that lens as well. Two evaluations follow: hydrological, within our context; humanitarian relevance.
- ECMWF and Google publish their own, more comprehensive hydrological skill analyses. We cite them and do not redo them.
- Scope: reanalysis against reanalysis. We are evaluating the underlying models, and reanalysis is sufficient for that; forecast skill is out of scope (Google's reforecast record is also too short).

*Figure status: none in the main text. The reanalysis-as-proxy check that supports the scope line is held in Annex A.*

## 4. Evaluation 1: hydrological, within our frameworks

- Against the gauges our frameworks were built on (Nepal, Bangladesh, Chad, Niger, Uganda, Somalia): the models' return-period levels and flagged years versus the observed record. Key figure: per-station comparison, GRR 2026 and the incumbent.
- Against the incumbent itself: how different GRR 2026 is from GloFAS v4 by river size, and where they disagree (small rivers, dry channels). Switching changes which years a trigger would have fired in, even where the two look similar on average. Key figure: agreement by river size.
- One sentence only, as future work: public gauge sets (GRDC-Caravan) could widen this, though they hold little in our countries and sit inside both models' training data.

**Figure 2 (held, `charts.fig_gauge`, on the audited basins).** Each framework's own gauge test, scored the same way for GRR 2026 and the model the framework runs on: rank correlation, events caught, false-alarm ratio and CSI per station. Covers Nigeria, Somalia, Nepal, Chad and Bangladesh. Niger has no model to compare; Uganda has no gauge test. Every station shown passed the station audit below (Chatara with a note).

**Figure 3 (held, `impact_eval_section` agreement histogram).** Daily agreement between GRR 2026 and GloFAS v4 at 75,191 matched points, by river size. Small rivers carry a spike at zero correlation (dry channels and mismatched points).

*Figure status: both held. Open: whether Figure 3 should also show the 5-year-level ratio by river size (Annex D) or stay as one panel.*

**Station audit (17 Nov 2026, `scripts/audit_stations.py`, `docs/station-audit-2026-11.md`): are the two models compared on the same reach as the gauge?** For every gauge, the Google sub-basin in use and the GloFAS cell are checked against each other by drainage area (the GloFAS upstream area at the gauge as the reference, every Google outlet within 25 km as a candidate) and drawn on a map with the river network. Verdict per station: ok within 10% of the reference, check within 25%, fail beyond that or when another basin matches clearly better. Before the audit, two of the stations in Figure 2 were on the wrong reach: N'Djamena was the Chari above the Logone confluence (515k km² against the gauge's 603k) and Lokoja the Niger above the Benue confluence (1.73M against 1.99M). Both moved, with Kende, Wuroboki, Ibi and Baro in the Nigeria mapping; Figure 2 and Table 2 are on the corrected basins. After the fix all 33 stations in use pass; Chatara is a check because HydroBASINS and GloFAS disagree on the Koshi's area by 11% while the map shows the same reach. Full maps and the rule in Annex D; ADR 0004.

*Figure status: audit maps held for all 38 rows (`outputs/audit/stations/`). Open: whether the main text carries one example map (N'Djamena) or none.*

## 5. Evaluation 2: relevance to the humanitarian record

- All 61 countries CERF has funded a flood rapid response in: do the years each model flags line up with EM-DAT affected and with CERF allocation years? Key figure: per-country comparison and the pooled table at the 5-year level.
- Read with section 3's caveat: a small, consistent edge for GRR 2026, in sample, on evidence that shows relevance rather than skill.

**Figure 4 (held, `impact_eval_section` dumbbells), two panels.** Per country at the 5-year level, GloFAS v4 to GRR 2026: rank correlation of the country score against EM-DAT people affected (2000 to 2024), and CSI against CERF rapid-response flood years (2006 to 2024).

*Figure status: panels held. The pooled table (59 countries, 5-year level: EM-DAT rank correlation 0.34 against 0.28, CERF CSI 0.24 against 0.20, difference +0.05 with a 90% interval of +0.01 to +0.07) exists as numbers on the benchmark page but is not yet laid out as a table. Open: whether to show 2-, 5- and 10-year levels or the 5-year only.*

## 6. What this means for the frameworks

- Per framework: keep, add, or switch, with the operational factors that weigh as much as skill (data access, latency, support, continuity of thresholds, and trust that Google's access and outputs stay reliable: no unannounced version changes or discontinued products under a live trigger).
- Costs of switching: thresholds and historical validation redone; a mixed portfolio is possible.

**Table 2, draft.** Evaluation 1 is each framework's own gauge test (Figure 2), GRR 2026 against the model the framework runs on (`scripts/page/gauge.py` verdicts). Evaluation 2 is the country's row in Figure 4 at the 5-year level (`outputs/impact_eval/impact_stats.csv`), GRR 2026 against GloFAS v4 for every country, so for Nigeria (runs on GRR 2023) and Somalia (GloFAS v5) it is not against the incumbent. Verdicts are left open.

| Framework | Runs on | Eval 1: gauge test, CSI 2026 v incumbent | Eval 2: EM-DAT rank corr. 2026 v GloFAS v4 | Eval 2: CERF CSI 2026 v GloFAS v4 | Draft verdict |
|---|---|---|---|---|---|
| Nepal 2025 | GloFAS v4 | lower: 0.07 v 0.10 (1 of 9 caught by both, false alarms 5 v 1) | 0.35 v 0.28 | 0.43 v 0.25 | to decide |
| Bangladesh 2025 | GloFAS v4 (v3.1 thresholds) | lower: 0.15 v 0.23 (2 v 3 of 7 caught) | 0.57 v 0.57 | 0.38 v 0.22 | to decide |
| Chad 2025 | GloFAS v4 | higher: 0.67 v 0.43 (4 v 3 of 5 caught) | 0.46 v 0.30 | 0.40 v 0.17 | to decide |
| Niger 2025 | ABN gauge, no model | not applicable | 0.65 v 0.60 | 0.29 v 0.29 | to decide |
| Nigeria 2026 | GRR 2023 bucket | lower at 3 of 4 stations, equal at Lokoja, on the audited basins | 0.46 v 0.45 | 0.33 v 0.60 (4 CERF years) | to decide |
| Uganda (in development) | GloFAS v4 and others | no gauge test (FloodScan record) | 0.50 v 0.34 | 0.25 v 0.33 (1 CERF year) | to decide |
| Somalia (analysis) | GloFAS v5 vote | mixed: higher at 3 of 7 stations, lower at 4 | 0.47 v 0.44 | 0.50 v 0.50 | to decide |

*Table status: draft from held numbers. Operational-factor columns (data access, latency, support, continuity, trust) are not yet filled and have no source but team judgement.*

## 7. Limits and next steps

- Reanalysis not forecast; in sample; gauge-sparse regions; GloFAS v5 not yet compared.
- Next: forecast skill once a GloFAS reforecast is available; v5; independent flood records (CEMS archive, Floodscan) as a third line of evidence.

*Figure status: none planned.*

## Annexes

- A. Methods: station matching, return-period levels, scoring, agreement metrics.
- B. Data: the two stores, the GloFAS mirror, HydroBASINS, EM-DAT, the CERF feed, blob paths.
- C. Per-country tables and figures.
- D. Point audit and model-agreement detail.
- E. Reproducibility: code, commands, run times.

### Annex A figures, held

Reanalysis as a stand-in for the reforecast (`charts.fig_proxy_heatmap`, `charts.fig_proxy_summary`): seasonal-peak rank correlation of GRR 2026 reforecast against reanalysis by station and lead, and the summary against each framework's lead time. Supports the scope line in section 3.

### Annex C figures, held

The per-framework gauge tests behind Figure 2, one per country as each framework scored itself: `charts.fig_som_corr`, `charts.fig_som_pod` (POD and FAR), `charts.fig_npl`, `charts.fig_nga` (rank correlation and F1), `charts.fig_tcd`, `charts.fig_bgd`.

### Annex D figures, held

How far apart the two models' 5-year levels are, by river size (`impact_eval_section` level-ratio histogram; companion to Figure 3).

Station audit maps (`outputs/audit/stations/`, contact sheet `outputs/audit/stations_contact_sheet.png`): one map per station in use with the GloFAS river network, the Google basin polygon, every candidate outlet, the gauge and the incumbent cell; the N'Djamena and Lokoja maps show what the audit catches, Chatara the area-convention case.

The six-framework year ledger from the earlier framing (`charts.fig_paired`, `charts.fig_ledger`): GRR 2026 against the incumbent on each framework's own comparison window, and the year-by-year panel. These use the framework-years convention, not the 61-country scoring, so they do not map one to one onto Figure 4; keep as annex or drop.

## Key figures for the main text (target four or five)

1. Frameworks, their data sources and triggers (table).
2. Per-station comparison at framework gauges.
3. Model agreement by river size.
4. Humanitarian-record comparison per country.
5. Recommendation table per framework.

*Coverage, 17 Nov 2026: 1 draft table in section 2; 2 held (Figure 2, audited basins); 3 held (Figure 3); 4 held as two panels (Figure 4), pooled table not yet drawn; 5 draft table in section 6, operational columns empty. Station audit maps held (section 4 and Annex D). Not yet done: the same check for the 61-country run (per-country point maps, EM-DAT riverine filter, flagged points against the admin units EM-DAT names).*

## Open check

- [ ] Confirm the ECMWF (GloFAS v4 calibration and verification) and Google (Nature 2024 and the 2026 release) skill analyses to cite in section 3.
