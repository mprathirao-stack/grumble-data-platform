import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", app_title="Approval desk")


@app.cell
def _():
    from datetime import UTC, datetime

    import marimo as mo

    from grumble import brief, desk, paths

    return UTC, brief, datetime, desk, mo, paths


@app.cell
def _(mo):
    version, set_version = mo.state(0)  # goes up after each decision, so the lists are read again
    message, set_message = mo.state("")
    return message, set_message, set_version, version


@app.cell
def _(mo):
    decided = mo.ui.checkbox(label="Also show drafts already decided, to change one")
    return (decided,)


@app.cell
def _(UTC, brief, datetime, decided, desk, message, mo, paths, version):
    version()
    desk.add_incidents(paths.DATA_DIR)
    waiting = desk.waiting(paths.DATA_DIR)
    shown = {
        f"{desk.KINDS[d['kind']]}, {d['state']}: {d['title']} ({d['id']})": d
        for d in (desk.drafts(paths.DATA_DIR) if decided.value else waiting)
    }
    pick = mo.ui.dropdown(
        options=shown, value=next(iter(shown), None), label="Draft", full_width=True
    )
    mo.vstack(
        [
            mo.md("# Approval desk"),
            mo.plain_text(brief.text(paths.DATA_DIR, datetime.now(UTC))),
            mo.md(
                f"{len(waiting)} waiting. Nothing a model drafts here is acted on until you decide."
            ),
            mo.plain_text(message()),
            decided,
            pick if shown else mo.md("No drafts need a decision."),
        ]
    )
    return (pick,)


@app.cell
def _(mo, pick):
    # Drafts and evidence can quote text from outside, so they are only ever shown as plain text.
    mo.stop(pick.value is None)
    draft = pick.value
    title = mo.ui.text(value=draft["title"], label="Title", full_width=True)
    text = mo.ui.text_area(value=draft["text"], label="Draft", rows=14, full_width=True)
    reason = mo.ui.text_area(label="Reason (needed to fix or send back)", rows=3, full_width=True)
    wrong = mo.ui.checkbox(label="Sending back because it is wrong, not just unwanted")
    evidence = "\n\n".join(draft["evidence"]) or "This draft came with no evidence."
    mo.vstack(
        [
            mo.plain_text(f"Written by {draft['model']} on {draft['drafted_at'][:10]}"),
            mo.hstack(
                [
                    mo.vstack([title, text, reason, wrong]),
                    mo.vstack([mo.md("**Evidence**"), mo.plain_text(evidence)]),
                ],
                widths="equal",
                gap=2,
            ),
        ]
    )
    return draft, reason, text, title, wrong


@app.cell
def _(UTC, datetime, desk, draft, mo, paths, reason, set_message, set_version, text, title, wrong):
    def decide(decision):
        def on_click(_):
            try:
                if decision == desk.APPROVED and (title.value, text.value) != (
                    draft["title"],
                    draft["text"],
                ):
                    raise ValueError("You edited the text. Use “Save my fix and approve”.")
                desk.decide(
                    paths.DATA_DIR,
                    draft["id"],
                    desk.sha(draft["title"], draft["text"]),
                    decision,
                    datetime.now(UTC),
                    reason=reason.value,
                    title=title.value,
                    text=text.value,
                    wrong=wrong.value,
                )
            except ValueError as error:
                set_problem(str(error))
                return
            set_message(f"Recorded: {decision}, {draft['title']}")
            set_version(lambda n: n + 1)

        return on_click

    get_problem, set_problem = mo.state("")
    # each button needs its own name: marimo drops the click handler of an unnamed one
    approve = mo.ui.button(label="Approve", kind="success", on_click=decide(desk.APPROVED))
    fix = mo.ui.button(label="Save my fix and approve", on_click=decide(desk.CHANGED))
    send_back = mo.ui.button(label="Send back", kind="danger", on_click=decide(desk.SENT_BACK))
    mo.hstack([approve, fix, send_back], justify="start")
    return approve, fix, get_problem, send_back


@app.cell
def _(get_problem, mo):
    mo.callout(mo.plain_text(get_problem()), kind="warn") if get_problem() else None
    return


if __name__ == "__main__":
    app.run()
