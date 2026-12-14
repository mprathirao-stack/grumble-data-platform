"""Read an order with a local open model into an OrderRecord (#62).

The model runs behind an OpenAI-compatible endpoint (vLLM). Its reply is constrained to the
record's JSON schema, then validated with Pydantic. The prompt is a versioned file in
evals/orders/prompts/ with the field guide pasted in; its fingerprint is kept with every result,
so a score always says exactly which prompt it belongs to.
"""

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from grumble.orders.schema import OrderRecord

DEFAULT_ENDPOINT = "http://127.0.0.1:8009/v1"
# The reply limit, thinking included. v1 used 6,000 and one long order was cut off mid-answer.
MAX_TOKENS = 16000


@dataclass(frozen=True)
class Prompt:
    version: str
    text: str

    @property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()[:12]


def load_prompt(evals: Path, version: str) -> Prompt:
    template = (evals / "prompts" / f"{version}.md").read_text()
    guide = (evals / "field-guide.md").read_text()
    return Prompt(version, template.replace("{field_guide}", guide))


def order_text(pages: list[str]) -> str:
    return "".join(f"\n=== page {i} ===\n{p}" for i, p in enumerate(pages, 1))


def model_name(client: httpx.Client) -> str:
    return client.get("/models").raise_for_status().json()["data"][0]["id"]


def extract(
    client: httpx.Client, model: str, prompt: Prompt, pages: list[str]
) -> tuple[OrderRecord, float]:
    """One order read by the model: the validated record and the seconds it took."""
    started = time.monotonic()
    response = client.post(
        "/chat/completions",
        json={
            "model": model,
            "temperature": 0,
            "max_tokens": MAX_TOKENS,
            "messages": [
                {"role": "system", "content": prompt.text},
                {"role": "user", "content": order_text(pages)},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "order_record", "schema": OrderRecord.model_json_schema()},
            },
        },
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    return OrderRecord.model_validate(json.loads(content)), time.monotonic() - started
