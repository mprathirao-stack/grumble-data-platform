# Enforcement-action themes: the checked actions

`checked.csv` holds 120 enforcement actions, each with the themes `grumble themes` gave it and a
verdict from reading the action's summary:

- `first`: the first theme is right;
- `second`: the second theme is right and the first is not;
- `unclear`: the summary doesn't say what the company did;
- `wrong`: neither theme is right (the note says what would be).

The `tuning` sample (60 actions) was read with the first version of the codebook, and the
descriptions were revised after it. The `held-out` sample (60 other actions, drawn afterwards) was
not used to change anything; `grumble themes` scores itself against it and flags any action
whose themes have changed since it was read.

The verdicts were made by Claude, an AI assistant, from the CFPB's published summaries. No person
has reviewed them yet. See [docs/themes.md](../../docs/themes.md).

Columns: `sample`, `slug` (the action's id on the CFPB site), `theme`, `second_theme`, `verdict`,
`note`.
