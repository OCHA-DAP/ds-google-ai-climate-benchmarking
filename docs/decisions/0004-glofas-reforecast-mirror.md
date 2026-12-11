---
status: proposed
date: 2026-12-10
---

# 0004. Mirror the GloFAS reforecast: v5, cells at or above 250 km², leads 1 to 15

## Context and problem statement

The team holds no global GloFAS reforecast. What exists is per country: a Somalia box at
leads 8 to 12 (v4.2, `ds-aa-som-floods`) and a Nigeria country download still in review
(`ds-aa-nga-flooding#35`). So the benchmark can only compare reanalysis with reanalysis outside
those two, while the frameworks trigger on the forecast, and forecast skill by lead time is the
thing left untested. [ADR 0003](0003-glofas-v4-mirror.md) mirrored the v4 reanalysis; this record
proposes the reforecast mirror that sits beside it. Four things need a team decision before
anything is downloaded: which GloFAS version, which cells to keep, which lead times to download,
and where the pipeline code lives.

The source changed while this was being written. On 9 December 2026 the EWDS dataset
`cems-glofas-reforecast` was restructured (checked through the public catalogue API on
10 December 2026):

- It now offers `version_5_0` and `version_4_0` only. Versions 2.2 and 3.1 are gone from the
  request form, and so is the old v4 set (about 3,500 issue dates, 2003 to 2023) that the
  sizing of 13 November 2026 was based on. The request keys changed with it, so the existing
  Somalia and Nigeria downloaders, written for the old form, need checking.
- Reforecasts are now organised by **reference date**: the real-time forecast date they were
  produced with. Each reference date carries the reforecasts for the same calendar day in the
  previous 20 years. Reference dates fall on the 1st, 5th, 9th, 13th, 17th, 21st, 25th and 29th
  of each month. Every reforecast has 11 members and 46 daily leads.
- **v5:** 126 reference dates (13 August 2025 to 5 December 2026), 2,520 reforecast runs,
  covering 2005 to 2025.
- **v4:** 73 reference dates (21 November 2024 to 25 August 2025), 1,460 runs, covering 2004 to
  2024. A notice dated 10 December 2026 says the v4 runs for reference dates from 29 August
  2025 to 5 December 2026 are still being archived and will appear progressively.

ECMWF's v5 pre-operational page gives the operational switch as "Q4 2026, about one month after
the release on stage"; stage release was 12 November 2026. v4.3 keeps running in parallel for a
period after the switch.

## Considered options

Version:

- v4 only
- v5 only
- Both

Cells kept in the store:

- Every land cell (6,221,926), as the reanalysis mirror does
- Upstream area at or above 250 km² (1,456,656 cells)
- At or above 500 km² (1,047,616 cells)
- At or above 1,000 km² (744,105 cells)

The cell counts are from the v4 upstream-area map. v5 ships its own static files, and its
counts have not been measured.

Lead times downloaded:

- Leads 1 to 15
- All 46 leads

Home of the pipeline code:

- This repository
- `ds-raster-pipelines`
- Its own repository, as the other mirrors have

## Decision

Proposed, for the team to confirm or change:

- **Version: v5 first.** The frameworks will trigger on v5 once it is operational, so v5 is the
  forecast whose skill matters. v4 is added only if a comparison across versions is wanted.
- **Cells: upstream area at or above 250 km².** This is ECMWF's own floor for fixed reporting
  points since v4.3 (it was 1,000 km² before). A store cut at 250 km² can be filtered to 500 or
  1,000 km² at read time for nothing; going the other way needs the raw files or a new
  download. Cells keep the numbering of the reanalysis index of the same version
  (`cells.parquet`), so one cell id addresses both stores. For v5 that index does not exist
  yet; it comes with the v5 reanalysis mirror.
- **Leads: 1 to 15.** This is the horizon ECMWF uses for its own medium-range skill scores, and
  it covers the Somalia readiness window (leads 7 to 12). Whether it covers every other
  framework's lead time has not been checked and should be before this is accepted. This is the decision that is hardest to undo, because leads not downloaded mean
  a second pass through the EWDS queue.
- **Members: all 11.** They do not change the request cost.
- **Raw files: keep the netCDF as served, in the Archive tier.** They are the only protection
  against a mistake in our extraction; without them a rebuild is weeks of queue.
- **Home: its own repository**, together with the reanalysis mirror code, following
  `ds-population-mirror` and the other mirror repositories. ADR 0003 already says the mirror
  should move out of the benchmark repository.
- **A second EWDS key** for the backfill, so it does not block the daily Nigeria and Somalia
  monitoring, which share the team key and its one-request-at-a-time queue.

The store layout (array dimensions, chunking, how reference date and reforecast year are
indexed) is not decided here. It follows a size test against the new request form and gets its
own record if it departs from ADR 0003.

### Consequences

- Good: forecast skill by lead time can be scored for the system the frameworks will run on.
- Good: none of ECMWF's fixed reporting points is dropped by the 250 km² floor, by their own
  rule, and the gauges on their model-performance map layer are a subset of those points
  (about 2,290 of about 2,890, compared on 7 December 2026). The smallest station cell in a
  current framework is about 13,000 km².
- Bad: thresholds come from the reanalysis and the mirror holds v4 only. A v5 reforecast needs
  the v5 reanalysis beside it (EWDS has it, 1980 to 2026); that sibling mirror has to be run
  first or alongside.
- Bad: every size below is an estimate. The one measurement (13 November 2026, v4, one issue
  date, 46 leads, 11 members, global) was 3.88 GB zipped netCDF, 7.7 MB per field, after a
  queue of about 10.5 hours. The request form has changed since, so the request cost, the cap
  on a request and the queue time must be measured again before the backfill is planned.
- Bad: the v5 set grows by eight reference dates a month, each adding 20 runs. A mirror needs
  either a scheduled top-up or a fixed cut-off date.
- Bad: reforecasts of the same past date made from different reference years can differ (the
  weather model behind them changes between cycles). The store must keep the reference date,
  not only the reforecast date.

Estimated sizes for v5 as offered on 10 December 2026 (2,520 runs), scaled from the one
measurement above and from the compression of the reanalysis store:

| | Leads 1 to 15 | All 46 leads |
|---|---|---|
| Download (netCDF) | about 3.2 TB | about 9.8 TB |
| Store, all land cells | about 1.3 TB | about 4 TB |
| Store, at or above 250 km² | about 300 GB | about 930 GB |
| Store, at or above 500 km² | about 220 GB | about 660 GB |
| Store, at or above 1,000 km² | about 155 GB | about 470 GB |

The 2,520 runs include about four months of calendar slots twice, once from the 2025
reference year and once from 2026. One full calendar cycle is about 1,900 runs (95 reference
dates by 20 years), which is about 2.4 TB of download and about 230 GB of store at 250 km² for
leads 1 to 15. Taking one cycle or everything on offer is part of the cut-off decision above.

At Azure's list price of roughly $0.02 per GB a month (not checked against the team's bill),
the 250 km² store for leads 1 to 15 is about $6 a month, and the raw files in the Archive tier
a few dollars more.

## Pros and cons of the options

### Version

- v5 only. Good, because it is the system going operational and the one the frameworks will
  see. Bad, because the benchmark so far is on v4 and needs the v5 reanalysis mirrored too.
- v4 only. Good, because the v4 reanalysis mirror exists. Bad, because it scores a system
  about to be retired, and the v4 set on EWDS is smaller than it was and still being refilled.
- Both. Good, because a v4 to v5 comparison becomes possible. Bad, because it nearly doubles
  the download and the queue time.

### Cells

- Every land cell. Good, because nothing is judged in advance, as in ADR 0003. Bad, because the
  reforecast holds about 25 times more values per cell than the reanalysis, so the cells below
  ECMWF's own reporting floor cost about 1 TB here, against about a dollar a month in the
  reanalysis store (ADR 0003).
- At or above 250 km². Good, because it matches ECMWF's floor and still serves any tighter
  filter. Bad, because a river smaller than that cannot be added without the raw files.
- At or above 500 or 1,000 km². Good, because the store is smaller by a few dollars a month.
  Bad, because it drops reporting points ECMWF itself publishes (those between 250 km² and the
  cut), for a saving that does not change the download.

### Lead times

- Leads 1 to 15. Good, because it is a third of the download and queue. Bad, because sub-seasonal
  leads (16 to 46) need a second pass if a framework ever wants them.
- All 46 leads. Good, because nothing has to be fetched again. Bad, because it triples the
  download, the raw storage and the time on a shared queue.

### Home of the code

- This repository. Good, because the mirror code and ADR 0003 are here today. Bad, because a
  shared data pipeline is not part of a benchmark, and the branches here are stacked and
  unmerged.
- `ds-raster-pipelines`. Good, because it is the team's home for gridded ingests and already
  downloads from Copernicus. Bad, because it writes one GeoTIFF per date to the `raster`
  container on pinned older libraries, and this pipeline writes a sharded Zarr to `global`.
- Its own repository. Good, because it matches the other mirrors and gives the pipeline its
  own job, releases and KB page. Bad, because it is one more repository to create and maintain.

## Sources

- EWDS catalogue API, `cems-glofas-reforecast`, constraints and notices, read 10 December 2026:
  <https://ewds.climate.copernicus.eu/api/catalogue/v1/collections/cems-glofas-reforecast>
- ECMWF, "Pre-operational GloFAS release (v5)": <https://confluence.ecmwf.int/x/38QHIQ>
- ECMWF, reporting points and the 250 km² rule: <https://confluence.ecmwf.int/x/Tbr9Kw>
