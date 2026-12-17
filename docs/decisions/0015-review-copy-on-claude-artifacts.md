---
status: proposed
date: 2026-12-17
---

# 0015. Colleagues comment on a review copy in Claude artifacts, made from the Pages deploy and never edited

## Context and problem statement

A colleague wanted to comment in place on the Pages site, selecting a sentence and leaving a
note. The site has no comments. Any second copy can drift from the site, and earlier hand-made
artifacts of this work already had: the org-shared "Google Flood Benchmark" artifact of
4 December 2026 was out of date. The question was where comments go without making a copy
that drifts.

## Considered options

- A Claude Doc copy of the page
- Hypothesis on the live site
- PR or issue comments
- An artifact that shows the live site
- PDF annotations
- An artifact holding the deploy's own files, never edited, replaced each round

## Decision

Chosen option: "An artifact holding the deploy's own files", because it is the only option
that gives in-place comments on a page that is provably the site. The files are the
`github-pages` artifact of the deploy run, byte for byte, checked by sha256 against the live
site. Nobody edits the copy. It is replaced whole, at the same slug, once per round of
comments. The rules, steps and limits are in `docs/review-copy.md`.

Proposed, not accepted: the user is trying it here before deciding whether it becomes a team
recommendation. A write-up for the knowledge base is held as a draft
(OCHA-DAP/ds-knowledge-base#915).

### Consequences

- Good: comments come back anchored to the file, the paragraph and the words selected.
- Good: the copy can be checked against the site by hash, so drift is detectable.
- Bad: reviewers need a Claude login in the same organisation.
- Bad: downloads do not work inside the copy, so data files must be opened on the live site.
- Bad: a comment sent to Claude is answered by a Claude on claude.ai that cannot see the repo,
  and it may offer edits to the copy. Those must be refused.
- Bad: only Claude can publish to an artifact, so CI cannot refresh the copy.

Tested on 16 and 17 December 2026: 12 of 12 hashed files matched the live site, links between
pages work, downloads do not, and a comment on a sub-page came back with its file, paragraph
and quote. Untested: whether shared viewers stay on an old version until the owner moves the
share forward, and whether comments survive a replacement.

## Pros and cons of the options

### A Claude Doc copy of the page

- Good, because Docs are made for commenting.
- Bad, because Claude retypes the page, which is where numbers drift, and the charts do not
  carry over.

### Hypothesis on the live site

- Good, because there is no copy at all.
- Bad, because each reviewer needs a Hypothesis account, and notes are public unless a private
  group is set up.

### PR or issue comments

- Good, because they stay in git.
- Bad, because they sit on the template source, not the rendered page, or float free of the
  text.

### An artifact that shows the live site

- Good, because it could never drift.
- Bad, because artifacts block fetches and iframes to other hosts. It cannot be built.

### PDF annotations

- Good, because anyone can do it.
- Bad, because feedback comes back as a file to transcribe.

### An artifact holding the deploy's own files

- Good, because comments are in place and the copy is the deploy.
- Bad, because it must be replaced by hand after each round, and the limits listed above.
