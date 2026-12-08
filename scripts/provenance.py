"""Write a results table and record where it came from.

Every file under results/ is written by `write_table` or `write_json`, which also records it
in results/MANIFEST.json: its sha256, the script that wrote it, the commit that script was at,
the inputs it names and the day it was written. `check()` recomputes every hash; the site
build and CI call it, so a results file edited by hand, or left behind by a script that no
longer writes it, stops the build.

An entry is rewritten only when the file's content, inputs or script change, so rerunning a
script that produces the same numbers leaves no diff. The one exception is an entry recorded
from a working tree with uncommitted changes to scripts/ or reference/ (its commit ends in
`+dirty`): it names a commit the code was not at, so the next run replaces it, and `--strict`
refuses it. CI runs `--strict`, which is what makes "every table was written by committed
code" a checked statement.

    uv run scripts/provenance.py            # check every file against the manifest
    uv run scripts/provenance.py --strict   # also refuse entries recorded from an uncommitted tree
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from paths import REPO, RESULTS

if TYPE_CHECKING:  # pandas is not installed where only the site is built; check() must still run
    import pandas as pd

MANIFEST = RESULTS / "MANIFEST.json"
DIRTY = "+dirty"
DECIMALS = 6  # floats are rounded on write so a rerun on another machine does not churn the diff


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _commit() -> str:
    """Short commit the working tree is at, with `+dirty` when scripts/ or reference/ differ
    from it. Recorded for a reader; nothing depends on it."""
    try:
        head = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=REPO,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain", "--", "scripts", "reference"],
            cwd=REPO,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        raise RuntimeError("provenance needs git: results are recorded against a commit") from e
    return head + (DIRTY if dirty else "")


def _load() -> dict:
    if not MANIFEST.exists():
        return {"files": {}}
    return json.loads(MANIFEST.read_text())


def _save(m: dict) -> None:
    m["files"] = dict(sorted(m["files"].items()))
    MANIFEST.write_text(json.dumps(m, indent=1, ensure_ascii=False) + "\n")


def _record(path: Path, script: str, inputs: dict, rows: int | None, note: str | None) -> None:
    rel = path.relative_to(RESULTS).as_posix()
    m = _load()
    sha = _sha(path)
    old = m["files"].get(rel)
    if (
        old
        and old["sha256"] == sha
        and old.get("inputs") == inputs
        and old.get("script") == script
        and not old["commit"].endswith(DIRTY)
    ):
        return
    entry = {
        "sha256": sha,
        "bytes": path.stat().st_size,
        "script": script,
        "commit": _commit(),
        "written": dt.date.today().isoformat(),
        "inputs": inputs,
    }
    if rows is not None:
        entry["rows"] = rows
    if note:
        entry["note"] = note
    m["files"][rel] = entry
    _save(m)


def _script_name(script: str) -> str:
    p = Path(script).resolve()
    try:
        return p.relative_to(REPO).as_posix()
    except ValueError as e:
        raise ValueError(f"{script} is outside the repository") from e


def write_table(
    df: pd.DataFrame, rel: str, *, script: str, inputs: dict, note: str | None = None
) -> Path:
    """Write `df` to results/<rel> as CSV and record it. `script` is the caller's `__file__`;
    `inputs` names what the numbers were computed from (release ids, blob paths, parameters)."""
    if not rel.endswith(".csv"):
        raise ValueError(f"{rel}: results tables are CSV")
    import pandas as pd

    path = RESULTS / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_float_dtype(out[c]):
            out[c] = out[c].round(DECIMALS)
    out.to_csv(path, index=False, lineterminator="\n")
    _record(path, _script_name(script), inputs, len(out), note)
    return path


def write_json(obj, rel: str, *, script: str, inputs: dict, note: str | None = None) -> Path:
    """Write `obj` to results/<rel> as JSON (sorted keys, so the bytes are stable) and record it."""
    if not rel.endswith(".json"):
        raise ValueError(f"{rel}: expected a .json path")
    path = RESULTS / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
    _record(path, _script_name(script), inputs, None, note)
    return path


def forget(rel: str) -> None:
    """Remove a results file and its manifest entry (a script that stops writing a file calls
    this for the old name, so nothing stale is left for the site to read)."""
    m = _load()
    m["files"].pop(rel, None)
    _save(m)
    (RESULTS / rel).unlink(missing_ok=True)


def check(strict: bool = False) -> list[str]:
    """Every problem found: a file whose hash differs from its entry, an entry with no file,
    a file with no entry. Empty when results/ is exactly what the scripts wrote. With `strict`,
    an entry recorded from an uncommitted tree is a problem too."""
    m = _load()["files"]
    problems = []
    on_disk = {
        p.relative_to(RESULTS).as_posix()
        for p in RESULTS.rglob("*")
        if p.is_file() and p.name != MANIFEST.name and not p.name.startswith(".")
    }
    for rel, e in m.items():
        p = RESULTS / rel
        if not p.exists():
            problems.append(f"{rel}: in the manifest, not on disk")
        elif _sha(p) != e["sha256"]:
            problems.append(
                f"{rel}: content differs from the manifest (edited by hand, or written outside provenance.py)"
            )
    for rel in sorted(on_disk - set(m)):
        problems.append(f"{rel}: on disk, not in the manifest")
    if strict:
        for rel, e in m.items():
            if e["commit"].endswith(DIRTY):
                problems.append(
                    f"{rel}: recorded at {e['commit']}, a tree with uncommitted changes to "
                    f"scripts/ or reference/; commit them and rerun {e['script']}"
                )
    return problems


def dirty_entries() -> list[str]:
    """The results files whose entry was recorded from an uncommitted tree."""
    return sorted(rel for rel, e in _load()["files"].items() if e["commit"].endswith(DIRTY))


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    strict = "--strict" in argv
    unknown = [a for a in argv if a != "--strict"]
    if unknown:
        print(f"unknown argument(s) {unknown}; the only option is --strict", file=sys.stderr)
        return 2
    problems = check(strict)
    for p in problems:
        print(p, file=sys.stderr)
    n = len(_load()["files"])
    if problems:
        print(
            f"results/ does not match its manifest: {len(problems)} problem(s) in {n} entries",
            file=sys.stderr,
        )
        return 1
    dirty = dirty_entries()
    print(
        f"results/ matches its manifest: {n} files"
        + (
            f"; {len(dirty)} recorded from an uncommitted tree (--strict refuses these)"
            if dirty
            else ", every one recorded at a commit"
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
