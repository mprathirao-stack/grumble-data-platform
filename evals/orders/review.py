import marimo

__generated_with = "0.26.0"
app = marimo.App(width="medium", app_title="Check the order records")


@app.cell
def _():
    import json
    from datetime import UTC, datetime
    from pathlib import Path
    from typing import get_args

    import marimo as mo

    from grumble.orders import documents
    from grumble.orders.schema import Change, Conduct, Law, OrderRecord

    EVALS = Path(__file__).parent
    ORDERS = EVALS.parent.parent / "data" / "raw" / "enforcement-orders"
    sample = json.loads((EVALS / "sample.json").read_text())["orders"]
    notes = json.loads((EVALS / "drafts" / "notes.json").read_text())
    choices = {"laws": get_args(Law), "conduct": get_args(Conduct), "changes": get_args(Change)}
    amounts = ("civil_penalty_usd", "redress_usd", "disgorgement_usd", "term_years")
    return (
        EVALS, ORDERS, OrderRecord, UTC, amounts, choices, datetime, documents, json, mo, notes,
        sample,
    )  # fmt: skip


@app.cell
def _(EVALS, mo, sample):
    saved = mo.state(0)  # bumped after a save, so the progress line and picker refresh
    get_saved, set_saved = saved

    def is_checked(slug: str) -> bool:
        return (EVALS / "reference" / f"{slug}.json").exists()

    return get_saved, is_checked, set_saved


@app.cell
def _(get_saved, is_checked, mo, sample):
    get_saved()
    done = sum(is_checked(o["slug"]) for o in sample)
    options = {
        f"{'✓' if is_checked(o['slug']) else '·'} {o['filed_on'][:4]} {o['company'][:60]}": o["slug"]
        for o in sample
    }
    picker = mo.ui.dropdown(options, value=next(iter(options)), label="Order", full_width=True)
    mo.vstack(
        [
            mo.md(f"## Check the order records\n\n**{done} of {len(sample)}** checked."),
            picker,
        ]
    )
    return (picker,)


@app.cell
def _(EVALS, OrderRecord, is_checked, picker, sample):
    slug = picker.value
    order = next(o for o in sample if o["slug"] == slug)
    source = "reference" if is_checked(slug) else "drafts"
    record = OrderRecord.model_validate_json((EVALS / source / f"{slug}.json").read_text())
    return order, record, slug, source


@app.cell
def _(mo, notes, order, slug, source):
    _flags = notes.get(slug, [])
    mo.vstack(
        [
            mo.md(
                f"### {order['company']}\n\nFiled {order['filed_on']} · {order['pages']} pages · "
                f"[open the order]({order['url']}) · showing the "
                f"{'checked record' if source == 'reference' else 'draft'}"
            ),
            mo.callout(
                mo.md("**The drafter was unsure about:**\n\n" + "\n".join(f"- {n}" for n in _flags)),
                kind="warn",
            )
            if _flags
            else mo.md(""),
        ]
    )
    return


@app.cell
def _(choices, mo, order, record):
    def evidence_table(name: str):
        rows = [
            f"| `{f.value}` | {f.quote.replace('|', '/')} | "
            f"[p. {f.page}]({order['url']}#page={f.page}) |"
            for f in getattr(record, name)
        ]
        if not rows:
            return mo.md("_Nothing drafted._")
        return mo.md("| Value | Quote | Page |\n|---|---|---|\n" + "\n".join(rows))

    picks = mo.ui.dictionary(
        {
            name: mo.ui.multiselect(
                options=list(choices[name]),
                value=[f.value for f in getattr(record, name)],
                label=f"**{name}**: keep, remove or add",
                full_width=True,
            )
            for name in choices
        }
    )
    mo.vstack(
        [
            mo.md("Compare each value with the order (the page links open the PDF there). "
                  "The field guide's rules are in `evals/orders/field-guide.md`."),
            *[mo.vstack([picks[name], evidence_table(name)]) for name in choices],
        ]
    )  # fmt: skip
    return (picks,)


@app.cell
def _(amounts, mo, order, record):
    def shown(name: str) -> str:
        found = getattr(record, name)
        return "" if found is None else str(found.value)

    def quote(name: str) -> str:
        found = getattr(record, name)
        if found is None:
            return "_none drafted_"
        return f"{found.quote} ([p. {found.page}]({order['url']}#page={found.page}))"

    numbers = mo.ui.dictionary(
        {
            name: mo.ui.text(value=shown(name), label=name, placeholder="empty = none stated")
            for name in amounts
        }
    )
    mo.vstack(
        [
            mo.md("**Amounts and term**: whole dollars or years; leave empty when the order states none."),
            *[mo.hstack([numbers[name], mo.md(quote(name))], justify="start") for name in amounts],
        ]
    )
    return (numbers,)


@app.cell
def _(mo):
    save = mo.ui.run_button(label="Save as checked", kind="success")
    save
    return (save,)


@app.cell
def _(
    EVALS, OrderRecord, UTC, amounts, datetime, json, mo, numbers, picks, record, save,
    set_saved, slug,
):  # fmt: skip
    mo.stop(not save.value)

    def keep_or_add(name: str, value):
        """The drafted evidence when the value was kept; an empty quote marks one added in review."""
        drafted = getattr(record, name)
        if isinstance(drafted, list):
            match = next((f for f in drafted if f.value == value), None)
        else:
            match = drafted if drafted is not None and drafted.value == value else None
        return match.model_dump() if match else {"value": value, "quote": "", "page": 1}

    _errors = []
    _data: dict = {name: [keep_or_add(name, v) for v in picks.value[name]] for name in picks.value}
    for _name in amounts:
        _text = numbers.value[_name].replace(",", "").replace("$", "").strip()
        if not _text:
            _data[_name] = None
        elif _text.isdigit():
            _data[_name] = keep_or_add(_name, int(_text))
        else:
            _errors.append(f"{_name}: '{numbers.value[_name]}' is not a whole number")
    mo.stop(bool(_errors), mo.callout(mo.md("\n".join(_errors)), kind="danger"))

    _checked = OrderRecord.model_validate(_data)
    (EVALS / "reference").mkdir(exist_ok=True)
    (EVALS / "reference" / f"{slug}.json").write_text(_checked.model_dump_json(indent=2) + "\n")
    _before = {n: sorted(f.value for f in getattr(record, n)) for n in picks.value}
    _after = {n: sorted(picks.value[n]) for n in picks.value}
    _log = {
        "slug": slug,
        "checked_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "changed": sorted(
            [n for n in _before if _before[n] != _after[n]]
            + [n for n in amounts if (_data[n] or {}).get("value")
               != (None if getattr(record, n) is None else getattr(record, n).value)]
        ),
    }  # fmt: skip
    with (EVALS / "reference" / "review-log.jsonl").open("a") as _f:
        _f.write(json.dumps(_log) + "\n")
    set_saved(lambda n: n + 1)
    mo.callout(mo.md(f"Saved. Changed from the draft: {', '.join(_log['changed']) or 'nothing'}."), kind="success")
    return


if __name__ == "__main__":
    app.run()
