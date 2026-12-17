# Incident drafts

When the daily run fails, someone has to work out why before they can fix it. The run's last step
of the day, `grumble incident`, does that first pass: a local open model looks at the evidence with
tools that can only read, and writes a draft of the likely cause for the
[status page](https://grumble.mprathi.com/status). Every statement in the draft shows the log lines
it came from, so a reader can check it in seconds, and the page says plainly that nobody has
confirmed it yet (#77).

## What the model can look at

The model gets the run id and the step that failed, and seven tools (`src/grumble/incident.py`):

| Tool | What it returns |
|---|---|
| `run_steps` | Every step attempt in the run's log: when, how long, and its error; and a line when the failed step recorded no result at all, as when a process is killed |
| `step_output` | The last 60 lines of one step's output, from Airflow's task log: where the traceback is |
| `dbt_failures` | When the last dbt build finished, and the models and data tests that errored or failed in it |
| `stored_copies` | The copies of the bulk file in the lake and the same-day check copy, with their complaint counts |
| `previous_runs` | The seven runs before this one and how each ended |
| `source_status` | Whether the CFPB's bulk file and search API answer right now |
| `disk_space` | Free disk and the data folder's size |

None of them can change anything: there is no tool to rerun a step, edit a file or deploy. Local
folder names and terminal colour codes are taken out of every line before the model sees it, since
the lines end up on a public page.

Each line a tool returns starts with an id, such as `[out:check:21]` or `[src:bulk_file]`. The model
calls tools until it has seen enough, at most 8 calls, then fills in a form:
- **cause**, one of a fixed list: source unavailable, source changed shape, short or empty file,
  duplicate data, data test failed, out of disk, out of memory, credentials, code error, unknown;
- a sentence on what probably happened, with the ids of the lines that support it;
- up to five claims, each with its ids;
- up to three things to check next.

## What gets through

The draft is checked before it is kept:
- **A citation must be a line the model was shown.** A claim citing an id it never saw, or citing
  nothing, is removed.
- **A number must be in the lines it cites.** "The copy has 5,000 complaints" is removed unless one
  of its cited lines says 5,000. Counting is the model's own work and can't be checked against a
  line, so a sentence like "7 models ran out of memory" is removed even when it happens to be right.
- **A cause stands on its evidence.** With no valid citation it becomes "unknown"; when only its
  sentence fails the number check, the cause and its lines are kept and the sentence is dropped.

The status page shows the draft under the failed run, closed until clicked, with each claim's lines
beneath it and the number of claims removed. A failed run with no draft (the model wasn't running, or
the run is older than this feature) shows the error alone, as before.

The step runs after `status` and before `deploy`, so a draft reaches the public page with the same
deploy that shows the failure. It does nothing after a good run, skips quietly when no model
answers, and never fails the run itself.

## How well it works

The test set is 14 failed runs (`evals/incidents/`). One is real: the scheduled run of 15 December
2026, which failed because the CFPB's bulk file URL answered 404. The other 13 are faults injected on
purpose into the real pipeline, each in a throwaway data folder. The step that fails is the real
`grumble` command, run as its own process, and its output is kept as Airflow keeps it. One of them,
a build killed from outside with exit code 137 and no error message, reproduces the
[2026-12-10 postmortem](postmortems/2026-12-10-warehouse-build-killed.md). The cause written for
each case is the one that was injected.

| Set | Cases | Right cause | Claims kept |
|---|---|---|---|
| Tuning: 9 injected faults and the real run | 10 | 10 | 47 of 50 |
| Held out: 4 faults made after the last change | 4 | 4 | 19 of 20 |

The first run on the tuning set got 7 of 10. The three misses led to three changes, none written for
one case alone:
- "out of disk" and "out of memory" shared a line in the cause list, and the model picked the wrong
  half while its own sentence said memory: they are now two lines;
- a build killed mid-step records no result, and the model read the run log as "every step ok": the
  `run_steps` tool now says when the failed step recorded nothing;
- the tools couldn't see the same-day check copy, the file that was cut off: `stored_copies` now
  lists it.

Then the four held-out faults were written (a download timeout, a renamed API field, a disk filling
up during the enforcement step, a bug in the report) and scored once, with nothing changed after.

**What this does and doesn't show.** The model is Qwen4-35B-A3B, a local open model, at temperature 0. The
cases are small and each has one clear cause, while a real failure can have two at once or none
that the logs show. Four held-out cases are too few to estimate an error rate; they show the changes
weren't fitted to the tuning cases alone. The second postmortem, false differences in the
cross-check, came from code that has since been replaced and is not reproduced. The expected causes
were written by Claude, an AI assistant, who also injected the faults; no person has reviewed them yet.

To score again: `uv run python evals/incidents/score.py` (needs the local model); to remake the cases:
`uv run python evals/incidents/make_cases.py`.
