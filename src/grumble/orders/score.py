"""Score a model's records against the checked reference records (#62).

List fields (laws, conduct, changes) are scored as sets: precision (how many of the model's
values are right), recall (how many of the reference's values it found) and F1, added up over all
orders. Amounts and the term are right when they equal the reference, or when both are empty.

The evidence rule is scored too: values whose quote is not in the order go to review, and a good
rule sends the wrong values there more often than the right ones.
"""

from dataclasses import dataclass, field

from grumble.orders import evidence
from grumble.orders.schema import LIST_FIELDS, VALUE_FIELDS, OrderRecord


@dataclass
class SetScore:
    right: int = 0  # in both
    extra: int = 0  # only the model's
    missed: int = 0  # only the reference's

    @property
    def precision(self) -> float | None:
        found = self.right + self.extra
        return self.right / found if found else None

    @property
    def recall(self) -> float | None:
        wanted = self.right + self.missed
        return self.right / wanted if wanted else None

    @property
    def f1(self) -> float | None:
        p, r = self.precision, self.recall
        return (
            2 * p * r / (p + r) if p and r else (0.0 if p is not None and r is not None else None)
        )


@dataclass
class Score:
    orders: int = 0
    lists: dict[str, SetScore] = field(default_factory=lambda: {f: SetScore() for f in LIST_FIELDS})
    values: dict[str, list[bool]] = field(default_factory=lambda: {f: [] for f in VALUE_FIELDS})
    # model values sent to review (quote not found) and kept, each marked right or wrong
    reviewed: list[bool] = field(default_factory=list)
    kept: list[bool] = field(default_factory=list)

    def accuracy(self, name: str) -> float | None:
        marks = self.values[name]
        return sum(marks) / len(marks) if marks else None

    def summary(self) -> dict:
        def share(marks: list[bool]) -> float | None:
            return round(sum(marks) / len(marks), 3) if marks else None

        def r(x: float | None) -> float | None:
            return None if x is None else round(x, 3)

        return {
            "orders": self.orders,
            "lists": {
                name: {
                    "precision": r(s.precision),
                    "recall": r(s.recall),
                    "f1": r(s.f1),
                    "right": s.right,
                    "extra": s.extra,
                    "missed": s.missed,
                }
                for name, s in self.lists.items()
            },
            "values": {name: r(self.accuracy(name)) for name in VALUE_FIELDS},
            "evidence": {
                "values": len(self.reviewed) + len(self.kept),
                "sent_to_review": len(self.reviewed),
                "right_when_sent_to_review": share(self.reviewed),
                "right_when_kept": share(self.kept),
            },
        }


def add(score: Score, model: OrderRecord, reference: OrderRecord, pages: list[str]) -> None:
    """Add one order's comparison to the score."""
    score.orders += 1
    for name in LIST_FIELDS:
        got = {f.value for f in getattr(model, name)}
        want = {f.value for f in getattr(reference, name)}
        s = score.lists[name]
        s.right += len(got & want)
        s.extra += len(got - want)
        s.missed += len(want - got)
        for found in getattr(model, name):
            (score.kept if evidence.quote_found(pages, found) else score.reviewed).append(
                found.value in want
            )
    for name in VALUE_FIELDS:
        got, want = getattr(model, name), getattr(reference, name)
        right = (got is None and want is None) or (
            got is not None and want is not None and got.value == want.value
        )
        score.values[name].append(right)
        if got is not None:
            (score.kept if evidence.quote_found(pages, got) else score.reviewed).append(right)


def is_right(reference: OrderRecord, field_name: str, value: object) -> bool:
    """Whether one recorded value matches the reference."""
    want = getattr(reference, field_name)
    if isinstance(want, list):
        return value in {f.value for f in want}
    return want is not None and want.value == value


def verification(checked: list[tuple[bool, bool]]) -> dict:
    """How the published/unverified split did: checked holds (verified, right) per model value."""
    published = [right for verified, right in checked if verified]
    held = [right for verified, right in checked if not verified]

    def share(marks: list[bool]) -> float | None:
        return round(sum(marks) / len(marks), 3) if marks else None

    return {
        "values": len(checked),
        "published": len(published),
        "right_when_published": share(published),
        "held_back": len(held),
        "right_when_held_back": share(held),
        "right_values_held_back": sum(held),
        "wrong_values_published": len(published) - sum(published),
    }
