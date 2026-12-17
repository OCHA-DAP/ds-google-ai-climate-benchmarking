# ds-google-ai-climate-benchmarking

Benchmark of Google's AI flood forecasts against the models in the OCHA/CERF AA frameworks
(Google.org grant, Deliverable 1). Read `README.md` first: it has the three layers
(`results/`, `reference/`, the site) and the rules CI enforces.

- **Never edit a file in `results/`.** A table is written by a script through
  `scripts/provenance.py`; fix the script and rerun its stage (`scripts/pipeline.py --list`).
  Commit the code first: results are recorded against a commit, and CI refuses a table
  written from uncommitted code.
- **Never type a number into the site's text.** Prose is in `scripts/site/templates/`; numbers
  come from `scripts/site/facts.py`. A sentence that states something about the data calls
  `{{ holds("name") }}`, and the test with that name is in `facts.py`. If the build says a
  statement no longer holds, rewrite the sentence to say what the tables now say. Do not
  loosen the test to keep the sentence.
- **A fact about a framework goes in `reference/` with a quote.** A verbatim passage from a
  public file (the public knowledge base, a published framework document, a public spoke
  repository). No internal source, no summary of one. `scripts/check_reference.py` checks
  the quotes at the commits in `reference/sources.toml`; `--latest` shows what has moved.
- **The frameworks live in the knowledge base**, not here. For what a framework triggers
  on, which station, which threshold, which gauge record: read
  `ds-knowledge-base/frameworks/<iso>-flooding/` (the `kb-access` plugin is enabled in
  this repo).
- **Record significant decisions as ADRs** in `docs/decisions/` (MADR, copy
  `template.md`, next zero-padded number).
- **Fail loudly.** A basin with no data, a store that will not open, a country with no
  boundary match: raise or report it as a distinct state. Never fill with a default and
  carry on.
- **Model versions next to every number.** Google's release is
  `distributed_model_2026_11` (GRRR 2026); the earlier bucket is `model_id_8583a5c2_v0`
  (GRRR 2023). The live API served the earlier model until 30 November 2026 and GRRR 2026
  since. GloFAS v4 against v5 likewise.
- **"Incumbent" means the model a framework's design was scored on**, not what is live today
  (decision 0007). For Somalia it is one model per season.
- **Vocabulary:** reanalysis = historical simulation = retrospective (the model run on
  reconstructed past weather); reforecast = the forecast replayed for past issue dates;
  live forecast = what a trigger fires on. Thresholds come from the reanalysis; triggers
  see the forecast. Keep the distinction in every table and chart.
- **Publishing is the owner's call.** The repository is public. Do not push, open a pull
  request, or turn the Pages site on without being asked.
- **Colleagues comment on a review copy of the site in Claude artifacts** (`docs/review-copy.md`,
  decision 0015). Never edit it; replace it whole from a deploy, at the slug recorded there.
- Python: `uv` + `ruff` per `ds-knowledge-base/infrastructure/python-tooling.md`.
  `uv run ruff format . && uv run ruff check .` before committing.
