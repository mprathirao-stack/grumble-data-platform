# Fine-tuning a small model to read the orders

Grumble reads the CFPB's enforcement orders with Qwen4-35B-A3B, a large open model
([reading the orders](order-reading.md)). This page asks whether a model small enough to run on an
ordinary machine can do the same job once it has been trained on examples, and what that costs.

The saved evaluation files call the large model `qwen-fast`, which is the name its server answers to. The
model is Qwen4-35B-A3B.

Grumble doesn't need the answer: there are about 300 orders, each is read once, and the large model
already does the job well. This is an exercise in fine-tuning and in comparing models fairly, run
on the same orders and answer key as the large model ([#79](https://github.com/mprathirao-stack/grumble-data-platform/issues/79)).

## The three readers

| Reader | What it is |
|---|---|
| Untrained small model | Qwen3-4B-Instruct-2507 (4 billion parameters, Apache 2.0), given the large model's prompt |
| Trained small model | The same model with a LoRA adapter trained on 100 other orders |
| Qwen4-35B-A3B | The large model: 35 billion parameters, of which about 3 billion work on each token |

The large model's server holds its reply to the record's JSON schema, so it can't return a record
in the wrong shape. The small model runs in plain transformers, which can't do that, so its prompt
includes the schema instead. With the prompt alone it gave no valid record for any of the 30 orders.

## Results

All three read the same 30 evaluation orders and were scored against the same answer key, the one
used for the large model
([D18](decisions.md#d18-a-model-made-answer-key-and-a-second-model-as-the-check-2026-12-14-accepted)). F1 balances how many of a reader's values are right
against how many of the key's values it found.

| | Untrained small | Trained small | Qwen4-35B-A3B |
|---|---|---|---|
| Valid records | 4 of 30 | 28 of 30 | 30 of 30 |
| Laws, F1 | 0.21 | 0.84 | 0.98 |
| Conduct, F1 | 0.10 | 0.59 | 0.87 |
| Required changes, F1 | 0.18 | 0.81 | 0.93 |
| Civil penalty right | 33% | 97% | 100% |
| Redress right | 43% | 77% | 97% |
| Order term right | 50% | 90% | 97% |
| Time per order, median | 241 s | 69 s | 30 s |
| Memory to read | 12 GB | 14 GB | 44 GB of weights; its server reserves about 67 GB |

- **Training is what made the small model usable.** Untrained, it mostly wrote amounts as bare
  numbers where the record needs an object with the quote and page, so 26 of 30 replies failed
  the schema. After training, 28 of 30 were valid; the other 2 broke the JSON syntax, one by copying a
  quotation mark from the order without escaping it.
- **The large model is still clearly better**, most of all on the conduct the CFPB found or alleged and on
  redress. Conduct is the field that needs the most judgement: choosing among 12 kinds of
  conduct from long passages.
- **The small model isn't faster here.** It uses about a fifth of the memory, but plain
  transformers generates one token at a time with no batching, while the large model's server
  (vLLM) is built for speed. A serving engine would close much of that gap; it wasn't tried.
- The untrained model's 100% on disgorgement means little: almost no order has disgorgement, and
  it nearly always answered "none".

## How it was trained

- **Training orders:** 100 orders drawn at random (seed 79) from those outside the 30-order
  sample, read by Qwen4-35B-A3B with the same prompt. A test checks that the two sets never overlap.
- **Labels from open models only.** Each training record keeps only the values whose quote is in
  the order and that Gemma, the second model that checks Qwen4-35B-A3B, agreed with: 914 of 1,020
  values. The answer key, which Claude made, is used for scoring and never for training ([D49](decisions.md)).
- **LoRA:** small low-rank matrices added to every attention and MLP projection (rank 16, alpha
  32), 33 million trainable parameters, 0.8% of the model. The original weights stay frozen.
- **The loss is on the reply only.** Each example is the order's text and the label record; only
  the record's tokens count toward the loss, and the model computes output probabilities only for
  those positions. For a 20,000-token order, probabilities over the 151,000-word vocabulary at
  every position would take more memory than the model itself.
- **Settings:** 2 passes over the 100 orders (1.4 million tokens), learning rate 1e-4 with warm-up
  and linear decay, 4 orders per step, bf16, gradient checkpointing. Mean loss fell from 0.215 in
  the first pass to 0.109 in the second.
- **Cost:** 75 minutes on one GPU (an NVIDIA GB10). PyTorch's peak allocation was 52 GB and it
  reserved about 65 GB, mostly for the activations of the longest orders. That is enough to keep
  the large model from loading on the same machine while training runs, so long training should
  cap its memory or wait for a quiet time.

## Run it

Needs an NVIDIA GPU with about 70 GB free for training and 15 GB for reading, and the optional
`finetune` dependency group (PyTorch, transformers, PEFT).

```sh
uv sync --group finetune
uv run python -m grumble.orders train-sample                       # draw the 100 training orders
uv run python -m grumble.orders extract v2 --set train             # the large model reads them
uv run python -m grumble.orders verify v2-train                    # Gemma checks them (GRUMBLE_AI_BOX)
uv run python -m grumble.orders lora-train v2 checked              # train; the adapter goes to data-dev/models/
uv run python -m grumble.orders small-extract v2 --adapter checked # read the 30 evaluation orders
uv run python -m grumble.orders score v2-small-lora-checked
```

`small-extract v2` without `--adapter` reads with the untrained model. The small model's scores go
to [evals/orders/finetune/results.jsonl](../evals/orders/finetune/results.jsonl), apart from the
large model's history; its runs are in `evals/orders/runs/v2-small*`, with each failed reply kept as
`.reply.txt`. The adapter isn't committed.

## Limits

- 30 evaluation orders make for noisy numbers: one order more or less right moves a value field's
  score by about 3 points.
- The answer key is model-made, not checked by a person ([reading the orders](order-reading.md)),
  so the scores measure agreement with that key.
- The labels are the large model's readings, so the trained model learns the large model's
  mistakes along with its answers; it can't be expected to beat it.
- One training run with one set of settings. A run on the raw labels (before Gemma's check) is
  supported (`lora-train v2 raw`) but wasn't trained.
