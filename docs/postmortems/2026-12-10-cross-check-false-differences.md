# 2026-12-10: the cross-check showed 46,000 false differences after the first scheduled run

**Impact:** the site's "Daily pull" section showed 35,991 complaints "missing from one side" and
10,866 "responses that differ", where it had shown 0 and 0. This lasted from the first scheduled
deploy (15:26 UTC) until the fix was released the same day. The data was right; the
comparison was not. Dates still agreed on every complaint, and three data tests warned (by design
they warn, not fail).

## What happened

v0.6.0 started taking a full copy of the bulk file weekly instead of daily, to fit the disk, while
the API pull stayed daily. The first scheduled run compared that day's API pull with the previous
day's file: every complaint published in between counted as "API only", and every response that
changed in between as a difference. With a weekly copy the gap would have grown to a week's worth.

Looking closer with a same-day file turned up two more, smaller causes that had been hidden:

- **2,395 "file only" on the first day of the API window.** The API's date filter starts at midnight
  US Eastern, so the first UTC day is only partly in the pull.
- **163 "API only" spread across the month.** dlt merges each pull into the table and never deletes,
  so complaints an earlier pull returned and the CFPB has since removed stay in it.

## Fix (v0.6.2)

- A same-day copy of the file for the check only (`grumble check`, decision D14).
- Compare only what the newest pull returned, over the days it covers in full.

Result on the real data: 631,341 complaints in both over 29 days; 0 one-sided, 0 dates and 0
responses that differ, and every test passes. A test reproduces the removed-complaint case and
fails without the fix.

## What changes

- A change to one input's schedule is a change to every comparison that reads it: D13's decision
  record now has a follow-up (D14) instead of a footnote.
- The 163 removed complaints are evidence for the findings report's removals section, gathered
  daily instead of weekly; keeping a count of them is a candidate for the report.
