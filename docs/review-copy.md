# Comment rounds: a review copy on Claude artifacts

When colleagues need to comment on the Pages site in place (select a sentence, leave a note),
they comment on a **review copy** of it in Claude artifacts. The Pages site stays the record.
The copy is only a place to comment: it is made from the same deploy, and replaced after each
round of comments (decision 0015). Reviewers need a Claude login in the same claude.ai
organisation; for anyone else, use PDF annotations or a GitHub issue.

This page is written so that another repository with a Pages site can follow it. Link here, and
record that repository's own copy the way the last section does for this one.

## Rules, which keep the copy from drifting from the site

1. **The copy is the deploy, byte for byte.** Publish the files the Pages deploy served for the
   live commit. Not a local build: one built before its commit carries the previous commit's
   stamp. And never a page Claude writes or retypes.
2. **Nobody edits the copy.** Comments become changes in the repo, the site redeploys, and the
   copy is replaced. No `edit_version`, and no fixes accepted in a comment thread (see the
   limits below).
3. **One copy per site, replaced whole.** Republish to the same artifact with `mode: "replace"`,
   labelled with the short commit. Record the artifact's slug in the repo (last section here),
   so nobody makes a second copy.
4. **Check it, don't trust it.** `list_files` returns each served file's sha256: compare them
   with the deploy files, and those with the live site.
5. **One round per commit.** Share one commit, work through its comments, then replace the copy
   once.

## Steps, in a Claude Code session with the claude-artifacts connector

```bash
# the push run that deployed the live commit, and its Pages files
gh run list --workflow "<pages workflow>" --event push --limit 3
gh run download <run-id> -n github-pages -D review-dl
mkdir review-copy && tar -xf review-dl/artifact.tar -C review-copy
# the deploy is what the site serves: the two hashes match
curl -s "https://ocha-dap.github.io/<repo>/<page>/?cb=$(date +%s)" | shasum -a 256
shasum -a 256 review-copy/<page>/index.html
```

Then Claude publishes every file except `.nojekyll` with `publish_files`: `as` is the path
under the site root, `index.html` first, the title is the landing page's own `<title>` (so the
server has no reason to touch it), and the label is the short commit. A new artifact starts
private. Claude runs `list_files` and compares hashes, and the owner shares it from claude.ai as
a **commenter**, since an editor can change the copy. To collect feedback, ask Claude to run
`read_comments` on the slug: each comment comes back with its file (`benchmark/index.html`), a
CSS path to the paragraph, and the words selected. Copy what changed, and why, into the PR,
because the comments stay on claude.ai and not in git.

## Limits, from the first use (16 to 17 December 2026)

- **Links between pages work; downloads do not.** Relative links (`benchmark/`, `../data/`)
  open inside the copy, and links to other sites open outside it. A link to a CSV or another
  file the browser would download does nothing, because the artifact's frame blocks downloads.
  Send reviewers to the live site for data files.
- **A comment sent to Claude is answered by a Claude on claude.ai, not by the session that
  holds the repo.** It can read the page but not the repo. In the first test it replied within
  seconds and offered to fix a "typo" that was a half-selected word. Fine for "what does this
  mean", never for fixes.
- **Not automatic.** Only Claude can publish to an artifact, so CI cannot update the copy. And
  a copy that shows the live site is not possible, because artifacts block fetches and iframes
  to other sites.
- **Untested so far:** whether a viewer stays on the version first shared with them until the
  owner moves the share forward, and whether comments stay attached when the copy is replaced.
  Both are reasons to replace it once per round.

## This repository's copy

- Artifact slug `50004ffe-bd35-457a-8df6-9e3f8222e180`,
  <https://claude.ai/artifact/AsybLPWY8PjVJLpQ4mgNaT> (opens only for the organisation).
- Made from the `github-pages` artifact of a push run of the workflow `Pages site`
  (`.github/workflows/pages.yml`). Its version label is the commit it holds.
- The older artifact "Google Flood Benchmark" from 4 December 2026 is a hand-made copy, out of
  date. It is not the review copy.
