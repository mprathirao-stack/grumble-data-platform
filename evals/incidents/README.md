# Incident drafts: the cases

Each file in `cases/` is one failed run: the evidence the draft's tools would show (`bundle`), the
cause that was injected (`cause`), how (`how`), and its set:

- `tuning` (10): nine faults injected into the real pipeline by `make_cases.py`, and the real
  scheduled run of 15 December 2026, which failed because the CFPB's bulk file URL answered 404
  (collected from that run's own log and Airflow's task logs, read only). The tools and prompt were
  changed after the first score on these.
- `held-out` (4): faults written after the last change and scored once; nothing was changed after
  seeing their results.

`score.py` drafts each case with the local model and writes `results.json`. The faults and expected
causes were written by Claude, an AI assistant; no person has reviewed them yet. See
[docs/incidents.md](../../docs/incidents.md).
