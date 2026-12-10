# 2026-12-10: the warehouse build was killed for running out of memory

**Impact:** none on the public site. A local rebuild before release v0.5.0 failed three times;
the release waited until it was fixed.

## What happened

- `dbt build` stopped at step 56 of 61 with no error message, only a warning about leaked semaphores.
- Run again, it exited with code 137: the process had been killed from outside, the signature of the
  operating system's out-of-memory killer.
- The machine has 121 GB of memory, of which about 87 GB was in use by other long-running
  processes. DuckDB's default memory limit is 80% of the machine's memory (97 GB here) and takes no
  account of what else is running, so the heaviest models (`dim_complaint_history`,
  `agg_snapshot_changes`) reached for memory that wasn't there.

## Fix

The dbt profile now gives DuckDB a fixed limit, 16 GB by default (`GRUMBLE_DUCKDB_MEMORY`). Beyond it,
DuckDB spills to disk instead of being killed. All 61 nodes pass.

**The cost:** the build went from about 17 seconds to about 2 minutes (1 min 54 s at 16 GB; 2 min 15 s
at 8 GB), most of it in the two history models.

## What went well

The publish step refused to run on the half-finished build's results: it checks that
`run_results.json` was written by `dbt build` (added in v0.3.1 after a stale file showed 0 of 46
tests on the site).

## What changes

- The scheduled run (v0.6.0) checks free disk before starting, since spilling now uses disk.
- Storing only the changes between copies of the file, instead of every complaint in every copy,
  would shrink the history models' work; it is the next storage change.
