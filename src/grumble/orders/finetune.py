"""A small open model fine-tuned to read the orders, against prompting it and the large model (#79).

#62 reads each order with Qwen4-35B-A3B (qwen-fast): 35 billion parameters, of which about 3
billion work on each token (a mixture of experts). This asks whether a dense 4-billion-parameter
model, small enough to run anywhere, can do the same job once trained on examples. The small model
is Qwen3-4B-Instruct-2507 (Apache 2.0). It is scored three ways, on the same 30 evaluation orders
and the same answer key:

- **prompted**: the same prompt the large model gets, no training;
- **trained on raw readings**: LoRA-tuned on qwen-fast's readings of 100 other orders, keeping
  only values whose quote is in the order;
- **trained on checked readings**: the same, keeping only values Gemma also agreed with.

The training labels come from open models only. The 30-order answer key, which Claude made, is
used for scoring and never for training (docs/order-finetune.md).

LoRA trains small low-rank matrices added to the model's attention and MLP layers and leaves the
original weights frozen, so training fits beside the model server on this machine. The loss is on
the reply only (the record), never on the order's text.
"""

from __future__ import annotations

import json
import math
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from grumble.orders import evidence, verify
from grumble.orders.extract import Prompt, order_text
from grumble.orders.schema import LIST_FIELDS, VALUE_FIELDS, OrderRecord

BASE = "Qwen/Qwen3-4B-Instruct-2507"
REVISION = "cdbee75f17c01a7cc42f958dc650907174af0554"  # pinned, so a rerun trains the same model
LORA_RANK = 16
LORA_ALPHA = 32
LORA_TARGETS = ("q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj")
EPOCHS = 2
LEARNING_RATE = 1e-4
ACCUMULATE = 4  # orders per optimizer step
SEED = 79
MAX_NEW_TOKENS = 4096  # a record with a quote for every value; the longest key record is ~2,500


# labels


def keep(record: OrderRecord, pages: list[str], verdicts: list[dict] | None = None) -> OrderRecord:
    """The record with only the values a training label may hold: those whose quote is in the
    order and, when verdicts are given (the verifier's, in claim order), those it verified."""
    claims = verify.claims("", record)
    if verdicts is not None and len(verdicts) != len(claims):
        raise ValueError(f"{len(verdicts)} verdicts for {len(claims)} values")
    kept = [
        c
        for i, c in enumerate(claims)
        if evidence.quote_found(pages, c.found) and (verdicts is None or verdicts[i]["verified"])
    ]
    data: dict[str, Any] = {name: [] for name in LIST_FIELDS} | dict.fromkeys(VALUE_FIELDS)
    for c in kept:
        if c.field in LIST_FIELDS:
            data[c.field].append(c.found)
        else:
            data[c.field] = c.found
    return OrderRecord.model_validate(data)


def values(record: OrderRecord) -> int:
    return len(verify.claims("", record))


# the model's reply


QUOTE_LIMIT = 400  # Evidence.quote's max_length


def parse(reply: str) -> OrderRecord:
    """The record in a reply. The large model's server holds its reply to the schema; the small
    model runs without that, so two things are allowed for:

    - it may wrap the JSON in a code fence or add words around it: the outermost object is taken;
    - it often quotes a whole long sentence: a quote over the schema's 400 characters is cut to
      its first 400, which are still words copied from the order (the quote check still applies).
    """
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    try:
        data = json.loads(reply[start : end + 1])
    except json.JSONDecodeError as error:
        raise ValueError(f"the reply's JSON doesn't parse: {error}") from error
    if isinstance(data, dict):
        found = [v for name in LIST_FIELDS if isinstance(data.get(name), list) for v in data[name]]
        found += [data.get(name) for name in VALUE_FIELDS]
        for item in found:
            if isinstance(item, dict) and isinstance(item.get("quote"), str):
                item["quote"] = item["quote"][:QUOTE_LIMIT]
    return OrderRecord.model_validate(data)


def as_label(record: OrderRecord) -> str:
    return record.model_dump_json()


# the model


@dataclass
class Example:
    slug: str
    input_ids: list[int]
    reply_from: int  # where the reply starts: the loss is on input_ids[reply_from:] only


def messages(prompt: Prompt, pages: list[str]) -> list[dict[str, str]]:
    """The large model's prompt, plus the record's JSON schema. The large model gets the schema
    through its server, which holds the reply to it; the small model runs without that, so the
    schema goes in the prompt instead. With the prompt alone, it gave no valid record for any of
    the 30 orders (runs/v2-small-plain)."""
    schema = json.dumps(OrderRecord.model_json_schema())
    system = f"{prompt.text}\n\nReply with one JSON object that matches this JSON schema:\n{schema}"
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": order_text(pages)},
    ]


def load(adapter: Path | None = None) -> tuple[Any, Any]:
    """The small model in bf16 on the GPU, with a trained adapter if one is given."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(BASE, revision=REVISION)
    model = AutoModelForCausalLM.from_pretrained(
        BASE, revision=REVISION, dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa"
    )
    if adapter is not None:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, str(adapter))
    model.eval()
    return model, tokenizer


def example(tokenizer: Any, prompt: Prompt, slug: str, pages: list[str], label: str) -> Example:
    asked = tokenizer.apply_chat_template(
        messages(prompt, pages), add_generation_prompt=True, tokenize=True
    )
    whole = tokenizer.apply_chat_template(
        [*messages(prompt, pages), {"role": "assistant", "content": label}], tokenize=True
    )
    asked, whole = _ids(asked), _ids(whole)
    if whole[: len(asked)] != asked:
        raise ValueError("the chat template changes the question when a reply is added")
    return Example(slug, whole, len(asked))


def _ids(encoded: Any) -> list[int]:
    """Token ids from apply_chat_template, which returns a list or a mapping by version."""
    return list(encoded["input_ids"] if hasattr(encoded, "keys") else encoded)


def train(examples: list[Example], out: Path) -> dict[str, Any]:
    """LoRA-train the small model on the examples and save the adapter to `out`."""
    import random

    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM

    torch.manual_seed(SEED)
    model = AutoModelForCausalLM.from_pretrained(
        BASE, revision=REVISION, dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa"
    )
    model.gradient_checkpointing_enable()  # recompute activations: long orders fit in memory
    model.enable_input_require_grads()
    model = get_peft_model(
        model,
        LoraConfig(
            r=LORA_RANK, lora_alpha=LORA_ALPHA, lora_dropout=0.05,
            target_modules=list(LORA_TARGETS), task_type="CAUSAL_LM",
        ),
    )  # fmt: skip
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    total = sum(p.numel() for p in model.parameters())
    optimizer = torch.optim.AdamW(
        [p for p in model.parameters() if p.requires_grad], lr=LEARNING_RATE
    )
    steps = EPOCHS * math.ceil(len(examples) / ACCUMULATE)
    warmup = max(1, steps // 10)
    schedule = torch.optim.lr_scheduler.LambdaLR(
        optimizer,
        lambda s: min((s + 1) / warmup, max(0.0, (steps - s) / max(1, steps - warmup))),
    )
    order = random.Random(SEED)
    torch.cuda.reset_peak_memory_stats()
    started = time.monotonic()
    losses: list[float] = []
    model.train()
    for epoch in range(EPOCHS):
        batch = examples[:]
        order.shuffle(batch)
        epoch_loss, n = 0.0, 0
        for i, ex in enumerate(batch):
            ids = torch.tensor([ex.input_ids], device="cuda")
            reply = len(ex.input_ids) - ex.reply_from
            # logits only for the reply's positions (the vocabulary is 151k wide: logits for a
            # whole 20k-token order would take more memory than the model)
            logits = model(input_ids=ids, logits_to_keep=reply + 1).logits[0, :-1].float()
            loss = torch.nn.functional.cross_entropy(logits, ids[0, ex.reply_from :])
            (loss / ACCUMULATE).backward()
            epoch_loss += loss.item()
            n += 1
            if (i + 1) % ACCUMULATE == 0 or i + 1 == len(batch):
                optimizer.step()
                schedule.step()
                optimizer.zero_grad()
        losses.append(round(epoch_loss / n, 4))
        print(f"train: epoch {epoch + 1} of {EPOCHS}, mean loss {losses[-1]}")
    model.save_pretrained(str(out))
    return {
        "base": f"{BASE}@{REVISION[:12]}",
        "examples": len(examples),
        "tokens": sum(len(e.input_ids) for e in examples),
        "epochs": EPOCHS,
        "optimizer_steps": steps,
        "learning_rate": LEARNING_RATE,
        "lora": {"rank": LORA_RANK, "alpha": LORA_ALPHA, "targets": list(LORA_TARGETS)},
        "trainable_parameters": trainable,
        "share_trained": round(trainable / total, 4),
        "loss_by_epoch": losses,
        "seconds": round(time.monotonic() - started),
        "peak_memory_gb": round(torch.cuda.max_memory_allocated() / 2**30, 1),
    }


def read(model: Any, tokenizer: Any, prompt: Prompt, pages: list[str]) -> tuple[str, float]:
    """The model's reply to one order (greedy, like the large model's temperature 0)."""
    import torch

    ids = torch.tensor(
        [_ids(tokenizer.apply_chat_template(
            messages(prompt, pages), add_generation_prompt=True, tokenize=True
        ))],
        device="cuda",
    )  # fmt: skip
    started = time.monotonic()
    with torch.no_grad():
        out = model.generate(
            ids, max_new_tokens=MAX_NEW_TOKENS, do_sample=False, temperature=None, top_p=None,
            top_k=None, pad_token_id=tokenizer.eos_token_id,
        )  # fmt: skip
    reply = tokenizer.decode(out[0, ids.shape[1] :], skip_special_tokens=True)
    return reply, time.monotonic() - started


def clean(text: str) -> str:
    """A reply's text for keeping: no trailing whitespace on lines."""
    return re.sub(r"[ \t]+\n", "\n", text).strip() + "\n"


def write_run(folder: Path, run: dict[str, Any]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "run.json").write_text(json.dumps(run, indent=2) + "\n")
