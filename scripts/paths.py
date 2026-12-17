"""Where things live. Every script resolves paths from here, never from the working directory.

results/    small derived tables the site is built from. Committed. Written only through
            provenance.py, never by hand.
reference/  facts transcribed from documents, each with its source. Committed, hand-maintained.
outputs/    large intermediates (per-basin and per-point files). Gitignored.
cache/      local copies of remote inputs; every file in it can be fetched again. Gitignored.
"""

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
RESULTS = REPO / "results"
REFERENCE = REPO / "reference"
OUTPUTS = REPO / "outputs"
CACHE = REPO / "cache"

# Project prefix on the team blob, container `projects`, dev stage
# ({PROJECT_PREFIX}/{raw|processed}/{datasource}/{filename}).
PROJECT_PREFIX = "ds-google-ai-climate-benchmarking"
