"""Reading the enforcement orders (#62): choosing the document, the sample, the evidence rule,
scoring and the verifier's bookkeeping. No model or network is used."""

import json

import httpx
import pytest

from grumble.orders import documents, evidence, score, verify
from grumble.orders.schema import OrderRecord


def action(slug: str, filed_on: str, *titles: str) -> dict:
    docs = [
        {"title": t, "url": f"https://example.org/{slug}/{i}.pdf"} for i, t in enumerate(titles)
    ]
    return {"slug": slug, "company": slug.title(), "filed_on": filed_on, "documents": docs}


def record(**fields) -> OrderRecord:
    empty = {"laws": [], "conduct": [], "changes": [], "civil_penalty_usd": None,
             "redress_usd": None, "disgorgement_usd": None, "term_years": None}  # fmt: skip
    return OrderRecord.model_validate(empty | fields)


PAGES = [
    "UNITED STATES OF AMERICA CONSUMER FINANCIAL PROTECTION BUREAU",
    "Respondent violated the Truth in Lending Act, 15 U.S.C. 1638, by failing to disclose the APR.",
    "Respondent must pay a civil money penalty of $40,000 to the Bureau.",
]


def test_the_consent_order_is_chosen_over_other_documents():
    a = action(
        "acme",
        "2020-01-02",
        "Complaint",
        "Stipulation",
        "Consent Order",
        "Order terminating consent order",
    )
    chosen = documents.choose_order(a)
    assert chosen is not None and chosen.title == "Consent Order"


def test_terminations_dismissals_and_complaints_are_never_the_order():
    a = action(
        "acme", "2025-01-14", "Complaint", "Order Acknowledging Notice of Dismissal with Prejudice"
    )
    assert documents.choose_order(a) is None


def test_a_stipulated_judgment_is_used_when_there_is_no_consent_order():
    a = action("acme", "2016-03-01", "Complaint", "Stipulated Final Judgment and Order")
    chosen = documents.choose_order(a)
    assert chosen is not None and chosen.title == "Stipulated Final Judgment and Order"


def test_the_draw_takes_each_year_in_turn_and_never_changes():
    orders = [
        documents.choose_order(action(f"c{i}", f"{2013 + i % 3}-05-01", "Consent order"))
        for i in range(9)
    ]
    orders = [o for o in orders if o]
    first = documents.draw_order(orders)
    assert [o.filed_on[:4] for o in first[:3]] == ["2013", "2014", "2015"]
    assert documents.draw_order(orders) == first  # seeded
    assert sorted(o.slug for o in first) == sorted(o.slug for o in orders)


def test_scanned_or_short_documents_are_not_readable():
    assert not documents.is_readable(["x" * 600] * 3)  # too short to be the order
    assert not documents.is_readable([""] * 20)  # no text layer
    assert documents.is_readable(["x" * 600] * 10)


def test_a_quote_counts_despite_pdf_spacing_and_can_run_onto_the_next_page():
    found = evidence.Evidence(quote="Truth  in Lend ing Act", page=2)
    assert evidence.quote_found(PAGES, found)
    across = evidence.Evidence(quote="disclose the APR. Respondent must pay", page=2)
    assert evidence.quote_found(PAGES, across)


def test_an_invented_quote_or_a_wrong_page_goes_to_review():
    r = record(
        laws=[{"value": "TILA", "quote": "violated the Truth in Lending Act", "page": 2}],
        civil_penalty_usd={"value": 40000, "quote": "civil money penalty of $40,000", "page": 1},
        conduct=[{"value": "unlawful_fees", "quote": "charged illegal fees", "page": 2}],
    )
    assert evidence.unsupported(r, PAGES) == ["conduct: unlawful_fees", "civil_penalty_usd: 40000"]


def test_lists_are_scored_as_sets_and_amounts_exactly():
    reference = record(
        laws=[{"value": "TILA", "quote": "Truth in Lending Act", "page": 2},
              {"value": "CFPA", "quote": "x", "page": 1}],
        civil_penalty_usd={"value": 40000, "quote": "$40,000", "page": 3},
    )  # fmt: skip
    model = record(
        laws=[{"value": "TILA", "quote": "Truth in Lending Act", "page": 2},
              {"value": "FCRA", "quote": "made up", "page": 2}],
        civil_penalty_usd={"value": 4000, "quote": "$40,000", "page": 3},
    )  # fmt: skip
    total = score.Score()
    score.add(total, model, reference, PAGES)
    laws = total.summary()["lists"]["laws"]
    assert (laws["right"], laws["extra"], laws["missed"]) == (1, 1, 1)
    assert laws["precision"] == 0.5 and laws["recall"] == 0.5
    assert total.summary()["values"]["civil_penalty_usd"] == 0.0
    assert total.summary()["values"]["term_years"] == 1.0  # both empty counts as right
    # the invented FCRA quote went to review and was wrong; TILA and the penalty were kept
    assert total.summary()["evidence"]["sent_to_review"] == 1
    assert total.summary()["evidence"]["right_when_sent_to_review"] == 0.0


def test_verification_reports_what_was_published_and_what_was_held_back():
    result = score.verification([(True, True), (True, False), (False, False), (False, True)])
    assert result["published"] == 2 and result["right_when_published"] == 0.5
    assert result["right_values_held_back"] == 1 and result["wrong_values_published"] == 1


def fake_verifier(supported: bool) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        content = json.dumps({"supported": supported, "reason": "checked"})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return httpx.Client(base_url="http://verifier/v1", transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("supported", [True, False])
def test_a_value_is_verified_only_when_its_quote_is_found_and_the_verifier_agrees(supported: bool):
    r = record(
        laws=[{"value": "TILA", "quote": "Truth in Lending Act", "page": 2}],
        conduct=[{"value": "unlawful_fees", "quote": "charged illegal fees", "page": 2}],
    )
    with fake_verifier(supported) as client:
        out = verify.verify(client, "guide", {"acme": r}, {"acme": PAGES})["acme"]
    tila, fees = out
    assert tila["quote_found"] and tila["verified"] is supported
    assert not fees["quote_found"] and not fees["verified"]  # never sent to the verifier
    assert fees["reason"] == "quote not found in the order"


def test_a_busy_machine_refuses_and_nothing_is_started(monkeypatch: pytest.MonkeyPatch):
    def busy(*args, **kwargs) -> httpx.Response:
        return httpx.Response(200, json={"busy": True, "steps": ["refused: in use"]})

    monkeypatch.setattr(httpx, "post", busy)
    with pytest.raises(verify.BoxBusy, match="in use"):
        verify.Box("http://machine").start()


def test_a_reading_is_reused_only_for_the_same_document_prompt_and_model(tmp_path):
    from grumble.orders import library

    (tmp_path / "acme").mkdir()
    (tmp_path / "acme" / "meta.json").write_text(json.dumps({"sha256": "abc"}))
    key = library.key_for(tmp_path, "acme", "prompt-1", "qwen")
    assert library.stored(tmp_path, "acme", key) is None
    library.store(tmp_path, "acme", key, record(), 12.0)
    assert library.stored(tmp_path, "acme", key) == record()
    # a new prompt, model or a replaced PDF means a new reading
    assert library.stored(tmp_path, "acme", library.ReadingKey("abc", "prompt-2", "qwen")) is None
    assert library.stored(tmp_path, "acme", library.ReadingKey("abc", "prompt-1", "gemma")) is None
    assert library.stored(tmp_path, "acme", library.ReadingKey("xyz", "prompt-1", "qwen")) is None


def test_the_verifier_is_asked_again_after_a_server_error(monkeypatch):
    monkeypatch.setattr(verify.time, "sleep", lambda _s: None)
    answers = iter([500, 502, 200])

    def reply(_request: httpx.Request) -> httpx.Response:
        code = next(answers)
        body = {"choices": [{"message": {"content": '{"supported": true, "reason": "ok"}'}}]}
        return httpx.Response(code, json=body if code == 200 else {})

    with httpx.Client(transport=httpx.MockTransport(reply), base_url="http://box") as client:
        assert verify._post(client, {}).status_code == 200


def test_the_verifier_gives_up_after_its_retries(monkeypatch):
    monkeypatch.setattr(verify.time, "sleep", lambda _s: None)
    with (
        httpx.Client(
            transport=httpx.MockTransport(lambda _r: httpx.Response(500)), base_url="http://box"
        ) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        verify._post(client, {})
