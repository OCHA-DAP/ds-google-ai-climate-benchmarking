# ds-google-ai-climate-benchmarking

Benchmark of Google's AI flood forecasts against the models used in the OCHA/CERF
anticipatory action (AA) frameworks. Deliverable 1 of the Google.org AA grant: an
independent evidence base on where AI climate models add value for anticipatory action
across the CERF portfolio, due 30 June 2027. Floods first; cyclones when Google's cyclone
data arrives.

**Status (7 Dec 2026).** The flood benchmark of Google's November 2026 release (GRRR 2026)
is run and written up as a site that is built from this repository: the results, a station
audit, a point audit, the paper outline, and every table with its provenance. The site is
live at <https://ocha-dap.github.io/ds-google-ai-climate-benchmarking/>. The results answer two
questions. Would a framework that runs on GloFAS do better on Google's model? No overall
gain: better in Chad and in Somalia's Deyr season, worse in Bangladesh, no better in Nepal.
Across every country CERF has funded a flood response in, which model is closer to what
happened? Google's, by a small margin. Nigeria's action trigger and Somalia's Gu windows
already run on Google's model, whose live service moved to GRRR 2026 on 30 November 2026;
what that update changed for them is an appendix of the results. A code review on 3 December found ten problems in the
analysis code; all were fixed and the tables rerun on 4 December, and pull request 4 lists
what moved. The project lead began reviewing on 4 December and set the two-question framing
on 7 December. Their questions that day turned up an eleventh problem, a rounding fault in how
borderline flood years were counted; it was fixed and the tables rerun the same day. The analysis itself has not been reviewed by a person yet, and the
per-framework verdicts in the paper outline are still open.

## How a number gets onto the site

```
sources     Google's public bucket, the team blob, the shared drive, EM-DAT, the CERF feed
   │        scripts/*.py          need credentials; run by a person, stage by stage
   ▼
results/    small derived tables. Committed. Written only through scripts/provenance.py,
            which records each file in results/MANIFEST.json: hash, script, commit, inputs.
reference/  facts read from documents (what each trigger reads, backtest years, published
            numbers). Committed, hand-maintained, each with a quoted passage from a public
            source, checked at the commit it was read at (reference/sources.toml).
   │        scripts/site/         Jinja2 and markdown-it only; no network, no credentials
   ▼
_site/      the Pages site. Built in CI. Not committed.
```

Three rules hold it together, and CI enforces each:

1. **No table is edited by hand.** `scripts/provenance.py --strict` fails if a file in
   `results/` does not match its manifest entry, or was written from uncommitted code.
2. **No fact without a source.** `scripts/check_reference.py` opens every source at its
   pinned commit and fails if a quoted passage is not there.
3. **No sentence the tables do not support.** Every number in the site's text is a template
   variable, and every qualitative statement ("higher at every gauge", "within noise") is a
   named check in `scripts/site/facts.py`. If a rerun makes a statement false, the build
   stops and names the sentence to rewrite.

Decisions: [0005](docs/decisions/0005-results-reference-site.md) (these layers and the
site), [0006](docs/decisions/0006-station-basin-rule.md) (which Google basin a station is
compared on), [0007](docs/decisions/0007-incumbent-is-the-design-model.md) (what
"incumbent" means), [0008](docs/decisions/0008-impact-windows-start-with-the-impact-record.md)
(EM-DAT is scored from 2000),
[0009](docs/decisions/0009-reproduce-with-the-frameworks-rule-score-with-the-corrected-one.md)
(a framework's own rule is kept for reproducing its numbers, a corrected one is scored),
[0010](docs/decisions/0010-outlets-without-a-country-code.md) (which country an outlet in a
territory without a country code is counted with),
[0011](docs/decisions/0011-two-questions-against-glofas.md) (the results answer two
questions against GloFAS, and Google's own update is an appendix),
[0012](docs/decisions/0012-every-cerf-allocation-year-counts-in-the-framework-test.md) (every
CERF flood allocation year counts in the framework test),
[0013](docs/decisions/0013-timing-check-on-the-country-test.md) (proposed: a timing check
on the country test's hits),
[0014](docs/decisions/0014-rank-correlations-with-the-gauge.md) (proposed: rank correlations
with the gauge, not R² or discharge scores, for Question 1 without a trigger level).

## The site

| Path | What |
|---|---|
| `/` | landing page, one card per product (`pages/`) |
| `/benchmark/` | the results: the release, the frameworks, the station rule, reanalysis as a stand-in for forecasts, the gauge tests, the test against the humanitarian record in every country CERF has funded a flood response in, the year-by-year annex |
| `/stations/` | station audit: the rule, and a map and verdict for each station |
| `/points/` | point audit: the matched river points of every country in the wider test |
| `/outline/` | the paper outline, with its tables and figures generated |
| `/data/` | every results table, with the script that wrote it and what it was computed from |

```bash
uv sync --only-group site                         # Jinja2 and markdown-it-py; nothing else
uv run --only-group site scripts/site/build.py    # writes _site/
python3 -m http.server -d _site 8000
```

The workflow builds on every pull request and deploys on a push when the repository variable
`PAGES_ENABLED` is `true` (it is, since 3 December 2026). Until the branch `reproducible-site`
is merged it deploys from that branch, because `main` is still empty; the two places to edit
after the merge are named at the top of
[`.github/workflows/pages.yml`](.github/workflows/pages.yml). Convention:
`ds-knowledge-base/methods/static-data-apps.md`. More in [`pages/README.md`](pages/README.md).

## Rerunning the analysis

```bash
uv sync
uv run scripts/pipeline.py --list              # the stages, what each runs and writes
uv run scripts/pipeline.py                     # every stage, in order (about 15 minutes)
uv run scripts/pipeline.py --from rescore      # that stage and everything after it
uv run scripts/pipeline.py --check --strict    # results/ against its manifest
uv run scripts/check_reference.py              # reference/ against its sources, at the pins
uv run scripts/check_reference.py --latest     # have the sources moved on since?
```

Every stage but `site` reads remote data: `DSCI_AZ_BLOB_DEV_SAS` for the team blob,
`AA_DATA_DIR` for the shared drive. The Google releases are public and read anonymously.
The analysis stages refuse to run while `scripts/` or `reference/` have uncommitted
changes, so that every table is recorded against the commit that wrote it.

| Stage | Scripts | Writes |
|---|---|---|
| `coverage` | `check_grrr_coverage.py` | `results/coverage/`: what the two Google releases hold, basins per portfolio country, missing values |
| `stations` | `map_stations.py` (`stations.py`, `basins.py`) | `results/stations/`: the Google basin of every station, its drainage-area check, map data |
| `proxy` | `proxy_check.py` | `results/proxy/`: reforecast against reanalysis by lead at each trigger station |
| `rescore` | `rescore_som.py`, `rescore_npl.py`, `rescore_nga.py`, `rescore_tcd.py`, `rescore_bgd.py`, `gauge_tests.py` | `results/rescore/`: each framework's own gauge test on each model, and the one table across them |
| `ledger` | `year_ledger.py` (`incumbents.py`, `cerf.py`) | `results/ledger/`: year by year per framework against EM-DAT and CERF |
| `impact` | `impact_eval/` | `results/impact_eval/`: GRRR 2026 and GloFAS v4 against the impact record, country by country |
| `site` | `site/build.py` | `_site/` |

Not run by the pipeline, because they refresh an input rather than compute from one:
`fetch_glofas_recent.py` (extends the GloFAS series from the Copernicus Early Warning Data
Store; hours of queueing), `cerf.py --fetch` (a new dated copy of the public CERF feed),
`impact_eval/pull.py` (both reanalyses at every matched point; about 90 minutes),
`impact_eval/pull_spells.py` (the same read, kept as the dates each point is in flood; about
two hours), `impact_eval/admin_units.py --fetch` (a new dated copy of FAO's GAUL 2015 admin
units, which are the codes EM-DAT names a flood's place by),
`rescore_som.py --snapshot-published` (a new dated copy of the Somalia spoke's published
tables). Each stores its result under this project's prefix on the team blob
(`projects/ds-google-ai-climate-benchmarking/`), and `scripts/cache.py` refills the local
`cache/` from there.

## What else is here

| Path | What |
|---|---|
| `reference/` | `frameworks.toml` (what each trigger reads, backtest years, return periods, leads, published numbers, what is live), `review.toml` (the framework review), `portfolio.toml`, `sources.toml` (the commits they were read at) |
| `pages/` | the landing page and its assets |
| `docs/decisions/` | architecture decision records (MADR) |
| `tests/` | `fetch_glofas_recent_fakes.py`: what the GloFAS fetch does when a request fails, with the store and the blob replaced by stand-ins (`uv run tests/fetch_glofas_recent_fakes.py`). `weibull_threshold_ranks.py`: a flood level that is one of the record's own values is that value, so the year holding it reaches it (`uv run tests/weibull_threshold_ranks.py`) |
| `docs/superpowers/specs/` | design specs |
| `docs/grrr-2026-11.md` | Google's November 2026 release: contents, dates, questions for Google |
| `docs/*-2026-11*.md` | dated notes from November 2026. Snapshots: their numbers were typed from that month's runs and are not regenerated. The site is current. |
| `scripts/glofas_mirror*.py`, `scripts/page/glofas_mirror_*.py` | the GloFAS v4 reanalysis mirror on the team blob and its experiment page (decision 0003) |

The Google data is public (CC-BY-4.0) and read anonymously from
`gs://flood-forecasting/hydrologic_predictions/distributed_model_2026_11/`. The reforecast
store is 156 GB and the reanalysis 64 GB; the scripts read one 128-basin chunk at a time.
EM-DAT (CRED, UCLouvain) is used under its terms for non-commercial use; `results/` holds
yearly country totals derived from it, never event records. For the six framework countries
it also holds the months in which a flood with people affected started, to mark them on a
timeline (decision 0013).

## Related

- [ds-knowledge-base](https://github.com/OCHA-DAP/ds-knowledge-base): the frameworks
  (`frameworks/*-flooding/`), the Somalia analysis, trigger-design and return-period
  methods. This repository is a spoke of that hub; `reference/` quotes it.
- [ds-aa-som-floods](https://github.com/OCHA-DAP/ds-aa-som-floods) and
  [ds-aa-nga-flooding](https://github.com/OCHA-DAP/ds-aa-nga-flooding): the two mechanisms
  that read Google. Each replayed its own trigger on the new model in November 2026; the
  results page cites both replays and checks its own numbers against them.
- [ds-aa-npl-flooding](https://github.com/OCHA-DAP/ds-aa-npl-flooding),
  [pa-aa-tcd-flooding](https://github.com/OCHA-DAP/pa-aa-tcd-flooding),
  [pa-aa-bgd-flooding](https://github.com/OCHA-DAP/pa-aa-bgd-flooding): the gauge tests
  rerun here.
- [ds-google-flood-hub](https://github.com/OCHA-DAP/ds-google-flood-hub): the live Flood
  Forecasting API.
