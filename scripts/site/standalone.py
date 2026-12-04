"""A copy of the built results page that stands on its own, for places the site is not.

The results page links to the site's other pages (station audit, point audit, data). Published
alone, for instance as a Claude artifact, those links lead nowhere. This writes
outputs/standalone/index.html: the built page with those links turned into plain text and a
banner saying which commit it was built from. It is a mechanical copy of `_site/benchmark/`;
nothing is typed here, so the copy cannot say anything the site does not.

    uv run --only-group site scripts/site/build.py
    uv run --only-group site scripts/site/standalone.py
"""

from __future__ import annotations

import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import OUTPUTS, REPO

SITE = REPO / "_site"
PAGE = SITE / "benchmark" / "index.html"
OUT = OUTPUTS / "standalone" / "index.html"
LINK = re.compile(r'<a href="\.\./([a-z]*/?)"[^>]*>(.*?)</a>', re.DOTALL)
# a link to a file or folder at a commit: .../tree/<sha>/... or .../blob/<sha>/...
REPO_LINK = re.compile(
    r'<a href="https://github\.com/OCHA-DAP/ds-google-ai-climate-benchmarking/(?:tree|blob)/[^"]*">(.*?)</a>',
    re.DOTALL,
)


def main() -> int:
    if not PAGE.exists():
        print(f"{PAGE} is missing: build the site first", file=sys.stderr)
        return 1
    s = PAGE.read_text()
    sha = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "status", "--porcelain", "--", "scripts", "reference", "results", "pages"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    if dirty:
        print(
            "scripts/, reference/, results/ or pages/ have uncommitted changes, so no commit "
            "describes this build; commit first",
            file=sys.stderr,
        )
        return 1
    home = re.compile(r'<a class="home-link"[^>]*>.*?</a>\n?', re.DOTALL)
    if len(home.findall(s)) != 1:
        raise ValueError("expected one home link on the results page")
    s = home.sub("", s)
    pages = sorted({m.group(1) for m in LINK.finditer(s)})
    s = LINK.sub(lambda m: f"{m.group(2)} (page <code>{m.group(1)}</code> of the built site)", s)
    if 'href="../' in s:
        raise ValueError("a link into the site is left in the standalone copy")
    # A link to this commit on GitHub leads nowhere until the commit is pushed.
    pushed = bool(
        subprocess.run(
            ["git", "branch", "-r", "--contains", "HEAD"],
            cwd=REPO,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    )
    if not pushed:
        s, n_repo = REPO_LINK.subn(lambda m: m.group(1), s)
        if n_repo == 0:
            raise ValueError("expected links to this commit on GitHub on the results page")
    where = "" if pushed else " (a commit that is not on GitHub yet, so links to it are plain text)"
    banner = (
        '<div class="asof" style="border-left-color:var(--accent)"><p><strong>A copy of the '
        f"results page</strong>, built on {dt.date.today():%-d %B %Y} from commit <code>{sha}</code> "
        f"of OCHA-DAP/ds-google-ai-climate-benchmarking{where}. The repository builds the whole "
        "site: "
        "this page, a station audit, a point audit, the paper outline, and every table with its "
        "provenance. This copy carries the results page only. It is generated, so to change "
        "anything here, change the repository and rebuild.</p></div>\n"
    )
    if s.count("<main>\n") != 1:
        raise ValueError("expected one <main> on the results page")
    s = s.replace("<main>\n", "<main>\n" + banner)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(s)
    print(
        f"wrote {OUT.relative_to(REPO)} ({len(s) / 1e3:.0f} kB) from commit {sha}; "
        f"links to {', '.join(pages)} made plain text"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
