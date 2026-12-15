"""The drift check (#60): PSI over fixed bins."""

import numpy as np
import pytest

from grumble import drift


def test_the_same_spread_is_stable_and_a_moved_one_is_drift():
    values = np.array([0, 0, 1, 1, 2, 2, 2, 3])
    spec = drift.category_spec(values, n_codes=3)
    assert spec["shares"] == [0.25, 0.25, 0.375, 0.125]
    same = drift.compare({"via": spec}, {"via": values})
    assert same["via"] == {"psi": 0.0, "level": "stable"}
    moved = drift.compare({"via": spec}, {"via": np.array([3, 3, 3, 3, 2, 2, 2, 2])})
    assert moved["via"]["level"] == "drift"


def test_unseen_codes_and_numbers_fall_into_the_end_bins():
    spec = drift.category_spec(np.array([0, 1]), n_codes=2)
    assert drift.shares(np.array([5, 7]), spec).tolist() == [0, 0, 1]  # past the kept codes
    edges = drift.numeric_spec(np.array([0.0, 5.0, 50.0]), [1, 10])
    assert edges["shares"] == pytest.approx([1 / 3, 1 / 3, 1 / 3])
    assert drift.shares(np.array([-1.0, 1.0, 1_000.0]), edges).tolist() == [1 / 3, 1 / 3, 1 / 3]


@pytest.mark.parametrize(("value", "level"), [(0.05, "stable"), (0.2, "watch"), (0.3, "drift")])
def test_levels_follow_the_rule_of_thumb(value, level):
    assert drift.level(value) == level


def test_an_empty_bin_does_not_break_the_index():
    reference = np.array([0.5, 0.5, 0.0])
    assert np.isfinite(drift.psi(reference, np.array([0.0, 0.5, 0.5])))
