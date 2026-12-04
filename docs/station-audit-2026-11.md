# Station audit: is each gauge compared on the same reach in both models?

> **Snapshot of 17 November 2026, superseded.** This note describes the first matching rule (decision 0004) and the script `audit_stations.py`, both replaced. The rule in force is decision 0006; the current audit, with a map per station, is the site's `/stations/` page, built from `results/stations/`.

17 November 2026. Script: `scripts/audit_stations.py`; outputs `outputs/audit/stations_audit.csv`
and one map per station in `outputs/audit/stations/`. Decision: `docs/decisions/0004`.

## Why

Evaluation 1 of the benchmark scores GRR 2026 against the model each framework runs on at the
framework's own gauges. The comparison is only legitimate if the Google sub-basin and the
GloFAS cell sit on the same reach as the gauge. Until this audit the five real-gauge mappings
were marked "needs check" and never checked, and the Nigeria GRDC mapping was the spoke
notebook's hand mapping carried as is.

## The test

For every gauge: a reference point (the gauge's own coordinates; for a virtual Flood Hub gauge
the basin outlet itself), a reference area (the largest GloFAS v4 upstream area within 0.1
degree of the point, from the mirror's cell index), the Google basin in use with its HydroBASINS
upstream area, every Google outlet within 25 km as a candidate, and the recommended basin (the
candidate closest to the reference area in log ratio, ties within 0.05 broken by distance).

Verdict: `ok` when the basin in use is the recommended one and within 10% of the reference;
`check` within 25%, or when the outlet is beyond 25 km with a matching area; `fail` beyond
25%, or when a candidate matches the reference clearly better (a tributary joins between the
outlet and the gauge).

The map shows the GloFAS river network (cells above 300 km², drawn to their downstream cell,
weight by area), the polygon of the basin in use and of the recommended one where they differ,
every candidate outlet, the gauge and the incumbent GloFAS cell.

## What it found, before any fix

38 rows: 10 Nigeria Flood Hub gauges, 7 Somalia SWALIM gauges, Chatara, Chisapani, N'Djamena,
Bahadurabad, Mawa, Niamey (two seasons), Akokoro, and the Nigeria GRDC stations of the gauge
test with the notebook's candidates.

| Station | Basin in use | Reference (GloFAS) | Finding | Fix |
|---|---|---|---|---|
| N'Djamena (Chad 2025) | 1120734190, 515k km², Chari above the Logone confluence | 603k km² at the gauge and at the incumbent cell | fail: the Logone (88k km²) joins between the outlet and the gauge; 2-yr flow 6,236 against 8,766 on the combined reach | basin 1121923540, 604k km², outlet 15 km downstream; `map_stations.py` rule changed; Chad rescore and year ledger rerun |
| Lokoja GRDC (Nigeria gauge test) | 1120908000 / 1120909890, 1.73M km², Niger above the Benue confluence | 1.99M km² at the gauge | fail on the GloFAS reference: the grid puts the combined area at the gauge coordinates. The notebook's author chose the reach above the confluence and the GRDC file carries no catchment area, so this reversal is the audit's finding, to confirm with the spoke owner or the GRDC catalogue | basin 1121997920, 2.07M km²; Nigeria rescore rerun; the notebook's basin kept as a labelled row |
| Wuroboki GRDC | 1121971560 (64k km², 57 km away) and 1120842550 (the framework's Flood Hub gauge, 47 km away) | 103k km² | fail: neither is at the GRDC station | basin 1120845060, 10 km from the station; the trigger gauge kept as a labelled row |
| Ibi GRDC | 1120887720, 233k km², 30 km away | 259k km² | fail | basin 1120893370, 2.4 km away |
| Kende GRDC | 1120750570, 171k km², 17 km upstream | 182k km² | check: a tributary joins below the outlet | basin 1120755270, 0.3 km from the gauge |
| Baro GRDC | 1120870480, 25 km away | 1.63M km² | check: area within 5%, outlet beyond 25 km | basin 1120877700, 4.8 km away |
| Chatara (Nepal 2025) | 4120864110, 48k km², outlet 5 km from the gauge | 54k km² | check: HydroBASINS and GloFAS disagree on the Koshi's area by 11%; same reach on the map | none; shown with the reason |
| Everything else | | | ok: within 2% for Somalia, Bahadurabad, Mawa, Chisapani, Akokoro; Niamey 7% (HydroBASINS larger); the Nigeria Flood Hub gauges have a GloFAS reach of the same area at the outlet | none |

After the fixes every basin in use is `ok` except Chatara (`check`); the remaining `fail` and
`check` rows are the notebook's earlier choices and the Nigeria trigger gauge, kept in
`rescore_nga.MAPPING` as labelled second rows so the page can show both.

## What changed in the results

- Chad: GRR 2026 on the combined reach catches 4 of 5 observed 4-yr years with one false
  alarm (misses 2010, flags 2018), peak correlation 0.73; on the Chari-only basin it was the same
  years and 0.74, so the ranking of annual peaks barely moves with the Logone added. The 2023
  bucket drops from 5 of 5 (0.83) to 4 of 5 (misses 2019, flags 2003; 0.82). GloFAS v4 unchanged
  at 3 of 5 (misses 2019 and 2020, flags 2003 and 2005), 0.69.
- Nigeria, Lokoja: on the audited basin GRR 2026 daily correlation 0.85 (0.80 on the
  notebook's), annual-peak correlation 0.76 (0.77), 3-yr F1 0.74 (0.74); the 2023 bucket 0.68,
  0.62 and 0.74 (0.69, 0.60, 0.59). Kende: GRR 2026 0.72, 0.52, 0.67 against 0.70, 0.52, 0.67.
  Makurdi and Yidere Bode unchanged.

## Limits

- The reference area is the largest GloFAS cell within 0.1 degree of the gauge, so a confluence
  within 11 km downstream of a gauge inflates it; the map is the check for that.
- HydroBASINS and GloFAS are two drainage models and disagree by up to 10% on some rivers, so a
  ratio inside the band does not prove the same reach and one outside it does not prove a
  different one; the band is a convention and the map decides.
- The GRDC file for Nigeria carries no catchment area for these stations (-999), so the GRDC
  catalogue could not serve as a second reference.
- For a virtual Flood Hub gauge there is no independent location: the audit only tests that a
  GloFAS reach of that area exists at the outlet.
- Uganda's Akokoro and Niger's Niamey have no model comparison in evaluation 1 (no gauge test;
  the gauge is the trigger), so their rows only document the mapping.

## Reproduce

    uv run scripts/map_stations.py --cells CACHE.parquet
    uv run scripts/audit_stations.py --hybas-dir DIR... --cells CACHE.parquet
    uv run scripts/rescore_tcd.py --release 2023 && uv run scripts/rescore_tcd.py --release 2026
    uv run scripts/rescore_nga.py --release 2023 && uv run scripts/rescore_nga.py --release 2026
    uv run scripts/year_ledger.py && uv run scripts/page/build.py

`DIR` holds the HydroBASINS level-12 shapefiles (`hybas_<region>_lev12_v1c.shp`, from
hydrosheds.org; Africa and Asia are needed). `CACHE.parquet` caches the mirror's cell index,
which takes two minutes to load.
