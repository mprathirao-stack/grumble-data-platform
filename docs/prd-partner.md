# Product requirement drafts

`grumble prd` drafts the product requirements (PRD) for one GitHub issue with a local open model. A person
accepts, rewrites or sends back each section on the [approval desk](approval-desk.md). Until then the
section is marked as an AI draft that nobody has accepted.

```bash
uv run grumble prd 132            # draft the sections and put them on the desk
uv run grumble desk               # decide on each one
uv run grumble prd 132 --render   # write docs/prds/132.md as it stands
```

## What the model gets and what it may write

The model reads the issue, the [one-pager](one-pager.md), the [roadmap](roadmap.md) and the
[decision log](decisions.md), split at their headings. It drafts seven sections: problem, users, in scope,
not in scope, targets, risks and open questions.

Code checks every statement before it reaches the desk:

- A statement with a source must quote it word for word. The desk
  names and links the source, and shows the whole sentences the quote was cut from.
- A number must be in the quote.
- A statement without a source is labelled as the model's suggestion and can't contain a number.
- The problem and users sections can't contain suggestions.

A statement that fails is dropped, and the command says why. Only issues opened by the repository's owner
are used, because anyone can open an issue on a public repository.

## What a person does

- **Targets.** The model gives a number only if a source has it. Otherwise the draft says a person has to
  set the target. To change a target later, open the decided draft again; the desk asks for a reason, and
  the document lists it.
- **Sent back.** Running the command again redrafts only the sections that were sent back, with the reason.
  Sections that are waiting or accepted are left alone.

The checks show that a quote is real, not that the statement follows from it. Nothing here has been scored
on a test set, and the [AI quality page](https://grumble.mprathi.com/quality) says so.
