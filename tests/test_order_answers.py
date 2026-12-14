"""Cited answers from the enforcement orders (#76): the model's reply, citations and the scoring.
A fake model stands in, so no model is needed."""

import json

import httpx

from grumble.orders import answer
from grumble.orders.search import Found

PASSAGES = [
    Found(7, "acme", 7, "Respondent must pay a civil money penalty of $40,000 to the Bureau."),
    Found(9, "other", 3, "Respondent must pay a civil money penalty of $1,000,000."),
]
SPEC = {"answerable": True, "slug": "acme", "must_include": ["$40,000"], "also_accept": {}}


def fake_model(reply: dict) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        sent = json.loads(request.content)
        assert "[7] (order acme, page 7)" in sent["messages"][1]["content"]  # passages are numbered
        content = json.dumps(reply)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return httpx.Client(base_url="http://model/v1", transport=httpx.MockTransport(handler))


def ask(reply: dict) -> answer.Answer:
    with fake_model(reply) as client:
        return answer.ask(client, "m", "system", "What penalty did Acme pay?", PASSAGES)


def test_a_right_answer_citing_the_passage_that_states_it_is_right_and_supported():
    a = ask({"answer": "Acme must pay a $40,000 penalty.", "not_in_orders": False, "cited": [7]})
    marked = answer.mark(a, SPEC)
    assert marked.right and marked.supported and marked.cites_the_order


def test_a_right_answer_citing_the_wrong_passage_is_right_but_not_supported():
    a = ask({"answer": "Acme paid $40,000.", "not_in_orders": False, "cited": [9]})
    marked = answer.mark(a, SPEC)
    assert marked.right and not marked.supported and not marked.cites_the_order


def test_invented_passage_ids_are_dropped_from_the_citations():
    a = ask({"answer": "Acme paid $40,000.", "not_in_orders": False, "cited": [7, 99]})
    assert [p.passage_id for p in a.cited] == [7]


def test_facts_match_despite_case_spacing_and_punctuation_and_other_forms_count():
    assert answer.contains("a penalty of $40 000", "$40,000", [])
    assert answer.contains("five years", "5 years", ["five years"])
    assert not answer.contains("a penalty of $4,000", "$40,000", [])


def test_saying_not_in_the_orders_is_right_only_when_the_orders_do_not_answer():
    a = ask({"answer": "", "not_in_orders": True, "cited": []})
    assert answer.mark(a, {"answerable": False}).right
    wrongly = answer.mark(a, SPEC)
    assert not wrongly.right and wrongly.refused


def test_the_summary_separates_answerable_and_unanswerable_questions():
    right = answer.Marked(True, True, True, False)
    refused = answer.Marked(False, False, False, True)
    result = answer.summary([(SPEC, right), (SPEC, refused), ({"answerable": False}, refused)])
    assert result["answerable"] == {
        "count": 2,
        "right": 0.5,
        "right_and_supported": 0.5,
        "cites_the_order": 0.5,
        "wrongly_refused": 1,
    }
    assert result["not_answerable"] == {"count": 1, "said_not_in_orders": 1.0}
