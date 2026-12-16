"""Run the benchmark from sources to site, stage by stage.

    uv run scripts/pipeline.py --list              # the stages, what each needs and writes
    uv run scripts/pipeline.py                     # every stage, in order
    uv run scripts/pipeline.py --from rescore      # that stage and everything after it
    uv run scripts/pipeline.py --only stations site
    uv run scripts/pipeline.py --check             # results/ against its manifest, nothing run
    uv run scripts/pipeline.py --check --strict    # and refuse results written from uncommitted code

Every stage but `site` reads remote data and needs credentials (DSCI_AZ_BLOB_DEV_SAS for the
team blob, AA_DATA_DIR for the shared drive; the Google releases are public). `site` needs
nothing but results/ and reference/.

Results are recorded against the commit the scripts were at, so the analysis stages refuse to
run while scripts/ or reference/ have uncommitted changes. `--allow-dirty` runs anyway and the
manifest then says `+dirty` for what it wrote: fine while developing, not for results that
will be committed (CI refuses them). A later run from a clean tree replaces a `+dirty` entry
even when the numbers are the same.

The facts in reference/ are checked against their sources by `scripts/check_reference.py`,
which CI runs and no stage here does, because it needs the network and `site` does not.

Not run from here, because they refresh an input rather than compute from one:
    scripts/fetch_glofas_recent.py      extends the GloFAS series from EWDS (hours of queueing)
    scripts/cerf.py --fetch             stores a new dated copy of the CERF feed
    scripts/impact_eval/pull.py         both reanalyses at 75,000 points (about 90 minutes);
                                        its per-country files are on the project blob and the
                                        `impact` stage reads them from there
    scripts/impact_eval/pull_spells.py  the same read, kept as the dates each point is in flood
                                        (about two hours); also on the project blob
    scripts/impact_eval/admin_units.py --fetch
                                        stores a new dated copy of FAO's GAUL 2015 admin units
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import provenance
from paths import REPO

PY = [sys.executable]
S = "scripts/"
STAGES: list[tuple[str, str, list[list[str]]]] = [
    (
        "coverage",
        "what the two Google releases hold; basins per portfolio country; missing values -> results/coverage/",
        [[S + "check_grrr_coverage.py"]],
    ),
    (
        "stations",
        "the Google basin of every station, checked by drainage area -> results/stations/",
        [[S + "map_stations.py"]],
    ),
    (
        "proxy",
        "reforecast against reanalysis by lead at every trigger station -> results/proxy/",
        [[S + "proxy_check.py"]],
    ),
    (
        "rescore",
        "each framework's gauge test on every model -> results/rescore/",
        [
            *[
                [S + "rescore_som.py", "--release", r]
                for r in ("2023", "2026", "glofas_v5", "published")
            ],
            *[
                [S + f"rescore_{c}.py", "--release", r]
                for c in ("npl", "nga", "tcd", "bgd")
                for r in ("2023", "2026")
            ],
            [S + "gauge_tests.py"],
            [S + "gauge_skill.py"],
        ],
    ),
    (
        "ledger",
        "year by year per framework against EM-DAT and CERF -> results/ledger/",
        [[S + "year_ledger.py"]],
    ),
    (
        "impact",
        "both reanalyses against the impact record in every CERF flood country -> results/impact_eval/",
        [
            [S + "impact_eval/countries.py"],
            [S + "impact_eval/points.py"],
            [S + "impact_eval/score.py", "--from-blob"],
            [S + "impact_eval/admin_units.py"],
            [S + "impact_eval/score_timing.py", "--from-blob"],
            [S + "impact_eval/country_years.py"],
            [S + "impact_eval/method_example.py"],
            [S + "impact_eval/agreement.py", "--from-blob"],
            [S + "impact_eval/point_maps.py"],
        ],
    ),
    ("site", "the Pages site from results/ and reference/ -> _site/", [[S + "site/build.py"]]),
]
NAMES = [n for n, _, _ in STAGES]


def dirty() -> str:
    return subprocess.run(
        ["git", "status", "--porcelain", "--", "scripts", "reference"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--list", action="store_true")
    p.add_argument(
        "--check", action="store_true", help="check results/ against its manifest and stop"
    )
    p.add_argument(
        "--strict",
        action="store_true",
        help="with --check: also refuse results recorded from an uncommitted tree",
    )
    p.add_argument("--from", dest="start", choices=NAMES)
    p.add_argument("--only", nargs="+", choices=NAMES)
    p.add_argument(
        "--allow-dirty",
        action="store_true",
        help="run with uncommitted scripts; the manifest records +dirty",
    )
    a = p.parse_args()
    if a.list:
        for name, what, cmds in STAGES:
            print(f"{name:9s} {what}")
            for c in cmds:
                print(f"            uv run {' '.join(c)}")
        return 0
    if a.strict and not a.check:
        p.error("--strict goes with --check")
    if a.check:
        return provenance.main(["--strict"] if a.strict else [])
    todo = a.only or NAMES[NAMES.index(a.start) if a.start else 0 :]
    if set(todo) - {"site"} and dirty() and not a.allow_dirty:
        print(
            "scripts/ or reference/ have uncommitted changes:\n" + dirty() + "\n"
            "commit them so the results are recorded against a commit, or pass --allow-dirty",
            file=sys.stderr,
        )
        return 2
    for name, _, cmds in STAGES:
        if name not in todo:
            continue
        for c in cmds:
            t = time.time()
            print(f"\n=== {name}: {' '.join(c)}", flush=True)
            r = subprocess.run(PY + c, cwd=REPO, check=False)
            if r.returncode:
                print(
                    f"{' '.join(c)} failed with exit code {r.returncode}; stopping", file=sys.stderr
                )
                return r.returncode
            print(f"    done in {time.time() - t:.0f} s", flush=True)
    problems = provenance.check()
    for x in problems:
        print(x, file=sys.stderr)
    left = provenance.dirty_entries()
    if left:
        print(
            f"{len(left)} results file(s) are still recorded from an uncommitted tree "
            "(`pipeline.py --check --strict` lists them); rerun their stages from a clean tree",
            file=sys.stderr,
        )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
