---
status: proposed
date: 2026-12-03
---

# 0005. Results in committed tables, facts in a sourced reference folder, and a Pages site built from the two

Supersedes [0002](0002-working-page-built-in-repo.md).

## Context and problem statement

The benchmark's results were read on two Claude artifacts: a working page and a paper
outline. Decision 0002 put the page builder in the repository, but four ways for a number to
be wrong or lost without anyone noticing remained. Findings were sentences with the numbers
typed in, so a rerun changed the tables and left the text. One results file
(`outputs/rescore_summary.json`) was maintained by hand, outside git. Several inputs existed
only in a session scratch folder or one laptop's `outputs/`. And facts read from framework
documents were constants scattered across six scripts: when they were finally checked
against their sources, three were wrong (Somalia's backtest years, Chad's backtest window,
Niger's return period), and Somalia was being compared against a model its adopted design
does not use in one of its two seasons.

How should results, transcribed facts and the published page be kept so that none of these
can happen silently?

## Considered options

- Keep the artifacts and tighten the builder (decision 0002 as it stood)
- A Quarto book deployed to GitHub Pages, executing the analysis at render time
- Results on the team blob, with a site that reads them at build time
- Three layers in the repository: committed `results/`, a sourced `reference/` folder, and a
  site that is a pure function of those two, deployed to GitHub Pages

## Decision

Chosen option: the three layers.

- **`results/`** holds the small derived tables (about 2 MB) and is committed. Every file is
  written through `scripts/provenance.py`, which records its hash, script, commit and inputs
  in `results/MANIFEST.json`. A file edited by hand, or written from uncommitted code, fails
  `provenance.py --strict`.
- **`reference/`** holds what was read, not computed: what each trigger reads, backtest
  years, return periods, leads, published numbers, the framework review. Each fact carries a
  verbatim quote from a public source. `reference/sources.toml` pins the commit each source
  was read at, and `scripts/check_reference.py` verifies the quotes there. `--latest` asks
  the other question, whether the sources have moved on, and runs monthly.
- **The site** (`scripts/site/`) imports nothing that can reach a network. Every number in
  its text is a template variable. Every qualitative statement is a named check computed
  from the tables; a statement that stops holding stops the build and names the sentence.
- **Publication** is GitHub Pages, following the team's landing-page convention. The deploy
  job runs only when the repository variable `PAGES_ENABLED` is `true`.

### Consequences

- Good: a changed number is a diff in a pull request, and a rerun that falsifies a sentence
  cannot be published.
- Good: a clone with two small dependencies builds the whole site, with no credentials.
- Good: facts are checked against what their sources say, and the monthly drift run says
  when a source has moved on. Reading the sources this way is what found the wrong
  constants.
- Good: internal documents cannot leak through a summary, because a fact with no public
  quote does not pass the check.
- Bad: derived data is in git, which the team guidance discourages. The exception it allows
  (light, rarely changing data) applies, and the diff is the point; large intermediates stay
  in `outputs/` and on the blob.
- Bad: the pinned check proves a fact matched its source when read, not that the source is
  still current. The drift run covers that, on a delay of up to a month.
- Bad: the quote check proves the source says the quoted words, not that the fact follows
  from them. Grading and summarising remain a reader's judgement, and the review says so.
- Bad: writing prose as templates with named checks is slower than typing a paragraph.

## Pros and cons of the options

### Keep the artifacts and tighten the builder

- Good, because nothing new to maintain.
- Bad, because publishing stays a manual step outside CI, and the outline stays a second
  hand-edited copy of the numbers.

### A Quarto book that executes the analysis

- Good, because it is the team's usual shape for a write-up.
- Bad, because the analysis needs blob and drive credentials and a quarter of an hour of
  remote reads, which a Pages build should not have; freezing the outputs brings back
  hand-managed state.

### Results on the blob, read at build time

- Good, because no data in git.
- Bad, because the build then needs credentials, a changed number shows in no diff, and a
  blob can be overwritten without a record.

### Three layers in the repository

- Good, because each failure above has a check that catches it.
- Bad, because of the costs listed under consequences.
