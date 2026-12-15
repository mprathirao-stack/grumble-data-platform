# Coding agent

`grumble propose` lets a local open model propose a small change for a GitHub issue. A person reads the
diff first, then the tests run on GitHub, then a person reviews and merges it.

```bash
uv run grumble propose 140     # work on the issue; the diff goes to the approval desk
uv run grumble desk            # approve the diff, fix it or send it back
uv run grumble propose --push  # a branch and a draft pull request for each approved diff
```

## What the model can do

It takes one of five steps at a time, 30 at most: list files, search, read a file, replace a piece of text,
or finish. The limits are in code (`src/grumble/propose.py`), not only in its instructions:

- **It never runs anything.** Edits are kept in memory and become a diff. The tests run on GitHub's machines,
  because running code a model wrote on the maintainer's machine would give it that person's access.
- **It sees only files git tracks,** so no settings, keys or data, and follows no links.
- **It can edit** `src/`, `tests/`, `notebooks/`, `docs/`, `web/src/` and `web/e2e/`. The CI, the daily run,
  the packages, the test sets of the AI features and the approval desk are out of reach.
- **It can change** at most 5 files and 200 lines.
- **It can't commit, push, merge, release or deploy.** `--push` is a separate command that a person runs, and
  it uses only approved diffs.

Only issues opened by the repository's owner are used.

## What a person checks

Approving the diff on the [approval desk](approval-desk.md) means it may leave the machine, not that it
works: no test has run yet. The pull request is a draft and says so. The
[AI quality page](https://grumble.mprathi.com/quality) counts how many proposed changes were approved,
changed and sent back.

## The first trial

The AI reviewers got stuck in the findings report, because it has no link back to the site. In a trial on
15 December 2026 the agent was given that as an issue. It read the notebook, added a two-line link under the
title and changed nothing else. The diff wasn't pushed: it is one example, not a measure of how good the
agent is. That will show in how many of its proposals are approved, changed and sent back.
