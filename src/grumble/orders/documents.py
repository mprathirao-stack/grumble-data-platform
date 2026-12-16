"""The order behind each enforcement action: which PDF it is, a local copy, and its text by page.

An action page links several documents (the complaint, a stipulation, the order, sometimes a
termination). The order is the document that says what the company must do and pay, so it is the
one read: a consent order first, then a stipulated or final judgment, then any other order that
does not end or change an earlier one.
"""

import hashlib
import json
import random
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import httpx
from pypdf import PdfReader

from grumble.ingest.bulk import USER_AGENT

PAUSE_SECONDS = 1.5  # the same pace as the action pages
SAMPLE_SIZE = 30
SAMPLE_SEED = 62  # the issue number: fixed, so the sample never changes by accident
# The fine-tuning set (#79): orders outside the sample, drawn the same way with their own seed.
# The longest few are left out: a training example holds the whole order, and memory grows with it.
TRAIN_SEED = 79
TRAIN_SIZE = 100
MAX_TRAIN_CHARS = 100_000

# Title words, best first; titles with SKIP words are never the order itself.
PREFERRED = ("consent order", "stipulated final judgment", "final judgment", "order")
SKIP = ("terminat", "modif", "amend", "dismiss", "complaint", "motion", "memorandum")

# A readable order: long enough to be the order itself (a mislabelled link can point to a short
# stipulation) and with a text layer (scanned orders are left out until there is OCR).
MIN_PAGES = 5
MIN_CHARS_PER_PAGE = 500


@dataclass(frozen=True)
class OrderDoc:
    slug: str
    company: str
    filed_on: str
    title: str
    url: str


def choose_order(action: dict) -> OrderDoc | None:
    """The action's order document, or None when it links none."""
    docs = [
        d for d in action.get("documents", []) if not any(s in d["title"].lower() for s in SKIP)
    ]
    for word in PREFERRED:
        for d in docs:
            if word in d["title"].lower():
                return OrderDoc(
                    action["slug"],
                    action["company"],
                    action["filed_on"] or "",
                    d["title"],
                    d["url"],
                )
    return None


def read_actions(enforcement_copy: Path) -> list[dict]:
    """The actions of one stored copy of the enforcement pages (its actions.jsonl)."""
    with (enforcement_copy / "actions.jsonl").open() as f:
        return [json.loads(line) for line in f]


def draw_order(orders: list[OrderDoc], seed: int = SAMPLE_SEED) -> list[OrderDoc]:
    """Every order in a fixed order spread over the years: grouped by filing year, shuffled within
    each year, then taken from each year in turn. Its first n are a sample in which early and recent
    orders (whose wording differs) are both represented."""
    rng = random.Random(seed)
    by_year: dict[str, list[OrderDoc]] = defaultdict(list)
    for o in sorted(orders, key=lambda o: o.slug):
        by_year[o.filed_on[:4]].append(o)
    for group in by_year.values():
        rng.shuffle(group)
    drawn: list[OrderDoc] = []
    while len(drawn) < len(orders):
        for year in sorted(by_year):
            if by_year[year]:
                drawn.append(by_year[year].pop())
    return drawn


def is_readable(pages: list[str]) -> bool:
    return len(pages) >= MIN_PAGES and sum(len(p) for p in pages) >= MIN_CHARS_PER_PAGE * len(pages)


def sample(
    orders: list[OrderDoc], folder: Path, size: int = SAMPLE_SIZE, pause: float = PAUSE_SECONDS
) -> tuple[list[OrderDoc], list[OrderDoc]]:
    """The evaluation sample: the first `size` readable orders in draw_order, fetched as needed.
    Returns the sample (by filing date) and the orders passed over as unreadable."""
    chosen: list[OrderDoc] = []
    passed_over: list[OrderDoc] = []
    for o in draw_order(orders):
        if len(chosen) == size:
            break
        fetch([o], folder, pause)
        (chosen if is_readable(load_pages(folder, o.slug)) else passed_over).append(o)
    return sorted(chosen, key=lambda o: (o.filed_on, o.slug)), passed_over


def pdf_pages(pdf: Path) -> list[str]:
    """The text of each page (scanned pages without a text layer come back empty)."""
    return [page.extract_text() or "" for page in PdfReader(pdf).pages]


def fetch(orders: list[OrderDoc], folder: Path, pause: float = PAUSE_SECONDS) -> int:
    """Download each order not stored yet into folder/<slug>/: order.pdf, pages.json (text by page)
    and meta.json (where it came from and its SHA-256). Returns how many were downloaded."""
    downloaded = 0
    with httpx.Client(
        headers={"User-Agent": USER_AGENT}, follow_redirects=True, timeout=120
    ) as http:
        for o in orders:
            target = folder / o.slug
            if (target / "meta.json").exists():
                continue
            if downloaded:
                time.sleep(pause)
            # a few pages link their PDFs relative to the CFPB's site
            url = o.url if o.url.startswith("http") else f"https://www.consumerfinance.gov{o.url}"
            try:
                response = http.get(url)
            except httpx.HTTPError as error:  # one failed download skips this order, not the rest
                print(f"{o.slug}: not fetched ({error})")
                continue
            if response.status_code != 200:
                print(f"{o.slug}: not fetched (HTTP {response.status_code})")
                continue
            target.mkdir(parents=True, exist_ok=True)
            pdf = target / "order.pdf"
            pdf.write_bytes(response.content)
            pages = pdf_pages(pdf)
            (target / "pages.json").write_text(json.dumps(pages, indent=0))
            meta = {
                "slug": o.slug,
                "company": o.company,
                "filed_on": o.filed_on,
                "title": o.title,
                "url": o.url,
                "sha256": hashlib.sha256(response.content).hexdigest(),
                "pages": len(pages),
                "pages_without_text": sum(1 for p in pages if not p.strip()),
            }
            (target / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
            downloaded += 1
    return downloaded


def load_pages(folder: Path, slug: str) -> list[str]:
    """The order's text by page; empty when it could not be fetched."""
    path = folder / slug / "pages.json"
    return json.loads(path.read_text()) if path.exists() else []
