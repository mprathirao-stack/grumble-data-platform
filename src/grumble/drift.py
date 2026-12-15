"""Has the data moved away from what a model was trained on? (#60)

Each input, and the model's risk scores, is cut into fixed bins (each category, or ranges such as
"100 to 1,000 complaints"), and the share of rows in each bin on the reference data (the training
months for the inputs, the test months for the scores) is compared with the new rows' shares by
the population stability index (PSI):

    PSI = sum over bins of (new share - reference share) * ln(new share / reference share)

0 means the same spread. By the usual rule of thumb, under 0.1 is stable, 0.1 to 0.25 is worth
watching, and over 0.25 is a real shift: the model is being used on data unlike its training data.

The ranges are fixed rather than the reference's deciles: the credit bureaus file most complaints,
so a decile would fall exactly on one bureau's value, and a tiny change in it would move a third of
the rows into another bin.
"""

from __future__ import annotations

from typing import Any

import numpy as np

WATCH = 0.1
DRIFT = 0.25
FLOOR = 1e-4  # an empty bin counts as this share, so the logarithm stays finite


def shares(values: np.ndarray, spec: dict[str, Any]) -> np.ndarray:
    """The share of `values` in each bin of `spec`: categories (integer codes 0..n) or edges."""
    if len(values) == 0:
        return np.zeros(spec["bins"])
    if spec["kind"] == "category":
        index = np.clip(values.astype(np.int64), 0, spec["bins"] - 1)
    else:
        index = np.searchsorted(np.asarray(spec["edges"]), values, side="right")
    return np.bincount(index, minlength=spec["bins"]) / len(values)


def category_spec(values: np.ndarray, n_codes: int) -> dict[str, Any]:
    """Codes 0..n_codes-1 are kept values; n_codes is the shared code for rare or unseen ones."""
    spec: dict[str, Any] = {"kind": "category", "bins": n_codes + 1}
    spec["shares"] = shares(values, spec).round(6).tolist()
    return spec


def numeric_spec(values: np.ndarray, edges: list[float]) -> dict[str, Any]:
    """Bins split at `edges`: below the first, between each pair, and from the last up."""
    spec: dict[str, Any] = {"kind": "numeric", "edges": edges, "bins": len(edges) + 1}
    spec["shares"] = shares(values, spec).round(6).tolist()
    return spec


def psi(reference: np.ndarray, current: np.ndarray) -> float:
    r = np.maximum(reference, FLOOR)
    c = np.maximum(current, FLOOR)
    return float(np.sum((c - r) * np.log(c / r)))


def level(value: float) -> str:
    return "drift" if value > DRIFT else "watch" if value > WATCH else "stable"


def compare(reference: dict[str, dict[str, Any]], current: dict[str, np.ndarray]) -> dict[str, Any]:
    """PSI and its level for every column the reference describes."""
    out = {}
    for name, spec in reference.items():
        value = psi(np.asarray(spec["shares"]), shares(current[name], spec))
        out[name] = {"psi": round(value, 4), "level": level(value)}
    return out
