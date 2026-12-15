# Approval desk

Some drafts by a model would lead to an action: open an issue, set a target or change code. Those wait on
the approval desk until a person decides. Weekly reviews and company summaries don't go through it,
because they change nothing and are published once their checks pass.

```bash
CFPB_DATA_DIR=… uv run grumble desk   # prints a link with an access token
```

`CFPB_DATA_DIR` is the data folder whose drafts to show; without it the desk opens the development
folder. The page (`notebooks/desk.py`) shows one draft beside the evidence it came from, with three
choices:

- **Approve** the draft as it is.
- **Save my fix and approve**: change the title or text, and say why.
- **Send back**, with a reason.

## The rules

- A decision belongs to the exact text it was made on, by its hash. If the text changes later, the draft
  waits again.
- If the draft changes while the page is open, the decision is refused and the new text has to be read first.
- `desk.approved()` is the only way for other code to get an approved text. It checks the hash each time.
- A draft already decided can be opened again and changed, with a reason. The earlier decision stays in the log.
- Decisions are added to `data/desk/decisions.jsonl` and never rewritten. A fix keeps the text from before.
- Drafts can quote text from outside, so the page shows them as plain text and never as HTML.

## What goes on it

| Kind | Where it comes from | What approval does |
|---|---|---|
| Incident drafts | `grumble incident`, after a failed run ([incident drafts](incidents.md)) | The status page says a person checked it |
| Product requirement drafts | `grumble prd`, one draft per section ([product requirements](prd-partner.md)) | The section is marked as accepted, or as a person's own words |
| Draft issues | `grumble feedback`, from AI reviewers' and readers' feedback ([feedback](feedback.md)) | `grumble feedback --create` opens the issue on GitHub |
| Proposed code changes | `grumble propose` ([coding agent](coding-agent.md)) | `grumble propose --push` opens a draft pull request |

The [AI quality page](https://grumble.mprathi.com/quality) shows how many drafts of each kind are waiting,
approved, approved with changes and sent back. Titles, texts and reasons stay on the maintainer's machine.
The exception is an incident draft, which is public before anyone checks it: if a person corrects one,
the status page shows their version, and if they send it back, it is removed.
