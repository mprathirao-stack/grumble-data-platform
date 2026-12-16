"""A second model checks the first one's values (#62).

The reading model (Qwen) records each value with a quote and a page. A model from a different
family (Gemma) then sees only the field guide, the cited pages and one value at a time, and says
whether the pages support it. A value is published only when its quote is in the order and the
verifier agrees; the rest are kept as unverified. No person is in the loop.

The verifier runs on a shared machine that holds one large model at a time. `Box` starts it
through the machine's guest API (which refuses, rather than interrupts, if someone is using the
machine) and stops it afterwards, so the reading model comes back.
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import httpx

from grumble.orders import evidence
from grumble.orders.schema import LIST_FIELDS, VALUE_FIELDS, Evidence, OrderRecord

VERIFIER_CLASS = "gemma-batch"
VERIFIER_MODEL = "gemma-26b-batch"
PARALLEL = 16  # the batch engine is built for many requests at once

QUESTION = """Here is one value that another reader recorded from this order, with the quote it
gave. Using only the pages shown and the field guide's definitions, is the value supported?

Field: {field}
Value: {value}
Quote: "{quote}" (page {page})

Answer "supported": true only if the pages state it as the field guide defines it. Answer false
if the pages do not say it, say something different, or the value is the wrong kind for the
field. Give a reason in one sentence."""

VERDICT_SCHEMA = {
    "type": "object",
    "properties": {"supported": {"type": "boolean"}, "reason": {"type": "string"}},
    "required": ["supported", "reason"],
}


class BoxBusy(RuntimeError):
    """The machine is in use; the verifier was not started (nothing was interrupted)."""


@dataclass
class Box:
    """The shared machine's guest API: start a model class, stop it when done."""

    url: str

    def start(self, wait: int = 900) -> None:
        """Ask for the verifier, then wait until it serves. The activation call itself can give up
        before a cold load finishes (it has answered 500 while loading went on), so readiness is
        read from the machine's status, not from that answer."""
        try:
            r = httpx.post(f"{self.url}/api/activate", json={"class": VERIFIER_CLASS, "wait": 60},
                           timeout=120)  # fmt: skip
            if r.headers.get("content-type", "").startswith("application/json"):
                body = r.json()
                if isinstance(body, dict) and body.get("busy"):
                    raise BoxBusy("; ".join(body.get("steps", [])) or "the machine is in use")
        except httpx.TimeoutException:
            pass  # still loading; the status below says when it serves
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline:
            if self.state() == "serving":
                return
            time.sleep(10)
        raise TimeoutError(f"{VERIFIER_CLASS} did not start within {wait} s")

    def state(self) -> str:
        """The verifier's state on the machine: down, loading or serving."""
        status = httpx.get(f"{self.url}/api/status", timeout=30).json()
        engine = next((e for e in status.get("vllm", []) if e.get("class") == VERIFIER_CLASS), {})
        return "serving" if engine.get("serving") else str(engine.get("state", "down"))

    def stop(self) -> None:
        httpx.post(
            f"{self.url}/api/control", json={"action": f"{VERIFIER_CLASS}-down"}, timeout=120
        )

    @property
    def api(self) -> str:
        return f"{self.url}/api/v1"


@dataclass(frozen=True)
class Claim:
    slug: str
    field: str
    value: object
    found: Evidence


def claims(slug: str, record: OrderRecord) -> list[Claim]:
    out = [Claim(slug, name, f.value, f) for name in LIST_FIELDS for f in getattr(record, name)]
    for name in VALUE_FIELDS:
        found = getattr(record, name)
        if found is not None:
            out.append(Claim(slug, name, found.value, found))
    return out


RETRIES = 3  # a server error or dropped connection is tried again, after 10 s, 20 s and 40 s


def _post(client: httpx.Client, body: dict, wait: float = 10) -> httpx.Response:
    """POST a request to the verifier, trying again after a server error or a dropped connection:
    one passing error shouldn't throw away a check of thousands of values."""
    for attempt in range(RETRIES + 1):
        try:
            r = client.post("/chat/completions", json=body)
            if r.status_code < 500 or attempt == RETRIES:
                r.raise_for_status()
                return r
        except httpx.TransportError:
            if attempt == RETRIES:
                raise
        time.sleep(wait * 2**attempt)
    raise AssertionError("unreachable")


def ask(client: httpx.Client, guide: str, pages: list[str], claim: Claim) -> dict:
    """The verifier's verdict on one claim: {"supported": bool, "reason": str}."""
    i = claim.found.page - 1
    shown = "".join(
        f"\n=== page {n + 1} ===\n{pages[n]}" for n in range(max(i, 0), min(i + 2, len(pages)))
    )
    question = QUESTION.format(
        field=claim.field, value=claim.value, quote=claim.found.quote, page=claim.found.page
    )
    r = _post(
        client,
        {
            "model": VERIFIER_MODEL,
            "temperature": 0,
            "max_tokens": 800,
            "messages": [
                {"role": "system", "content": guide},
                {"role": "user", "content": f"{shown}\n\n{question}"},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "verdict", "schema": VERDICT_SCHEMA},
            },
        },
    )
    verdict = json.loads(r.json()["choices"][0]["message"]["content"])
    return {"supported": bool(verdict["supported"]), "reason": str(verdict["reason"])[:300]}


def verify(
    client: httpx.Client, guide: str, records: dict[str, OrderRecord], pages: dict[str, list[str]]
) -> dict[str, list[dict]]:
    """Every value of every record, with whether its quote is in the order and the verifier's
    verdict. Values whose quote is missing are not sent: they are unverified already."""
    all_claims = [c for slug, record in records.items() for c in claims(slug, record)]

    def check(claim: Claim) -> dict:
        quote_ok = evidence.quote_found(pages[claim.slug], claim.found)
        verdict = (
            ask(client, guide, pages[claim.slug], claim)
            if quote_ok
            else {"supported": False, "reason": "quote not found in the order"}
        )
        return {"field": claim.field, "value": claim.value, "quote_found": quote_ok, **verdict,
                "verified": quote_ok and verdict["supported"]}  # fmt: skip

    with ThreadPoolExecutor(PARALLEL) as pool:
        results = list(pool.map(check, all_claims))
    by_order: dict[str, list[dict]] = {slug: [] for slug in records}
    for claim, result in zip(all_claims, results, strict=True):
        by_order[claim.slug].append(result)
    return by_order
