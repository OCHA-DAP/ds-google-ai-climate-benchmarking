"""Statements the site makes in words, each tied to a test of the tables.

A sentence such as "GRRR 2026 tracks every gauge more closely" is true of one set of results and
not of the next. The facts layer registers the test under a name; the template calls
`{{ holds("name") }}` at the sentence that relies on it, which renders nothing. If the test is
false the build fails and names the sentence to rewrite. A check that is registered and never
used, or used and never registered, also fails: the two must stay in step.
"""

from __future__ import annotations


class Checks:
    def __init__(self):
        self._tests: dict[str, tuple[bool, str]] = {}
        self._used: set[str] = set()
        self._failed: dict[str, str] = {}
        self._unknown: set[str] = set()

    def add(self, name: str, ok: bool, says: str) -> None:
        """Register `name`: `says` is the statement in plain words, `ok` whether it holds."""
        if name in self._tests:
            raise ValueError(f"check {name!r} registered twice")
        self._tests[name] = (bool(ok), says)

    def holds(self, name: str) -> str:
        """Called from a template at the sentence that depends on the check. Renders nothing."""
        if name not in self._tests:
            self._unknown.add(name)
            return ""
        self._used.add(name)
        ok, says = self._tests[name]
        if not ok:
            self._failed[name] = says
        return ""

    def value(self, name: str) -> bool:
        """For a template that words a sentence either way: the test's result, counted as used."""
        if name not in self._tests:
            self._unknown.add(name)
            return False
        self._used.add(name)
        return self._tests[name][0]

    def problems(self) -> list[str]:
        out = [
            f"statement no longer true: {says}  [check `{n}`; rewrite the sentence that calls it]"
            for n, says in sorted(self._failed.items())
        ]
        out += [
            f"template calls a check that is not registered: `{n}`" for n in sorted(self._unknown)
        ]
        out += [
            f"check registered and not used by any template: `{n}`"
            for n in sorted(set(self._tests) - self._used)
        ]
        return out

    def summary(self) -> str:
        return f"{len(self._tests)} statements checked against the tables"
