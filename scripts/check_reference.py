"""Check that every fact in reference/ says what its source says.

reference/*.toml holds facts transcribed from documents: framework triggers, backtest years,
published skill numbers, the framework review. Each fact carries one or more sources,

    sources = [{file = "frameworks/tcd-flooding/2025-07-31.md", quote = "..."}]
    sources = [{repo = "OCHA-DAP/ds-aa-npl-flooding", path = "src/constants.py", quote = "..."}]

where `file` is a path in the public knowledge base (ds-knowledge-base) and `repo`/`path` a file
in a public repository (`ref` names a branch other than the default one). This script opens
each source and fails if the quote is not in it, comparing with runs of whitespace collapsed.
A fact with no source, or a source with no quote, is an error: an unsourced fact is what this
folder exists to prevent. It also checks reference/portfolio.toml against the framework
folders of the knowledge base.

Two questions, two modes:

- "Does each fact say what its source said when it was read?" The default. Every source is
  opened at the commit pinned in reference/sources.toml, so the answer does not change when a
  source is edited later. This is the check CI runs.
- "Have the sources moved on since?" `--latest` opens every source at the head of its branch
  and lists the quotes that are gone and the pins that are behind. A quote that has gone is not
  an error in this repository; it says which facts to read again.

    uv run scripts/check_reference.py                    # at the pinned commits
    uv run scripts/check_reference.py --offline          # skip what needs the network, and say so
    uv run scripts/check_reference.py --latest           # at the heads: what has moved
    uv run scripts/check_reference.py --latest --update-pins

Knowledge-base files are read from a local clone when there is one that has the commit ($KB_DIR,
else a folder beside this repository), and through the GitHub API otherwise. Repository files
are always read through the GitHub API with `gh`, which needs to be signed in (in CI, GH_TOKEN).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from paths import REFERENCE, REPO

PINS = REFERENCE / "sources.toml"


def squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def walk(node, path=""):
    """Yield (path, table) for every table that has a `sources` key, and (path, None) for
    every leaf table that states something (has a `text` or `value` key) without one."""
    if isinstance(node, dict):
        if "sources" in node:
            yield path, node
        elif "text" in node or "value" in node:
            yield path, None
        for k, v in node.items():
            if k != "sources":
                yield from walk(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, f"{path}[{i}]")


class Unavailable(Exception):
    """A source could not be opened (as opposed to opened and found not to hold the quote)."""


def _run(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False)
    except FileNotFoundError as e:
        raise Unavailable(f"`{cmd[0]}` is not installed") from e


def _gh(url: str, raw: bool) -> str:
    cmd = ["gh", "api", url]
    if raw:
        cmd += ["-H", "Accept: application/vnd.github.raw+json"]
    r = _run(cmd)
    if r.returncode:
        raise Unavailable(f"gh api {url}: {r.stderr.strip()[:200] or r.stdout.strip()[:200]}")
    return r.stdout


class Sources:
    """Opens source files, at the pinned commits or at the heads."""

    def __init__(self, latest: bool, offline: bool):
        if not PINS.exists():
            raise FileNotFoundError(
                f"{PINS} is missing: it pins the commits the facts were read at"
            )
        self.pins = tomllib.loads(PINS.read_text())
        self.latest, self.offline = latest, offline
        self.heads: dict[tuple[str, str], str] = {}  # (repo, branch or "") -> head commit
        self._text: dict[tuple[str, str, str], str] = {}
        self.kb_repo = self.pins["kb"]["repo"]
        self.kb_clone = self._kb_clone()

    # ---- which commit
    def commit(self, repo: str, branch: str | None) -> str:
        """The commit to read `repo` at: the pin, or with --latest the head of the branch."""
        if self.latest:
            key = (repo, branch or "")
            if key not in self.heads:
                url = f"repos/{repo}/commits/{branch}" if branch else f"repos/{repo}/commits/HEAD"
                self.heads[key] = json.loads(_gh(url, raw=False))["sha"]
            return self.heads[key]
        if repo == self.kb_repo:
            return self.pins["kb"]["commit"]
        entry = self.pins.get("repos", {}).get(repo)
        if entry is None:
            raise Unavailable(f"reference/sources.toml pins no commit for {repo}")
        if branch:
            if branch not in entry.get("refs", {}):
                raise Unavailable(f"reference/sources.toml pins no commit for {repo}@{branch}")
            return entry["refs"][branch]
        return entry["commit"]

    # ---- the knowledge base, from a clone when one has the commit
    def _kb_clone(self) -> Path | None:
        d = Path(os.environ.get("KB_DIR", REPO.parent / "ds-knowledge-base"))
        if not (d / ".git").exists():
            if "KB_DIR" in os.environ:
                raise FileNotFoundError(f"KB_DIR={d} is not a git clone of the knowledge base")
            return None
        return d

    def _clone_has(self, sha: str) -> bool:
        if self.kb_clone is None:
            return False
        if _run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=self.kb_clone).returncode == 0:
            return True
        if self.offline:
            return False
        _run(["git", "fetch", "--quiet", "origin", sha], cwd=self.kb_clone)
        return (
            _run(["git", "cat-file", "-e", f"{sha}^{{commit}}"], cwd=self.kb_clone).returncode == 0
        )

    def text(self, repo: str, path: str, branch: str | None = None) -> str:
        sha = self.commit(repo, branch)
        key = (repo, path, sha)
        if key in self._text:
            return self._text[key]
        if repo == self.kb_repo and self._clone_has(sha):
            r = _run(["git", "show", f"{sha}:{path}"], cwd=self.kb_clone)
            if r.returncode:
                raise FileNotFoundError(f"{path} is not in the knowledge base at {sha[:7]}")
            out = r.stdout
        else:
            if self.offline:
                raise Unavailable("needs the network (--offline)")
            try:
                out = _gh(f"repos/{repo}/contents/{path}?ref={sha}", raw=True)
            except Unavailable as e:
                if "Not Found" in str(e) or "404" in str(e):
                    raise FileNotFoundError(f"{path} is not in {repo} at {sha[:7]}") from e
                raise
        self._text[key] = out
        return out

    def kb_framework_folders(self) -> list[str]:
        sha = self.commit(self.kb_repo, None)
        if self._clone_has(sha):
            r = _run(
                ["git", "ls-tree", "-d", "--name-only", f"{sha}:frameworks"], cwd=self.kb_clone
            )
            if r.returncode:
                raise Unavailable(f"git ls-tree {sha[:7]}:frameworks: {r.stderr.strip()[:200]}")
            return sorted(r.stdout.split())
        if self.offline:
            raise Unavailable(
                "the knowledge-base clone does not have the pinned commit (--offline)"
            )
        items = json.loads(_gh(f"repos/{self.kb_repo}/contents/frameworks?ref={sha}", raw=False))
        return sorted(i["name"] for i in items if i["type"] == "dir")


FRONT_MATTER_VISIBILITY = re.compile(r"^visibility:\s*([A-Za-z]+)", re.MULTILINE)


def kind_of(repo: str, path: str, text: str, kb_repo: str) -> str:
    """What kind of source a quote comes from. A knowledge-base page carries `visibility:` in
    its front matter: the knowledge base's own marker of whether the page has been cleared for
    its public site (`internal` is its default), although the repository is public either way."""
    if repo != kb_repo:
        return "a public spoke repository"
    if path.startswith("raw/"):
        return "a published framework document (knowledge-base text extract)"
    m = FRONT_MATTER_VISIBILITY.search(text.split("\n---", 2)[0] if text.startswith("---") else "")
    if m is None:
        return "a knowledge-base page with no visibility marker"
    return f"a knowledge-base page marked visibility: {m.group(1)}"


def check_sources(src: Sources) -> tuple[list[str], list[str], int, dict[str, int]]:
    """(problems, sources that could not be opened, quotes checked, quotes by kind of source)."""
    problems, unopened, n = [], [], 0
    kinds: dict[str, int] = {}
    for f in sorted(REFERENCE.glob("*.toml")):
        if f == PINS:
            continue
        data = tomllib.loads(f.read_text())
        for where, table in walk(data):
            loc = f"{f.name}: {where}"
            if table is None:
                problems.append(f"{loc}: states something and has no `sources`")
                continue
            if not table["sources"]:
                problems.append(f"{loc}: `sources` is empty")
            for s in table["sources"]:
                quote = s.get("quote", "")
                if not quote:
                    problems.append(f"{loc}: a source without a quote")
                    continue
                if "file" in s:
                    repo, path, branch = src.kb_repo, s["file"], None
                elif "repo" in s and "path" in s:
                    repo, path, branch = s["repo"], s["path"], s.get("ref")
                else:
                    problems.append(f"{loc}: a source needs `file`, or `repo` and `path`")
                    continue
                name = path if repo == src.kb_repo else f"{repo}:{path}"
                try:
                    text = src.text(repo, path, branch)
                except FileNotFoundError as e:
                    problems.append(f"{loc}: {e}")
                    continue
                except Unavailable as e:
                    unopened.append(f"{loc}: {name}: {e}")
                    continue
                n += 1
                k = kind_of(repo, path, text, src.kb_repo)
                kinds[k] = kinds.get(k, 0) + 1
                if squash(quote) not in squash(text):
                    problems.append(f"{loc}: quote not found in {name}: {quote[:90]!r}")
    return problems, unopened, n, kinds


def check_portfolio(src: Sources) -> tuple[list[str], list[str]]:
    ref = tomllib.loads((REFERENCE / "portfolio.toml").read_text())
    try:
        folders = src.kb_framework_folders()
    except Unavailable as e:
        return [], [f"portfolio.toml: the knowledge base's framework folders: {e}"]
    isos, flood = set(), set()
    for name in folders:
        if name in ref["regional"]:
            isos.update(ref["regional"][name])
            continue
        iso, _, hazard = name.partition("-")
        isos.add(iso.upper())
        if hazard.startswith("flood"):
            flood.add(iso.upper())
    problems = []
    if isos != set(ref["countries"]):
        problems.append(
            f"portfolio.toml: countries differ from the framework folders: "
            f"only in the file {sorted(set(ref['countries']) - isos)}, only in the folders {sorted(isos - set(ref['countries']))}"
        )
    if flood | {"SOM"} != set(ref["flood"]):
        problems.append(
            f"portfolio.toml: flood countries differ from the *-flood* folders plus Somalia: "
            f"only in the file {sorted(set(ref['flood']) - flood - {'SOM'})}, only in the folders {sorted(isos and flood - set(ref['flood']))}"
        )
    return problems, []


def moved_pins(src: Sources) -> list[tuple[str, str, str, str]]:
    """(repo, branch, pinned, head) for every pin that is not at the head it was read from."""
    out = []
    pins = src.pins
    todo = [(pins["kb"]["repo"], None, pins["kb"]["commit"])]
    for repo, e in pins.get("repos", {}).items():
        todo.append((repo, None, e["commit"]))
        todo += [(repo, b, sha) for b, sha in e.get("refs", {}).items()]
    for repo, branch, pinned in todo:
        head = src.commit(repo, branch)
        if head != pinned:
            out.append((repo, branch or "", pinned, head))
    return out


def write_pins(src: Sources) -> None:
    """Rewrite the commit ids in reference/sources.toml to the heads, keeping its comments."""
    text = PINS.read_text()
    for _repo, _branch, pinned, head in moved_pins(src):
        if text.count(pinned) != 1:
            raise ValueError(f"{PINS.name}: expected {pinned} once, found {text.count(pinned)}")
        text = text.replace(pinned, head)
    import datetime as dt

    text, n = re.subn(
        r"^read_on = .*$", f"read_on = {dt.date.today().isoformat()}", text, flags=re.MULTILINE
    )
    if n != 1:
        raise ValueError(f"{PINS.name}: expected one `read_on` line")
    PINS.write_text(text)


def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument(
        "--latest",
        action="store_true",
        help="read every source at the head of its branch instead of the pinned commit",
    )
    p.add_argument(
        "--offline",
        action="store_true",
        help="skip sources that need the network; the count of skipped quotes is reported",
    )
    p.add_argument(
        "--update-pins",
        action="store_true",
        help="with --latest, when every quote is still there: move the pins to the heads",
    )
    a = p.parse_args()
    if a.update_pins and not a.latest:
        p.error("--update-pins goes with --latest")
    if a.latest and a.offline:
        p.error("--latest needs the network")
    src = Sources(a.latest, a.offline)
    pp, pu = check_portfolio(src)
    sp, su, n, kinds = check_sources(src)
    problems, unopened = pp + sp, pu + su
    at = "the heads of their branches" if a.latest else "the pinned commits"
    print(f"{n} quotes checked at {at}")
    for k, c in sorted(kinds.items(), key=lambda kv: -kv[1]):
        print(f"  {c:4d} from {k}")
    for x in problems:
        print(x, file=sys.stderr)
    if unopened and not a.offline:
        for x in unopened:
            print(x, file=sys.stderr)
        print(f"{len(unopened)} source(s) could not be opened", file=sys.stderr)
        return 1
    if a.latest:
        moved = moved_pins(src)
        for repo, branch, pinned, head in moved:
            print(f"moved: {repo}{'@' + branch if branch else ''} {pinned[:7]} -> {head[:7]}")
        if problems:
            print(
                f"{len(problems)} fact(s) to read again: their sources no longer say this",
                file=sys.stderr,
            )
            return 1
        if a.update_pins and moved:
            write_pins(src)
            print(f"{PINS.relative_to(REPO)} moved to the heads")
        print(
            "every quote is still in its source"
            + ("" if not moved or a.update_pins else "; --update-pins would move the pins")
        )
        return 0
    if problems:
        print(f"{len(problems)} problem(s) in reference/", file=sys.stderr)
        return 1
    if unopened:
        print(
            f"reference/ agrees with the sources that were opened; {len(unopened)} quote(s) "
            "NOT checked because their source needs the network (--offline)"
        )
        return 0
    print("reference/ agrees with its sources")
    return 0


if __name__ == "__main__":
    sys.exit(main())
