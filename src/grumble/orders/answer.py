"""Answer questions about the enforcement orders, citing the passages used (#76).

The search finds the best passages for a question; a local model answers using only those, and
names the passages it relied on. When the passages do not answer the question, it says so.

Scoring needs no judge model. Each answerable test question lists the facts a right answer must
contain. An answer is right when it contains them, and supported when the passages it cites contain
them too. Questions the orders do not answer are right only when the model says so.
"""

import json
import time
from dataclasses import dataclass

import httpx
from pydantic import BaseModel, Field

from grumble.orders.evidence import squash
from grumble.orders.search import Found

MAX_TOKENS = 8000  # thinking included


class Reply(BaseModel):
    """What the model must return."""

    answer: str = Field(description="The answer in one or two sentences, or empty.")
    not_in_orders: bool = Field(description="True when the passages do not answer the question.")
    cited: list[int] = Field(description="The ids of the passages the answer relies on.")


@dataclass(frozen=True)
class Answer:
    question: str
    reply: Reply
    passages: list[Found]
    seconds: float

    @property
    def cited(self) -> list[Found]:
        """The cited passages that were really given to the model; invented ids are dropped."""
        given = {p.passage_id: p for p in self.passages}
        return [given[i] for i in self.reply.cited if i in given]


def context(passages: list[Found]) -> str:
    return "\n\n".join(
        f"[{p.passage_id}] (order {p.slug}, page {p.page})\n{p.text}" for p in passages
    )


def ask(
    client: httpx.Client, model: str, system: str, question: str, passages: list[Found]
) -> Answer:
    started = time.monotonic()
    response = client.post(
        "/chat/completions",
        json={
            "model": model,
            "temperature": 0,
            "max_tokens": MAX_TOKENS,
            "messages": [
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": f"Passages:\n\n{context(passages)}\n\nQuestion: {question}",
                },
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "reply", "schema": Reply.model_json_schema()},
            },
        },
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    reply = Reply.model_validate(json.loads(content))
    return Answer(question, reply, passages, time.monotonic() - started)


def contains(text: str, fact: str, other_forms: list[str]) -> bool:
    """Whether the text states the fact, ignoring case, spacing and punctuation."""
    flat = squash(text)
    return any(squash(form) in flat for form in [fact, *other_forms] if squash(form))


@dataclass(frozen=True)
class Marked:
    right: bool
    supported: bool  # right, and the cited passages state the facts too
    cites_the_order: bool  # cites at least one passage of the order the question is about
    refused: bool


def mark(answer: Answer, spec: dict) -> Marked:
    refused = answer.reply.not_in_orders
    if not spec["answerable"]:
        return Marked(right=refused, supported=refused, cites_the_order=False, refused=refused)
    other = spec.get("also_accept", {})
    facts = spec["must_include"]
    right = not refused and all(contains(answer.reply.answer, f, other.get(f, [])) for f in facts)
    cited_text = " ".join(p.text for p in answer.cited)
    supported = right and all(contains(cited_text, f, other.get(f, [])) for f in facts)
    cites_the_order = any(p.slug == spec["slug"] for p in answer.cited)
    return Marked(right, supported, cites_the_order, refused)


def summary(marks: list[tuple[dict, Marked]]) -> dict:
    answerable = [m for s, m in marks if s["answerable"]]
    unanswerable = [m for s, m in marks if not s["answerable"]]

    def share(values: list[bool]) -> float | None:
        return round(sum(values) / len(values), 3) if values else None

    return {
        "questions": len(marks),
        "answerable": {
            "count": len(answerable),
            "right": share([m.right for m in answerable]),
            "right_and_supported": share([m.supported for m in answerable]),
            "cites_the_order": share([m.cites_the_order for m in answerable]),
            "wrongly_refused": sum(m.refused for m in answerable),
        },
        "not_answerable": {
            "count": len(unanswerable),
            "said_not_in_orders": share([m.refused for m in unanswerable]),
        },
    }
