"""Every order, read once (#62). Not a pipeline step: run it when you like.

An order never changes once published; the CFPB adds a new document instead. So a reading is
stored under the order's folder, named by what produced it: the document's SHA-256, the prompt's
fingerprint and the model. Running again reads only what is missing: a new order, a replaced
PDF, or a new prompt version or model. Everything else is reused.
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from grumble.orders.schema import OrderRecord


@dataclass(frozen=True)
class ReadingKey:
    document_sha256: str
    prompt_fingerprint: str
    model: str

    @property
    def name(self) -> str:
        part = hashlib.sha256(
            f"{self.document_sha256}|{self.prompt_fingerprint}|{self.model}".encode()
        )
        return part.hexdigest()[:16]


def key_for(folder: Path, slug: str, prompt_fingerprint: str, model: str) -> ReadingKey:
    meta = json.loads((folder / slug / "meta.json").read_text())
    return ReadingKey(meta["sha256"], prompt_fingerprint, model)


def reading_path(folder: Path, slug: str, key: ReadingKey) -> Path:
    return folder / slug / "readings" / f"{key.name}.json"


def stored(folder: Path, slug: str, key: ReadingKey) -> OrderRecord | None:
    """The stored reading for exactly this document, prompt and model, if there is one."""
    path = reading_path(folder, slug, key)
    if not path.exists():
        return None
    return OrderRecord.model_validate(json.loads(path.read_text())["record"])


def store(folder: Path, slug: str, key: ReadingKey, record: OrderRecord, seconds: float) -> Path:
    path = reading_path(folder, slug, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "document_sha256": key.document_sha256,
        "prompt_fingerprint": key.prompt_fingerprint,
        "model": key.model,
        "seconds": round(seconds, 1),
        "record": record.model_dump(),
    }
    path.write_text(json.dumps(body, indent=2) + "\n")
    return path
