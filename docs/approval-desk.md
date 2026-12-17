# Approval desk

Some drafts by a model would lead to an action: open an issue, set a target or change code. Those wait on
the approval desk until a person decides. So do the made-up examples on the
[complaints page](complaint-patterns.md). Weekly reviews and company summaries don't go through it,
because they change nothing and are published once their checks pass.

```bash
CFPB_DATA_DIR=… uv run grumble desk   # prints the address and where the password is
```

`CFPB_DATA_DIR` is the data folder whose drafts to show; without it the desk opens the development
folder. The page shows one draft with the evidence it came from, and three choices:

- **Approve** the draft as it is.
- **Edit** it, then save the fix and approve: change the title or text, and say why. The page marks what
  you removed and added.
- **Send back**, saying whether it is wrong or just not wanted, with a reason.

The sections of one requirements document are listed together, in reading order. A fix you have started
is kept while you look at another draft, until the page is closed. There is no way to approve several
drafts at once, because each one is there to be read.

## The public copy

Anyone can try the same page on [the site](https://grumble.mprathi.com/desk) with four made-up drafts.
For someone new to this, the page starts with a draft that really went through the desk and the counts of
decisions so far. Each made-up draft says what it is and what to check, then what its evidence shows once
the visitor has decided. The private desk has no such help.
Decisions there stay in the visitor's browser and nothing is sent. Both pages use the same component
(`web/src/components/grumble/desk.tsx`). Only where the drafts come from differs.

The real desk is a small Python server (`src/grumble/desk_server.py`) on the maintainer's machine. It is
never deployed, so the public site has no sign-in and no way to change a real draft.

- Reading the drafts and deciding on them both need the password, which is asked for again after 12 hours.
- The password is in `desk/password` in the data folder, readable by that user only. It is made the first
  time, and you can write your own there. Restart the desk to use it.
- It opens on this machine only, unless `--host` names another private address. The connection is plain
  HTTP, so use an address on an encrypted network such as a VPN.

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
