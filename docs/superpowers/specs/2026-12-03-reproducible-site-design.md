# Reproducible results and a Pages site in place of the artifacts

3 December 2026. Branch `reproducible-site`. Decision records: `docs/decisions/0005`, `0006`
and `0007`. The status section at the bottom says what is done.

## The problem

The benchmark's results live in two Claude artifacts: the working page ("Google Flood
Benchmark") and the paper outline (a Claude Doc). Reviewing how they are built showed four
ways a number on them can be wrong or lost without anyone noticing.

1. **Numbers typed into text.** `scripts/page/build.py` writes its findings as prose with
   the numbers typed in ("29 of 32 rows", "5 against 1", "0.73 against 0.69"), and figure
   titles do the same. A rerun changes the tables and leaves the sentences. The outline's
   Table 2 and figure notes were typed from the page by hand.
2. **A hand-maintained results file outside git.** `outputs/rescore_summary.json` holds the
   Somalia, Nepal and Bangladesh legs and every "published" value as typed strings. It is in
   `outputs/`, which is gitignored, and no script writes it from scratch: a fresh clone cannot
   rebuild the page.
3. **Inputs that only exist in a session scratch folder.** The GloFAS cell index cache, the
   Africa HydroBASINS polygons and every rendered figure were in `/tmp` and are gone. The CERF
   allocation extract and the EWDS extension of the GloFAS series (hours of queueing) exist
   only in the local `outputs/` folder.
4. **Facts transcribed from other places with no pointer back.** Published skill numbers,
   backtest years, thresholds and danger levels are constants scattered across six scripts.
   One basin id is repeated in four files.

On top of that the page's framework review carries one-line summaries of internal Drive
documents. The team rule (`ds-knowledge-base/docs/PRIVACY.md`) classifies by source: a
summary of an internal document is internal. That was tolerable on an org-shared artifact
and is not on a public site.

## What changes

Three layers with one direction of flow, and a rule for each.

```
sources (Google bucket, team blob, shared drive, EM-DAT, CERF)
   │   scripts/*.py            need credentials; run by a person
   ▼
results/        small derived tables, committed, never edited by hand
reference/      facts transcribed from documents, each with its source
   │   scripts/site/           standard library + Jinja2 only; no network
   ▼
_site/          the Pages site, built in CI from the two folders above
```

**`results/` is committed.** About 130 small files, under 2 MB together, that change only
when the analysis is rerun. The team guidance prefers data outside git, and makes an
exception for light, rarely changing data; here the exception is the point, because a
changed number then shows up as a diff in a pull request. Every file is written through
one helper that records it in `results/MANIFEST.json` (sha256, script, commit, inputs, run
date). `scripts/pipeline.py --check` fails if a file does not match its manifest entry, so
a hand edit breaks the build. Large intermediates stay in `outputs/` (gitignored) and on
the project blob.

**`reference/` holds what was read, not computed.** Published numbers shown beside ours,
framework facts (trigger, leads, return-period level, backtest years) and the framework
review table, as TOML with a source for each entry (KB page, framework document, spoke
repository path). Where the source is a file we can open, the entry carries a short quote
and `scripts/check_reference.py` asserts the quote is still in the file. Internal-source
notes are not in this repository.

**The site build is a pure function of those two folders.** `scripts/site/build.py` imports
nothing that can reach a network. Every number in a sentence is a template variable.
Every qualitative statement ("tracks every gauge more closely", "the interval excludes
zero") is tied to a named check computed from the tables; if a check stops holding, the
build stops and names the sentence to rewrite. Templates use Jinja2 with strict undefined,
so a missing value is an error, not a blank.

**One station table.** `results/stations/stations.csv` is the only place a basin id is
recorded; every rescore script reads it.

**Inputs get a durable home.** Slow or non-repeatable extracts go to the project blob
prefix (`ds-google-ai-climate-benchmarking/raw|processed/...`) and are read through a local
`cache/` folder that refills itself. HydroBASINS polygons download from HydroSHEDS into the
cache when missing.

## The site

GitHub Pages, landing-page convention (`ds-knowledge-base/methods/static-data-apps.md`):

| Path | What | Source |
|---|---|---|
| `/` | landing page, one card per product | `pages/` (hand-edited cards, HDX v2 tokens) |
| `/benchmark/` | the results page that was the artifact | `scripts/site/` from `results/` and `reference/` |
| `/stations/` | station audit: the rule, one row and one map per gauge | same; maps drawn as SVG from `results/stations/maps/` |
| `/points/` | point audit: the matched points of every country in the wider test | same |
| `/outline/` | the paper outline with its tables and figures generated | `scripts/site/templates/outline.md.j2` |
| `/data/` | every results table with its provenance | `results/MANIFEST.json` |

Workflow `.github/workflows/pages.yml`: on pull requests it installs the `site` dependency
group only, checks the manifest and builds; on `main` it also deploys. Turning Pages on is a
repository setting and makes the site world-readable, so it is left to the repository owner.

## The station-to-basin rule (replaces the rule in ADR 0004)

The comparison must put the Google series on the same reach as the framework's series.

1. Where the framework triggers on Google basins, use its basins.
2. Otherwise start from the Google basin whose polygon contains the framework's reference
   point: the GloFAS cell its series comes from, or the gauge where it has no model cell.
3. Check drainage area: the basin's HydroBASINS upstream area against the GloFAS upstream
   area at the reference. Within 10 percent: done.
4. Outside 10 percent a confluence or a grid offset sits between the two: take the adjacent
   basin (up or down the network, or an outlet within 25 km) whose area matches, and say why.
   If none matches within 10 percent the station is `check` and is shown with its map.
5. A basin recorded in a spoke repository is compared with the result. Where they differ
   both are scored, ours is the one used, and the difference goes to the spoke's owner.

A polygon's outlet is downstream of everything inside it and tributaries join at polygon
heads, so the containing polygon is the right default; the area check catches the case
where a 5 km cell centre lands in a neighbouring tributary's polygon (Dollow).

## What is deliberately not done here

- The Nigeria framework's own evaluation (FloodScan at the ten gauges) is not rerun here. The
  GRDC test is labelled as the benchmark's own, and the Nigeria spoke's replay of its own
  evaluation on the new model is cited.
- Co-location of flagged points with the admin units EM-DAT names (GDIS) is not done.
- No forecast-level test. The scope stays reanalysis against reanalysis.
- The GloFAS mirror page stays where it is.

## Status, 3 December 2026

Built on branch `reproducible-site`, pushed, and open as draft pull request 4 against
`glofas-mirror`. The site is live at <https://ocha-dap.github.io/ds-google-ai-climate-benchmarking/>,
deployed from the branch because `main` is still an empty root commit. The repository owner gave
the go on 3 December 2026, having seen the points under "What is public" below.

### Done

- Durable inputs: `scripts/paths.py`, `cache.py`, `cerf.py`; the CERF feed copy, the EWDS
  extension and a dated copy of the Somalia spoke's two published tables are on the project blob.
- Station rule, station table and map data (decision 0006).
- Every analysis rerun into `results/` through `provenance.py`, from committed code;
  `provenance.py --strict` passes.
- `reference/`: `frameworks.toml`, `review.toml`, `portfolio.toml`, and `sources.toml` with
  the commits they were read at. `check_reference.py` passes at the pins and at the heads.
- Site: landing page, results, station audit, point audit, outline, data page. Builds with
  the `site` dependency group alone.
- CI: `pages.yml` (manifest, reference and build checks on every pull request; deploy from
  `main` gated on the repository variable `PAGES_ENABLED`) and `reference-drift.yml` (monthly).
- Decisions 0005, 0006 and 0007; README; snapshot banners on the November notes.

### What reading the sources changed

- Three typed framework facts were wrong against their sources. Somalia's backtest years had
  2010 for 2013. Chad's backtest window ends 2023, not 2022. Niger's stated return period is
  5.1 (still scored at 5).
- Somalia's comparison model now follows the adopted design: GRRR 2023 in Gu, GloFAS v5 in
  Deyr (decision 0007). The gauge table and the year ledger moved; the numbers are on the
  results page and the ledger tables from before are not kept.
- Google's live service moved to the benchmarked model on 30 November 2026. The Somalia spoke
  refitted its Gu windows on it; the Nigeria spoke's levels are still the earlier model's. Both
  are recorded in `reference/frameworks.toml` with their quotes and stated at the top of the
  results page with the date they were read.

### What is public

- The repository is public, so `results/` is too. That includes EM-DAT-derived
  yearly totals (`ledger/year_ledger.csv`: people affected per framework country and year;
  `impact_eval/top_emdat_years.csv`: the five worst years per country) and flood years
  derived from gauge records shared by national services.
- 99 of the 308 quotes in `reference/` come from knowledge-base pages whose front matter says
  `visibility: internal`, in a repository that is itself public (`scripts/check_reference.py`
  prints the count by kind of source). The rest are from published framework documents, public
  spoke repositories and knowledge-base pages marked public.
- The commits pushed on 3 December added no text derived from internal documents (checked over
  `git log -p HEAD --not --remotes` before the push). The older one-line summaries, in the retired page
  builder's framework review and in the caveat lines of `incumbents.py`, entered history in
  commits that are already on GitHub (branches `rescore` and `glofas-mirror`), and
  `docs/stock-take-2026-11-03.md`, which links team Drive documents, is on `initial-work`. This
  branch removes the first two from the tip. Removing them from history is a separate decision.
- `main` is an empty root commit and this branch sits on `glofas-mirror`, `rescore` (#3),
  `proxy-check` (#2) and `initial-work` (#1). Pull request 4 is against `glofas-mirror`, so its
  diff is this line of work only. Merging the stack is still to do; after it, remove
  `reproducible-site` from the workflow's push trigger and deploy conditions.

### Code review, 4 December 2026

A review of `scripts/` on 3 December found ten problems, recorded on pull request 4. All ten
are fixed, the affected stages were rerun from a clean tree, and the site was rebuilt from the
new tables. Three of the fixes settle something a maintainer would ask about, and each has a
decision record: EM-DAT is scored from 2000 (0008), a framework's own rule is kept for
reproducing its numbers while a corrected one is scored (0009), and outlets in a territory
with no country code are counted with the country whose impact record covers it (0010). The
pull request carries the list of what moved.

### Not done

- Co-location of flagged points with the admin units EM-DAT names.
- Any forecast-level test.
- Yidere Bode's basin is unresolved (`check`).
