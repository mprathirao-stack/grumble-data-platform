"""Enforcement actions: parsing the CFPB's pages, finding the amounts ordered, fetching and loading.

The fixtures are real CFPB pages (public domain), trimmed to their main content.
"""

from datetime import UTC, date, datetime
from pathlib import Path

import duckdb
import httpx
import pytest

from grumble.ingest import enforcement
from grumble.ingest.enforcement import Amount

FIXTURES = Path(__file__).parent / "fixtures" / "enforcement"
NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


def page(name: str) -> str:
    return (FIXTURES / f"{name}.html").read_text()


# --- the index ---------------------------------------------------------------------------------


def test_an_index_page_lists_its_actions_and_says_whether_there_is_another() -> None:
    slugs, more = enforcement.parse_index(page("index-1"))
    assert len(slugs) == 25
    assert slugs[:2] == ["synapse-financial-technologies-inc", "wise-us-inc"]
    assert more


def test_the_last_index_page_has_no_next_page() -> None:
    slugs, more = enforcement.parse_index(page("index-16"))
    assert len(slugs) == 11
    assert "genworth-mortgage-insurance-corporation" in slugs
    assert not more


# --- one action --------------------------------------------------------------------------------


def test_an_action_page_gives_its_details() -> None:
    action = enforcement.parse_action(page("fay-servicing-llc-2024"), "fay-servicing-llc-2024", NOW)
    assert action.company == "Fay Servicing, LLC"
    assert action.filed_on == date(2024, 8, 21)
    assert action.forum == "Administrative Proceeding"
    assert action.docket_number == "2024-CFPB-0007"
    assert action.court is None
    assert action.status == "Expired/Terminated/Dismissed"
    assert action.products == ["Mortgage Servicing"]
    assert [d.title for d in action.documents] == [
        "Consent Order",
        "Stipulation",
        "Order Terminating the Consent Order",
    ]
    assert (
        action.url == "https://www.consumerfinance.gov/enforcement/actions/fay-servicing-llc-2024/"
    )


def test_a_court_case_names_its_court_and_every_product() -> None:
    action = enforcement.parse_action(page("acima-allred"), "acima-allred", NOW)
    assert action.forum == "Civil Action"
    assert action.court == "U.S. District Court for the District of Utah"
    assert action.docket_number == "2:24-cv-00525"
    assert "Furnishing" in action.products
    assert len(action.products) >= 3


def test_a_page_without_action_details_is_refused() -> None:
    with pytest.raises(ValueError, match="no action details"):
        enforcement.parse_action("<html><main><p>Not found</p></main></html>", "x", NOW)


# --- amounts -----------------------------------------------------------------------------------


def test_amounts_are_read_in_either_word_order_and_counted_once() -> None:
    action = enforcement.parse_action(page("fay-servicing-llc-2024"), "fay-servicing-llc-2024", NOW)
    # the termination paragraph repeats the $2M penalty and the $3M redress: each counts once
    assert action.total("civil_penalty") == 2_000_000
    assert action.total("redress") == 3_000_000


def test_figures_that_are_not_payments_and_link_titles_are_not_counted() -> None:
    action = enforcement.parse_action(
        page("wells-fargo-bank-na-2022"), "wells-fargo-bank-na-2022", NOW
    )
    assert action.total("redress") == 2_000_000_000
    assert action.total("civil_penalty") == 1_700_000_000
    # "$1.8 trillion in assets" is kept as context, not as money ordered
    assert all(a.usd < 1e12 for a in action.amounts if a.kind != "other")
    # the press release link "Pay $3.7 Billion" is a link title, not body text
    assert all(a.usd != 3_700_000_000 for a in action.amounts)


def test_an_action_that_ordered_no_money_has_no_payments() -> None:
    action = enforcement.parse_action(page("acima-allred"), "acima-allred", NOW)
    assert action.total("civil_penalty") == 0
    assert action.total("redress") == 0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("to pay a $1,250,000 civil money penalty.", [("civil_penalty", 1_250_000)]),
        ("pay $5.5 million in restitution to consumers.", [("redress", 5_500_000)]),
        ("refunds of $700,000 to borrowers.", [("redress", 700_000)]),
        ("pay more than $15 million in penalties to the CFPB.", [("civil_penalty", 15_000_000)]),
        ("disgorge $2 million in profits.", [("disgorgement", 2_000_000)]),
        ("to invest $2 million in its compliance systems.", [("other", 2_000_000)]),
        (
            "$10 million in redress and a $3 million penalty.",
            [("redress", 10_000_000), ("civil_penalty", 3_000_000)],
        ),
        ("No money was ordered.", []),
        (
            "a $10,000,000 civil money penalty and $32,627,689 in consumer relief.",
            [("civil_penalty", 10_000_000), ("redress", 32_627_689)],
        ),
        (
            "pay full restitution and a $100 million fine to the CFPB.",
            [("civil_penalty", 100_000_000)],
        ),
        (
            "pay civil money penalties of $64,235 and $100,000, respectively.",
            [("civil_penalty", 64_235), ("civil_penalty", 100_000)],
        ),
        (
            "a $148 million civil money penalty, and imposes broad injunctive relief.",
            [("civil_penalty", 148_000_000)],
        ),
    ],
)
def test_find_amounts(text: str, expected: list[tuple[str, int]]) -> None:
    assert [(a.kind, a.usd) for a in enforcement.find_amounts(text)] == expected


def test_suspended_said_before_an_amount_is_about_that_amount() -> None:
    paid, waived = enforcement.find_amounts(
        "The dealer will pay $700,000 in restitution to consumers, with a suspended civil penalty"
        " of $100,000."
    )
    assert (paid.kind, paid.usd, paid.suspended) == ("redress", 700_000, False)
    assert (waived.kind, waived.usd, waived.suspended) == ("civil_penalty", 100_000, True)
    judgment, penalty = enforcement.find_amounts(
        "The order imposes a suspended judgment for redress of $3 million and imposes a civil money"
        " penalty of $40,000."
    )
    assert (judgment.usd, judgment.suspended) == (3_000_000, True)
    assert (penalty.usd, penalty.suspended) == (40_000, False)


def test_the_comma_after_an_amount_is_not_part_of_it() -> None:
    [amount] = enforcement.find_amounts(
        "It imposes a judgment for redress of $30,457,853, to be suspended upon payment of the"
        " civil money penalties."
    )
    assert (amount.kind, amount.usd, amount.suspended) == ("redress", 30_457_853, True)


def test_a_stray_space_inside_an_amount_is_read_through() -> None:
    [amount] = enforcement.find_amounts(
        "Each defendant is to pay the Bureau $111,135, 620 in civil money penalties."
    )
    assert (amount.kind, amount.usd) == ("civil_penalty", 111_135_620)


def test_a_suspended_judgment_is_marked_so_it_is_not_counted_as_paid() -> None:
    text = (
        "The order imposes a $6,618,000 judgment for redress, which amount is suspended based on"
        " a demonstrated inability to pay, and also requires the defendants to pay $950,000 in"
        " civil money penalties."
    )
    redress, penalty = enforcement.find_amounts(text)
    assert (redress.kind, redress.usd, redress.suspended) == ("redress", 6_618_000, True)
    assert (penalty.kind, penalty.usd, penalty.suspended) == ("civil_penalty", 950_000, False)


def test_an_action_brought_in_two_forums_lists_both() -> None:
    html = page("fay-servicing-llc-2024").replace(
        "<span>Administrative Proceeding</span>",
        "<span>Administrative Proceeding</span></li>"
        '<li class="m-list__item"><span>Civil Action</span>',
    )
    action = enforcement.parse_action(html, "fay-servicing-llc-2024", NOW)
    assert action.forum == "Administrative Proceeding; Civil Action"


def test_each_amount_keeps_the_sentence_it_came_from() -> None:
    [amount] = enforcement.find_amounts("First sentence. Then pay a $1 million penalty. Last one.")
    sentence = "Then pay a $1 million penalty."
    assert amount == Amount(kind="civil_penalty", usd=1_000_000, suspended=False, sentence=sentence)


# --- fetching ----------------------------------------------------------------------------------


ACTIONS = [
    "fay-servicing-llc-2024",
    "genworth-mortgage-insurance-corporation",
    "acima-allred",
    "wells-fargo-bank-na-2022",
]
LAST_PAGE = (
    "<main>"
    + "".join(
        f'<article><a href="/enforcement/actions/{slug}/">{slug}</a></article>' for slug in ACTIONS
    )
    + "</main>"
)


def fake_site(requests: list[str]) -> httpx.Client:
    """The real first index page, then a last page listing the four fixture actions.

    Only the fixture actions have pages; the other 25 listed actions answer 404.
    """
    index = {"1": page("index-1"), "2": LAST_PAGE}
    slugs = set(ACTIONS)

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(str(request.url))
        path = request.url.path.strip("/").split("/")
        if path == ["enforcement", "actions"]:
            return httpx.Response(200, text=index.get(request.url.params.get("page", "1"), ""))
        if len(path) == 3 and path[2] in slugs:
            return httpx.Response(200, text=page(path[2]))
        return httpx.Response(404, text="<html><main>Not found</main></html>")

    return httpx.Client(transport=httpx.MockTransport(handle), base_url=enforcement.SITE)


def test_fetch_reads_every_index_page_and_every_action_and_records_the_misses(
    tmp_path: Path,
) -> None:
    requests: list[str] = []
    result = enforcement.fetch(tmp_path, fake_site(requests), now=NOW, pause=0)
    assert result is not None
    assert result.listed == 29  # 25 + 4
    assert result.parsed == 4
    assert len(result.missing) == 25  # listed, but the page was not found: recorded, not fatal
    assert sum("/enforcement/actions/?" in r or r.endswith("/actions/") for r in requests) == 2
    lines = (tmp_path / "2026-12-10" / "actions.jsonl").read_text().splitlines()
    assert len(lines) == 4


def test_fetch_skips_when_the_last_copy_is_recent(tmp_path: Path) -> None:
    requests: list[str] = []
    enforcement.fetch(tmp_path, fake_site(requests), now=NOW, pause=0)
    before = len(requests)
    later = datetime(2026, 12, 14, tzinfo=UTC)
    again = enforcement.fetch(tmp_path, fake_site(requests), now=later, pause=0, every_days=7)
    assert again is None
    assert len(requests) == before


def test_fetch_stops_when_the_site_lists_far_fewer_actions_than_last_time(tmp_path: Path) -> None:
    (tmp_path / "2026-12-01").mkdir()
    (tmp_path / "2026-12-01" / "actions.jsonl").write_text("{}\n" * 300)
    with pytest.raises(RuntimeError, match="listed 29 actions, the last copy had 300"):
        enforcement.fetch(tmp_path, fake_site([]), now=NOW, pause=0)


# --- loading -----------------------------------------------------------------------------------


def test_load_puts_the_newest_copy_in_the_warehouse_with_nested_fields(tmp_path: Path) -> None:
    enforcement.fetch(tmp_path / "bronze", fake_site([]), now=NOW, pause=0)
    warehouse = tmp_path / "warehouse.duckdb"
    assert enforcement.load(tmp_path / "bronze", warehouse) == 4
    with duckdb.connect(str(warehouse)) as con:
        rows = con.execute(
            "select slug, filed_on, len(products), len(amounts) from bronze_enforcement.actions"
            " order by slug"
        ).fetchall()
    fay = rows[1]
    assert fay[0] == "fay-servicing-llc-2024"
    assert fay[1] == date(2024, 8, 21)
    assert fay[2] == 1  # one product
    assert fay[3] >= 2  # the penalty and the redress, with their sentences


def test_reparse_reads_the_saved_pages_again_without_fetching(tmp_path: Path) -> None:
    got = enforcement.fetch(tmp_path, fake_site([]), now=NOW, pause=0)
    assert got is not None
    (got.folder / "actions.jsonl").write_text("")  # as if parsed by an older, broken parser
    assert enforcement.reparse(got.folder) == 4
    fay = next(a for a in enforcement.read(got.folder) if a.slug == "fay-servicing-llc-2024")
    assert fay.total("redress") == 3_000_000
    assert fay.fetched_at.date() == NOW.date()
