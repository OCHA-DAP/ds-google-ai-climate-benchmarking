# Re-scoring the frameworks' own evaluations on the November 2026 release, 4–5 Nov 2026

> **Snapshot of 4–5 November 2026.** The numbers below were typed from that week's runs and are not regenerated. Several have since moved: the stations are on audited basins (decision 0006) and Somalia's comparison model follows its adopted design (decision 0007). The current numbers are on the site, built from `results/` (`uv run scripts/site/build.py`, page `/benchmark/`).

Step 2 of the replication plan, five frameworks. The comparison that matters is GRRR November 2026 against the model each framework actually ran on, the incumbent (`scripts/incumbents.py`): the GRRR 2023 bucket (`model_id_8583a5c2_v0`) for Nigeria 2026 and one leg of the Somalia proposal; GloFAS v4 for Chad, Nepal and Bangladesh; GloFAS v5 as the Somalia proposal's other leg; the ABN gauge alone for Niger. Each script runs the same code on every model from its own reanalysis, so every table reads: the number the team published, the incumbent through this code, the 2023 bucket, the 2026 release (`distributed_model_2026_11`). Where the reproduction matches the published number the method is right and the rest is like-for-like. The GloFAS side carries the same reanalysis-as-proxy caveat as the Google side: the Somalia spoke found GloFAS v4 drifting to about 0.9 of its reanalysis by lead 12, and no GloFAS v5 reforecast exists to test. Scripts: `scripts/rescore_{som,npl,nga,tcd,bgd}.py`, loaders `scripts/grrr_releases.py` and `scripts/incumbents.py`; raw results `outputs/rescore_*.csv`.

## Somalia: GRRR reanalysis against the SWALIM gauges

Reproduces the station-skill layer of `ds-aa-som-floods` (notebooks 02 and 06): best-lag Spearman of daily model discharge against the river's reference gauge level (Luuq for the Juba, Belet Weyne for the Shabelle), lags −10 to +30 days, 1998–2023, Gu = Mar–May, Deyr = Oct–Dec; and episode POD and FAR against each gauge's post-2000 Weibull RP3 level with the 14-day recession rule, 2002–2023, at the model's RP3 taken from the release's own return-period table (the baseline used the Flood Hub API thresholds, which the 2023 bucket's `return_periods.zarr` reproduces). The trigger-level F1 of 0.80 is a re-tune of the whole mechanism search and is not re-run here.

### Daily rank correlation against the reference gauge (best lag in days; negative = model lags the river)

| Station | Season | published ρ | 2023 ρ | 2026 ρ | lag pub / 23 / 26 | vs own gauge 23 / 26 | seasonal-peak ρ vs own gauge 23 / 26 |
|---|---|---|---|---|---|---|---|
| Dollow | Gu | 0.85 | 0.87 | 0.89 | 3 / 0 / -2 | 0.86 / 0.87 | 0.78 / 0.82 |
| Dollow | Deyr | 0.60 | 0.59 | 0.90 | -2 / -5 / 1 | 0.58 / 0.89 | 0.75 / 0.34 |
| Luuq | Gu | 0.87 | 0.87 | 0.89 | 0 / 0 / -3 | 0.87 / 0.89 | 0.85 / 0.86 |
| Luuq | Deyr | 0.58 | 0.58 | 0.89 | -5 / -5 / 0 | 0.58 / 0.89 | 0.74 / 0.62 |
| Bardheere | Gu | 0.87 | 0.87 | 0.87 | -1 / 0 / -7 | 0.86 / 0.88 | 0.67 / 0.75 |
| Bardheere | Deyr | 0.50 | 0.50 | 0.87 | -10 / -10 / -3 | 0.49 / 0.86 | 0.56 / 0.72 |
| Bualle | Gu | 0.86 | 0.86 | 0.86 | -1 / -1 / -10 | 0.88 / 0.87 | 0.69 / 0.75 |
| Bualle | Deyr | 0.46 | 0.46 | 0.85 | -10 / -10 / -5 | 0.66 / 0.83 | 0.61 / 0.73 |
| Belet Weyne | Gu | 0.81 | 0.81 | 0.89 | 6 / 6 / -2 | 0.81 / 0.89 | 0.85 / 0.85 |
| Belet Weyne | Deyr | 0.64 | 0.63 | 0.88 | 4 / 4 / 3 | 0.63 / 0.88 | 0.78 / 0.78 |
| Bulo Burti | Gu | 0.79 | 0.78 | 0.88 | 4 / 4 / -4 | 0.79 / 0.90 | 0.85 / 0.89 |
| Bulo Burti | Deyr | 0.62 | 0.62 | 0.87 | 2 / 2 / 1 | 0.55 / 0.82 | 0.70 / 0.66 |
| Jowhar | Gu | 0.78 | 0.78 | 0.87 | 4 / 4 / -6 | 0.78 / 0.84 | 0.36 / 0.28 |
| Jowhar | Deyr | 0.62 | 0.62 | 0.86 | 2 / 2 / -1 | 0.58 / 0.81 | 0.38 / 0.30 |

### Episodes at model RP3 against the gauge's post-2000 RP3 (shipped return periods)

| Station | gauge episodes | model episodes pub / 23 / 26 | POD pub / 23 / 26 | FAR pub / 23 / 26 | RP3 threshold m³/s 23 / 26 |
|---|---|---|---|---|---|
| Dollow | 3 | 5 / 5 / 8 | 1.00 / 1.00 / 1.00 | 0.40 / 0.40 / 0.62 | 534 / 928 |
| Luuq | 9 | 8 / 8 / 11 | 0.44 / 0.44 / 0.56 | 0.50 / 0.50 / 0.55 | 446 / 923 |
| Bardheere | 4 | 7 / 7 / 11 | 0.50 / 0.50 / 1.00 | 0.71 / 0.71 / 0.64 | 422 / 905 |
| Bualle | 7 | 6 / 6 / 9 | 0.43 / 0.43 / 0.71 | 0.50 / 0.50 / 0.44 | 423 / 891 |
| Belet Weyne | 10 | 8 / 8 / 11 | 0.50 / 0.50 / 0.70 | 0.38 / 0.38 / 0.36 | 334 / 507 |
| Bulo Burti | 9 | 8 / 8 / 10 | 0.44 / 0.44 / 0.44 | 0.50 / 0.50 / 0.60 | 343 / 504 |
| Jowhar | 10 | 10 / 10 / 10 | 0.20 / 0.20 / 0.20 | 0.80 / 0.80 / 0.80 | 348 / 501 |

**Reading.** The 2023 column reproduces the published daily ρ to two decimals at 12 of 14 station-seasons (Dollow differs by 0.02 and in lag; its record starts in 2015) and the published episode POD and FAR at all seven gauges. On the 2026 release the daily correlation against the reference gauge rises everywhere, most in Deyr (Juba 0.46–0.59 → 0.86–0.91; Shabelle 0.62–0.64 → 0.87–0.88), and the best lag moves from the model leading the river by 2–6 days in Gu to lagging it by 2–10 days, so the new model tracks the gauge more closely but later. Episode detection at RP3 improves at Bardheere (POD 0.50 → 1.00), Bualle (0.43 → 0.71), Belet Weyne (0.50 → 0.70) and Luuq (0.44 → 0.56) with FAR unchanged or lower, except Dollow where the model fires more often (FAR 0.40 → 0.62). Jowhar stays poor on both (POD 0.20), as it was. The seasonal-peak correlation against each gauge's own record is the one statistic that does not improve uniformly (Dollow Deyr 0.76 → 0.34), on 22 seasons. Bardheere's gauge is right-censored at bank-full and has a magnet value at 9.00 m, so its ranks carry ties.

### The proposal's GloFAS v5 leg through the same code (`--release glofas_v5`)

GloFAS v5 reanalysis per station from the spoke's blob (1999–2023), no shipped return periods so `derived` only. Columns: GloFAS v5 / 2023 bucket / 2026 release.

| Station | Gu ρ (lag) | Deyr ρ (lag) | gauge episodes | POD at RP3 | FAR at RP3 |
|---|---|---|---|---|---|
| dollow | 0.83 (-1) / 0.87 (0) / 0.89 (-2) | 0.87 (5) / 0.59 (-5) / 0.90 (1) | 3 | 0.33 / 1.00 / 1.00 | 0.67 / 0.40 / 0.62 |
| luuq | 0.85 (0) / 0.87 (0) / 0.89 (-3) | 0.85 (3) / 0.58 (-5) / 0.89 (0) | 9 | 0.44 / 0.44 / 0.56 | 0.50 / 0.50 / 0.55 |
| bardheere | 0.83 (-2) / 0.87 (0) / 0.87 (-7) | 0.80 (0) / 0.50 (-10) / 0.87 (-3) | 4 | 0.50 / 0.50 / 1.00 | 0.75 / 0.71 / 0.64 |
| bualle | 0.80 (-7) / 0.86 (-1) / 0.86 (-10) | 0.79 (-2) / 0.46 (-10) / 0.85 (-5) | 7 | 0.29 / 0.43 / 0.71 | 0.67 / 0.50 / 0.44 |
| belet_weyne | 0.78 (-3) / 0.81 (6) / 0.89 (-2) | 0.83 (4) / 0.63 (4) / 0.88 (3) | 10 | 0.60 / 0.50 / 0.70 | 0.14 / 0.38 / 0.36 |
| bulo_burti | 0.75 (-7) / 0.78 (4) / 0.88 (-4) | 0.82 (2) / 0.62 (2) / 0.87 (1) | 9 | 0.44 / 0.44 / 0.44 | 0.43 / 0.50 / 0.60 |
| jowhar | 0.69 (-10) / 0.78 (4) / 0.87 (-6) | 0.81 (0) / 0.62 (2) / 0.86 (-1) | 10 | 0.20 / 0.20 / 0.20 | 0.71 / 0.80 / 0.80 |

**Reading.** Against GloFAS v5, GRRR 2026 tracks every gauge more closely in both seasons (0.85–0.90 against 0.69–0.87) and catches as many or more RP3 episodes at every gauge, clearly more at Dollow, Bardheere, Bualle and Belet Weyne; FAR is lower at Bardheere and Bualle, higher at Belet Weyne and Bulo Burti. Jowhar is poor for all three.

## Nepal: model exceedance events against DHM danger-level crossings

Reproduces book chapter 05 of `ds-aa-npl-flooding`: DHM crossings of the danger level (Chatara 7.0 m, 9 crossings to 2012; Chisapani 10.5 m, 7 crossings to 2015), model days above RP2 or RP5 collapsed with a 7-day gap, matched within ±7 days. GRRR thresholds by the book's convention (quantile 1 − 1/RP of annual maxima over the full reanalysis) and from the release's table; GloFAS v4 at the Copernicus dashboard values, run through the same code.

| Station | RP | Source | convention | published | 2023: matched, false alarms | 2026: matched, false alarms | threshold 23 / 26 |
|---|---|---|---|---|---|---|---|
| Chatara | RP2 | GRRR | quantile_full |  | 1 of 9, 19 | 2 of 9, 27 | 4605 / 5555 |
| Chatara | RP2 | GRRR | shipped |  | 1 of 9, 17 | 2 of 9, 26 | 4626 / 5580 |
| Chatara | RP2 | GloFAS v4 | dashboard |  | 2 of 9, 14 | 2 of 9, 14 | 8113 / 8113 |
| Chatara | RP5 | GRRR | quantile_full |  | 1 of 9, 7 | 1 of 9, 5 | 5334 / 6592 |
| Chatara | RP5 | GRRR | shipped |  | 1 of 9, 7 | 1 of 9, 5 | 5298 / 6616 |
| Chatara | RP5 | GloFAS v4 | dashboard |  | 1 of 9, 1 | 1 of 9, 1 | 10306 / 10306 |
| Chisapani | RP2 | GRRR | quantile_full | 6 of 7 (KB page) | 6 of 7, 26 | 5 of 7, 32 | 5508 / 5094 |
| Chisapani | RP2 | GRRR | shipped |  | 6 of 7, 25 | 5 of 7, 31 | 5521 / 5117 |
| Chisapani | RP2 | GloFAS v4 | dashboard | 5 of 7 (KB page) | 5 of 7, 32 | 5 of 7, 32 | 5664 / 5664 |
| Chisapani | RP5 | GRRR | quantile_full | 4 of 7 (technical note) | 4 of 7, 7 | 2 of 7, 9 | 6399 / 6271 |
| Chisapani | RP5 | GRRR | shipped |  | 3 of 7, 6 | 2 of 7, 7 | 6459 / 6516 |
| Chisapani | RP5 | GloFAS v4 | dashboard |  | 1 of 7, 9 | 1 of 7, 9 | 6797 / 6797 |

**Reading.** The 2023 column gives GRRR 6 of 7 at Chisapani at RP2 and GloFAS 5 of 7, the knowledge-base numbers, and GRRR 4 of 7 at RP5, the technical note's number: the two published figures were the same test at two return periods, not two windows. On the 2026 release Chisapani drops to 5 of 7 at RP2 (6 of 7 with thresholds fitted inside the DHM window) and 2 of 7 at RP5, with false alarms as numerous as before (31–35 model events for 7 real crossings at RP2). Chatara is poor for every model and release (2 of 9 at best). The step 1 result applies: Nepal's peaks are short spikes, and a reanalysis exceedance test says little about what a 7-day forecast would do. Part of the presentation's event list was itself identified from model reanalyses; only the DHM crossings are used here.

## Nigeria: GRRR reanalysis against GRDC observed discharge

Reproduces notebook 08 on the multistate branch of `ds-aa-nga-flooding`: GRDC daily discharge from blob, daily Spearman on overlapping days, wet-season (Jul–Nov) annual maxima with the notebook's completeness filters (≥120 wet-season days, no gap over 14 days in Aug–Oct, ≥15 valid years), empirical 3-yr and 5-yr thresholds on each side, hits, false alarms, misses and F1. The GRDC-to-basin mapping is the audited one (`docs/station-audit-2026-11.md`): Lokoja moved to the basin below the Benue confluence (2.07M km², the GloFAS area at the gauge; the notebook's 1.73M basin was above it), Kende to the outlet 0.3 km from the gauge, Wuroboki to the outlet 10 km from the GRDC station (the framework's Wuroboki Flood Hub gauge is 47 km downstream of it), Ibi to the outlet 2.4 km away; the notebook's choices stay as labelled second rows. Years are limited to 1981–2023, the years both releases cover in full.

| Station | basin | years | daily ρ 23 / 26 | peak ρ published / 23 / 26 | 3-yr hits/FA/misses 23 → 26 | F1 3-yr 23 / 26 | F1 5-yr 23 / 26 | note |
|---|---|---|---|---|---|---|---|---|
| Makurdi | `1120911340` | 16 | 0.85 / 0.94 | 0.43 / 0.34 | 4/2/2 → 3/2/3 | 0.67 / 0.55 | 0.25 / 0.50 |  |
| Umaisha | `1120904190` | – | 0.74 / 0.80 | – / – | – → – | – / – | – / – | excluded: only 8 valid wet-season years |
| Lokoja | `1121997920` | 37 | 0.68 / 0.85 | 0.62 / 0.76 | 10/3/4 → 10/3/4 | 0.74 / 0.74 | 0.62 / 0.75 | audited: below the Benue confluence, 2.07M km2 |
| Lokoja | `1120908000` | 37 | 0.69 / 0.80 | 0.60 / 0.77 | 8/5/6 → 10/3/4 | 0.59 / 0.74 | 0.50 / 0.75 | notebook's choice: above the confluence, 1.73M km2 |
| Kende | `1120755270` | 17 | 0.82 / 0.72 | 0.58 / 0.52 | 5/1/1 → 4/2/2 | 0.83 / 0.67 | 0.75 / 0.75 | audited: outlet 0.3 km from the gauge |
| Kende | `1120750570` | 17 | 0.83 / 0.70 | 0.45 / 0.52 | 4/2/2 → 4/2/2 | 0.67 / 0.67 | 0.75 / 0.75 | notebook's choice: 17 km upstream, 171k km2 |
| Yidere Bode | `1120755820` | 36 | 0.85 / 0.80 | 0.76 (KB page) 0.76 / 0.82 | 10/2/2 → 8/4/4 | 0.83 / 0.67 | 0.62 / 0.62 |  |
| Wuroboki | `1120845060` | – | 0.52 / 0.53 | – / – | – → – | – / – | – / – | excluded: only 8 valid wet-season years; audited: outlet 10 km from the gauge |
| Wuroboki | `1120842550` | – | 0.52 / 0.53 | – / – | – → – | – / – | – / – | excluded: only 8 valid wet-season years; the 2025 trigger gauge, 47 km downstream of the GRDC station |
| Ibi | `1120893370` | – | 0.86 / 0.93 | – / – | – → – | – / – | – / – | excluded: only 9 valid wet-season years; audited: outlet 2.4 km from the gauge |
| Ibi | `1120887720` | – | 0.89 / 0.93 | – / – | – → – | – / – | – / – | excluded: only 9 valid wet-season years; notebook's choice: 30 km away, 233k km2 |
| Baro | `1120877700` | – | 0.51 / 0.61 | – / – | – → – | – / – | – / – | excluded: only 8 valid wet-season years; audited: outlet 4.8 km from the gauge |
| Onitsha | `1120975380` | – | 0.75 / 0.92 | – / – | – → – | – / – | – / – | excluded: only 7 valid wet-season years; not QA'd in the notebook |

**Reading.** Both releases are scored on the years both cover in full, 1981–2023 (the 2023 bucket starts 1 January 1980 and ends 23 December 2023; the 2026 release starts 31 December 1980 and runs to 30 December 2025), so the comparison is paired. The 2023 column gives the published annual-peak Spearman of 0.76 at Yidere Bode. Four of the nine GRDC stations pass the notebook's completeness filters; Wuroboki, Umaisha, Ibi, Baro and Onitsha have 7–9 valid years and are reported for daily correlation only. On the 2026 release the annual-peak correlation rises at Yidere Bode (0.76 → 0.82), Lokoja (0.60 → 0.77) and Kende (0.45 → 0.52) and falls at Makurdi (0.43 → 0.34); daily correlation rises at Makurdi and Lokoja and falls at Kende and Yidere Bode. The 3-yr exceedance agreement improves at Lokoja (F1 0.59 → 0.74), is unchanged at Kende (0.67) and worsens at Yidere Bode (0.83 → 0.67) and Makurdi (0.67 → 0.55). Mixed, on 16–37 years per station; no single direction.

## Chad: model annual peaks at N'Djamena against the DRE observed level

Reproduces `pa-aa-tcd-flooding/exploration/dre_glofas.md` and the 2025 document's annex: annual peak of the DRE observed level at N'Djamena (station TP) and of the model, 2003–2022 with 2006 and 2008 dropped for incomplete observations (18 years); the 4-yr level on each side as the quantile 1 − 1/4 of the annual peaks; years each side flags; Spearman of the peaks; mean days the model peak precedes the observed peak. GloFAS v4 reanalysis from the repo's processed blob is run through the same code. The GRRR basin was first taken as the largest river within 10 km of the GloFAS cell (`hybas_1120734190`, the Chari above the Logone confluence, 515k km²); the station audit of 17 Nov 2026 (`docs/station-audit-2026-11.md`) replaced it with `hybas_1121923540`, the Chari below the confluence (604k km², matching the GloFAS cell's 603k), and the numbers here are from that basin.

| Model | years | observed 4-yr years | model 4-yr years | hits of 5 | false negatives | false positives | peak ρ | days early, mean |
|---|---|---|---|---|---|---|---|---|
| GloFAS v4 reanalysis (published: 3 of 5, FN 2019 2020, FP 2003 2005, 31 d early) | 18 | 2010,2012,2019,2020,2022 | 2003,2005,2010,2012,2022 | 3 | 2019,2020 | 2003,2005 | 0.69 | 31 |
| GRRR, 2023 bucket | 18 | 2010,2012,2019,2020,2022 | 2003,2010,2012,2020,2022 | 4 | 2019 | 2003 | 0.82 | 20 |
| GRRR, November 2026 release | 18 | 2010,2012,2019,2020,2022 | 2012,2018,2019,2020,2022 | 4 | 2010 | 2018 | 0.73 | 30 |

**Reading.** The framework runs on GloFAS v4, and GloFAS through this code gives the document's numbers exactly. Against it, the November 2026 release flags 4 of 5 (catches 2019 and 2020, misses 2010, adds 2018), peak ρ 0.74 against 0.69, and the same 31-day lead on the observed peak: better than the incumbent on years flagged, level on timing. The 2023 bucket was better still, the same five years as the gauge with no miss and no false alarm, ρ 0.83, 20 days early. Eighteen years and five flood years.

## Bangladesh: GRRR reanalysis events against FFWC severe floods at Bahadurabad

Observed events from the FFWC record on the shared drive: water level at or above the danger level (19.5 m) plus 0.85 m for three consecutive days, as the framework defines a severe flood; seven events, 1988, 2012, 2016, 2017, 2019 and two in 2020 (the 1987–2019 file holds only days above the danger level, which is enough for this definition but not for annual peaks). Model events above RP5, collapsed with a 7-day gap, matched within ±7 days, 1987–2020. No published detection figure for this station is on the KB page. The incumbent is GloFAS v4 at Bahadurabad (the framework was calibrated on v3.1 and runs on v4), from the spoke's station-extracted yearly files on the shared drive (1979–2022), scored the same way at the quantile 1 − 1/5 of its own annual maxima. Basin `hybas_4121501030`, 514k km² against the GloFAS cell's 513k, confirmed by the station audit of 17 Nov 2026.

| Release | RP5 convention | threshold m³/s | observed events | model events | matched | misses | false alarms |
|---|---|---|---|---|---|---|---|
| 2023 | shipped | 57,063 | 7 | 10 | 3 | 4 | 6 |
| 2023 | quantile_full | 57,295 | 7 | 9 | 3 | 4 | 5 |
| 2026 | shipped | 80,205 | 7 | 11 | 3 | 4 | 8 |
| 2026 | quantile_full | 82,242 | 7 | 8 | 2 | 5 | 6 |
| GloFAS v4 (ran on) | quantile_full | 97,393 | 7 | 9 | 3 | 4 | 6 |

**Reading.** GloFAS v4, which the framework runs on, matches 3 of 7 with 6 false alarms; the 2023 bucket the same 3 with 5 or 6; the 2026 release 3 of 7 with 8 false alarms at the shipped RP5, or 2 of 7 with 6 at the quantile. Nothing separates the three at this station. 1988 and 2012 go unmatched by all; the miss set for GRRR is 1988, 2016, 2017 and one of the 2020 pair. A reanalysis above RP5 is a crude stand-in for the framework's readiness trigger (≥50% of the GloFAS ensemble above RP5 at up to 15 days), so this is a station-skill reading, not a trigger one.

### The gauge answer

`scripts/page/gauge.py` reduces each framework's own test above to the impact side's four numbers, GRRR 2026 against the incumbent per trigger station, and writes `outputs/rescore_gauge_2x2.csv`: rank correlation with the observed record where the test reports one, observed events caught of N, false alarms (model events matching no observed event) and the critical success index. Both models of a pair are on one threshold convention: each at the quantile of its own reanalysis where the incumbent has no published level (Somalia, Bangladesh, Chad, Nigeria), each at its provider's published level in Nepal (the Copernicus dashboard value the framework uses; the release's table), at the 2025 trigger's RP5 at Chatara. The tables above also show GRRR at its shipped levels, which sit lower and fire more often: in Somalia they catch one more episode at 4 of 7 gauges (Luuq, Bardheere, Bualle, Belet Weyne) and in Bangladesh one more flood (3 of 7 instead of 2), with more false alarms in both. No pooled row, because episodes, crossings, severe floods and peak years are different units. Point results, no intervals. 9 Nov 2026:

| Framework | station | test | ρ, 2026 vs incumbent | caught of N, 2026 vs incumbent | false alarms, 2026 vs incumbent | CSI, 2026 vs incumbent |
|---|---|---|---|---|---|---|
| Nigeria 2026 | Makurdi | 3-yr peak years at each GRDC station | 0.34 vs 0.43 | 3 vs 4 of 6 | 2 vs 2 | 0.38 vs 0.50 |
| Nigeria 2026 | Lokoja | 3-yr peak years at each GRDC station | 0.77 vs 0.60 | 10 vs 8 of 14 | 3 vs 5 | 0.59 vs 0.42 |
| Nigeria 2026 | Kende | 3-yr peak years at each GRDC station | 0.52 vs 0.45 | 4 vs 4 of 6 | 2 vs 2 | 0.50 vs 0.50 |
| Nigeria 2026 | Yidere Bode | 3-yr peak years at each GRDC station | 0.82 vs 0.76 | 8 vs 10 of 12 | 4 vs 2 | 0.50 vs 0.71 |
| Somalia | Dollow | RP3 episodes at each SWALIM gauge, 2002–2023 | 0.90 vs 0.85 | 3 vs 1 of 3 | 0 vs 2 | 1.00 vs 0.20 |
| Somalia | Luuq | RP3 episodes at each SWALIM gauge, 2002–2023 | 0.89 vs 0.85 | 4 vs 4 of 9 | 5 vs 4 | 0.29 vs 0.31 |
| Somalia | Bardheere | RP3 episodes at each SWALIM gauge, 2002–2023 | 0.87 vs 0.82 | 3 vs 2 of 4 | 6 vs 6 | 0.30 vs 0.20 |
| Somalia | Bualle | RP3 episodes at each SWALIM gauge, 2002–2023 | 0.86 vs 0.79 | 4 vs 2 of 7 | 3 vs 4 | 0.40 vs 0.18 |
| Somalia | Belet Weyne | RP3 episodes at each SWALIM gauge, 2002–2023 | 0.88 vs 0.80 | 6 vs 6 of 10 | 3 vs 1 | 0.46 vs 0.55 |
| Somalia | Bulo Burti | RP3 episodes at each SWALIM gauge, 2002–2023 | 0.88 vs 0.78 | 4 vs 4 of 9 | 5 vs 3 | 0.29 vs 0.33 |
| Somalia | Jowhar | RP3 episodes at each SWALIM gauge, 2002–2023 | 0.87 vs 0.75 | 2 vs 2 of 10 | 7 vs 5 | 0.12 vs 0.13 |
| Nepal 2025 (Chatara) | Chatara | DHM danger-level crossings, model at RP5 | not in this test | 1 vs 1 of 9 | 5 vs 1 | 0.07 vs 0.10 |
| Chad 2025 | N'Djamena | 4-yr peak years at N'Djamena, 2003–2022 | 0.74 vs 0.69 | 4 vs 3 of 5 | 1 vs 2 | 0.67 vs 0.43 |
| Bangladesh 2025 (Bahadurabad) | Bahadurabad | FFWC severe floods, model at RP5 | not in this test | 2 vs 3 of 7 | 6 vs 6 | 0.15 vs 0.23 |
| Niger 2025 | Niamey | trigger is the gauge itself | – | – | – | – |

Verdict on CSI per framework, 'mixed by station' where a framework's stations disagree: Nigeria mixed (higher at 1 of 4 stations, lower at 2), Somalia mixed (higher at 3 of 7, lower at 4), Nepal lower, Chad higher, Bangladesh lower. Wherever the test reports a correlation the 2026 model tracks the observed record more closely (11 of 12 stations; Makurdi is the exception), but once false alarms count there is no consistent gain. The working page shows this as the first figure of its answer section, beside the impact 2x2.

## Year by year

`scripts/year_ledger.py` builds the table the frameworks use themselves: per framework and year, the framework's published backtest; the model it ran on (the incumbent, scored from its own reanalysis); then, on one rule, whether the incumbent, the 2023 bucket, the 2026 release and the observed record each reach the empirical Weibull level at the framework's return period fitted on the same baseline years (1998–2023, cut to the observed record's coverage); EM-DAT people affected by floods; and CERF flood allocations from the OneGMS mirror in the team database (read through the Databricks SSH tunnel; the figure shows rapid response and anticipatory combined, the CSV keeps them apart). Each column's flags over the baseline and the implied return period are written to `outputs/year_ledger_rates.csv` and printed in the figure headers, so the columns are comparable; the rates file also carries each framework's trigger source line, shown under the panel title. On the incumbent column: Nigeria 6 of 26 (same six years on all three models); Somalia GloFAS v5 9 of 22 against GRRR 2026 7 and the gauges 10; Chad GloFAS v4 5 of 20 against 5 and the gauge's 4; Nepal 4 of 22 all round on the drive's updated DHM file (Chatara to 2019; the book and the rescore above use the earlier file, to 2012, to reproduce the published numbers); Bangladesh 5 of 26 against 5. The incumbent GloFAS series are the spokes' copies extended to mid-2026 from the Copernicus Early Warning Data Store at the same cells and versions (`scripts/fetch_glofas_recent.py`), so the ran-on column runs to 2025 wherever the framework runs on GloFAS; EWDS stamps each daily mean at the end of its 24-hour window; the spoke copies differ (Chad, Nepal and Somalia at the start of the day, Bangladesh at the end), so the fetched days are shifted per spoke to join. Checked on overlap years the spokes already hold (`outputs/glofas_recent/verify/`): once shifted, the EWDS cell equals the spoke copy to the decimal at N'Djamena (2024) and Belet Weyne (2023); at Chatara and Bahadurabad the gauge coordinates pointed at neighbouring cells, and the cells that reproduce the spoke series (26.825 N 87.125 E; 25.175 N 89.675 E, where the 2022 peak matches exactly and the rest within GRIB packing of the spoke's larger box) are the ones fetched. The flags did not change at either station. The GRRR 2023 bucket ends in December 2023 and stays blank after it. Under each panel, four rows per flag column against two impact measures that are independent of the models: EM-DAT people affected in events whose location text mentions the monitored basin (1998 on; whole-event totals, matched on the words in `BASIN_WORDS`), and CERF rapid-response flood US$ (2006 on). Years with a CERF anticipatory allocation are dropped from every statistic for that framework: the allocation is the framework firing, so keeping them would score the backtest and the incumbent against themselves, and rapid response under-reads in those years. Rows: Spearman of the 0/1 flag against the amount with a bootstrap 90% interval (shown as a half-width; columns closer than that are not distinguishable), then hits / misses / false alarms against the impact years, defined as the years whose amount reaches the empirical Weibull level at the framework's return period on the same baseline. Each panel carries a taint line saying which columns share a source with the trigger and whether impact data went into the design (from the framework review). Years with no record in a source count as zero within the years it covers (`outputs/year_ledger_impact_corr.csv`). Output: `outputs/year_ledger.csv`; figure on the working page.

### The paired answer

`outputs/year_ledger_paired.csv`: per framework and impact measure, the 2x2 of GRRR 2026 against the incumbent over the framework-years of the comparison window (baseline years both models of the key pair cover, minus the framework's own anticipatory years): impact years caught, false alarms (years flagged that were not impact years) and the critical success index, hits / (hits + misses + false alarms), each as a difference with a bootstrap 90% interval over the window years; the pooled row sums the same resamples across frameworks, so its N is framework-years. 9 Nov 2026:

| Measure | framework-years | impact years caught, 2026 vs incumbent | false alarms, 2026 vs incumbent | CSI, 2026 vs incumbent | per framework |
|---|---|---|---|---|---|
| EM-DAT basin, people affected | 140 | 15 vs 17 of 29, -2 [-7, +3] | 15 vs 18, -3 [-10, +5] | 0.34 vs 0.36, -0.02 [-0.14, +0.10] | NGA 3 v 3 of 6, FA 3 v 3; SOM 3 v 3 of 4, FA 3 v 5; NPL 2 v 2 of 4, FA 2 v 2; TCD 3 v 3 of 5, FA 2 v 2; BGD 2 v 3 of 5, FA 2 v 1; NER 2 v 3 of 5, FA 3 v 5 |
| CERF rapid response, US$ | 101 | 8 vs 12 of 16, -4 [-7, -1] | 14 vs 14, +0 [-7, +6] | 0.27 vs 0.40, -0.13 [-0.25, -0.01] | NGA 3 v 3 of 3, FA 1 v 1; SOM 2 v 3 of 3, FA 4 v 4; NPL 0 v 1 of 2, FA 2 v 3; TCD 2 v 2 of 2, FA 3 v 1; BGD 0 v 1 of 3, FA 1 v 1; NER 1 v 2 of 3, FA 3 v 4 |

On EM-DAT the fewer impact years caught are offset by fewer false alarms and the two models are level on CSI. On CERF the gap stays with equal false alarms, and the CSI interval only just excludes zero; CERF rapid response is also the record the incumbents' own forecasts helped shape (the people allocating were watching GloFAS or Flood Hub), and three of the six rows sit on unconfirmed basins. The defensible statement is non-inferiority on the gauge tests and no evidence of superiority on the humanitarian record; a difference smaller than about one flood in five cannot be resolved on these records. The working page carries this as its top section with a per-framework scorecard.

## What this says so far

- The published station-skill numbers are reproducible from the public buckets and the team's gauge records, which is the precondition for any benchmark claim.
- Against the models the frameworks actually run on, on each framework's own gauge test: GRRR 2026 tracks the observed record more closely at 11 of 12 stations with a correlation, and catches as many or more events at every Somali gauge and at N'Djamena (4 of 5 against GloFAS v4's 3). Once false alarms count, the critical success index is higher only in Chad; lower at Chatara and Bahadurabad (same events caught, more false alarms, or one fewer caught); mixed by station in Somalia (higher at 3 of 7) and Nigeria (higher at 1 of 4). Against the 2023 bucket, the only incumbent that is Google's own, Nigeria is mixed, Somalia better in Deyr with a later signal, Chad worse (the 2023 bucket had 5 of 5).
- None of this is a trigger-outcome result. Those need the frameworks' own thresholds refitted on the release (the magnitudes differ) and, for the forecast side, the ten-season reforecast rather than the reanalysis.

Still to do in step 2: Uganda (the impact backtest is a pipeline with zones and catch windows; adding a GRRR leg means running it through that pipeline), the Niger new question, Nigeria 2025's GloFAS leg at Wuroboki, and Chad's FloodScan province check; the five real-gauge basin mappings remain to be confirmed first.
