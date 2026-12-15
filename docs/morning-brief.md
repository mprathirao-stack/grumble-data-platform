# Morning brief

The last step of the daily run writes a short list of what needs attention. It is private: it stays in the
data folder, and `grumble desk` shows it at the top of the [approval desk](approval-desk.md). On a quiet
day it says "Nothing needs attention."

```bash
uv run grumble brief                                    # check now and print the list
uv run grumble brief --site https://grumble.mprathi.com  # also check that the last deploy arrived
```

## What gets on the list

| Item | Rule |
|---|---|
| Failed run | The newest run failed; the step is named. Steps after the data is published, such as the copy to the archive, are listed separately |
| Old data | No successful run in the last 30 hours (the [freshness objective](operations.md)) |
| Live site | Its status file can't be read, or is older than the one just made |
| Missing source | The CFPB's bulk file is unavailable |
| Complaint counts | At least 4 of the newest 7 complete days fell outside their forecast range |
| Weekly review | The newest review was held back ([weekly review](weekly-review.md)) |
| Drafts | At least one waits on the approval desk |

No model is involved: each item is a rule in `src/grumble/brief.py`.

## Why 4 days of 7

The [forecast](forecast.md) publishes a range meant to hold 80% of days, so a single day outside it is
normal. Each run saves its forecast in `data/brief/forecasts/`. When a day's count is complete, three weeks
later, it is compared with the newest forecast made before that day. Until enough forecasts are saved, the
brief says that the counts weren't checked.
