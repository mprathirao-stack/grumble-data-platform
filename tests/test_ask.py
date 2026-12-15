"""Ask Grumble (#64): checks on the model's form, the filters and the marking, without a model."""

from grumble import ask


def form(**fields) -> ask.Query:
    return ask.Query.model_validate({"answerable": True, "metrics": ["complaints"], **fields})


def test_filters_the_question_never_names_are_dropped_and_noted():
    notes: list[str] = []
    query = form(
        filters=[
            {"dimension": "company", "values": ["Wells Fargo", "*"]},
            {"dimension": "state", "values": ["TX", "IN"]},
            {"dimension": "product_family", "values": ["Credit reporting"]},
            {"dimension": "submitted_via", "values": ["Web"]},
        ]
    )
    question = "How many complaints about Wells Fargo came from Texas online in 2020?"
    kept = ask.grounded(ask.without_wildcards(query, notes), question, notes)
    assert [(f.dimension, f.values) for f in kept.filters] == [
        ("company", ["Wells Fargo"]),
        ("state", ["TX"]),  # Indiana dropped: "in" is not the state
        ("submitted_via", ["Web"]),
    ]
    assert len(notes) == 3  # the wildcard, Indiana, the product family


def test_filter_values_are_quoted():
    query = form(filters=[{"dimension": "company", "values": ["O'Brien"]}], start="2020-01-01")
    clauses = ask.where(query, {"O'Brien": "O'BRIEN & SONS"})
    assert clauses == [
        "{{ Dimension('company__company_name') }} in ('O''BRIEN & SONS')",
        "{{ TimeDimension('metric_time', 'day') }} >= '2020-01-01'",
    ]


def answer(query: ask.Query, rows: list[dict]) -> ask.Answer:
    return ask.Answer("q", query, rows=rows)


def test_marking_compares_values_and_accepts_ties_at_the_cut_off():
    top = form(group_by=["state"], order_by="complaints", limit=1, descending=False)
    every = [
        {"complaint__state": "AA", "complaints": 1},
        {"complaint__state": "AS", "complaints": 1},
        {"complaint__state": "CA", "complaints": 9},
    ]
    want = answer(top, every[1:2])
    assert ask.mark(answer(top, every[:1]), want, answer(top, every)) == "right"  # a tie
    assert ask.mark(answer(top, every[2:]), want, answer(top, every)) == "wrong"
    plain = form(group_by=["year"])
    rows = [
        {"metric_time__year": "2020", "complaints": 3},
        {"metric_time__year": "2021", "complaints": 4},
    ]
    assert ask.mark(answer(plain, rows[::-1]), answer(plain, rows)) == "right"  # any order
    assert ask.mark(answer(plain, rows[:1]), answer(plain, rows)) == "wrong"
    refuse = ask.Query(answerable=False, reason="no amounts")
    assert ask.mark(answer(refuse, []), answer(refuse, [])) == "rightly_refused"
    assert ask.mark(answer(plain, rows), answer(refuse, [])) == "answered_unanswerable"
    assert ask.mark(answer(refuse, []), answer(plain, rows)) == "refused"
