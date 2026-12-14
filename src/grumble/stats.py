"""Effect sizes with 95% intervals for the findings report (#54).

Three standard closed-form methods, with no dependency beyond the standard library:

- wilson: an interval for one proportion (Wilson score). Unlike the textbook "p plus or minus 1.96
  standard errors", it stays inside 0 to 1 and behaves with small counts.
- difference: the difference between two proportions, in percentage points, with Newcombe's hybrid
  score interval (his method 10), built from the two Wilson intervals.
- ratio: the ratio of two proportions, with the Katz log interval.

The intervals treat each complaint as an independent draw from the process that produced it. They
measure random variation only: complaints are not a random sample of consumers, and no interval
covers that.
"""

import math
from dataclasses import dataclass
from statistics import NormalDist

Z = NormalDist().inv_cdf(0.975)  # 1.96 for a 95% interval


@dataclass(frozen=True)
class Effect:
    estimate: float
    low: float
    high: float


def _check(k: int, n: int) -> None:
    if n <= 0 or not 0 <= k <= n:
        raise ValueError(f"need 0 <= k <= n and n > 0, got k={k}, n={n}")


def wilson(k: int, n: int) -> tuple[float, float]:
    """95% Wilson score interval for k successes out of n."""
    _check(k, n)
    p = k / n
    centre = (p + Z**2 / (2 * n)) / (1 + Z**2 / n)
    half = Z / (1 + Z**2 / n) * math.sqrt(p * (1 - p) / n + Z**2 / (4 * n**2))
    # with no successes (or no failures) the bound is exactly 0 (or 1); rounding can miss it
    low = 0.0 if k == 0 else max(0.0, centre - half)
    high = 1.0 if k == n else min(1.0, centre + half)
    return low, high


def difference(k1: int, n1: int, k2: int, n2: int) -> Effect:
    """k1/n1 minus k2/n2, with Newcombe's hybrid score interval."""
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return Effect(
        d,
        d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2),
        d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2),
    )


def ratio(k1: int, n1: int, k2: int, n2: int) -> Effect | None:
    """(k1/n1) / (k2/n2), with the Katz log interval; None when either count is zero."""
    _check(k1, n1)
    _check(k2, n2)
    if k1 == 0 or k2 == 0:
        return None
    r = (k1 / n1) / (k2 / n2)
    se = math.sqrt(1 / k1 - 1 / n1 + 1 / k2 - 1 / n2)
    return Effect(r, r * math.exp(-Z * se), r * math.exp(Z * se))
