"""Intervals for the findings report (#54), checked against published worked examples."""

import math

import pytest

from grumble import stats


def test_wilson_matches_newcombe_1998():
    # Newcombe (1998), Statistics in Medicine 17:857-872, Table I: 81/263 -> 0.2553 to 0.3662
    low, high = stats.wilson(81, 263)
    assert low == pytest.approx(0.2553, abs=5e-5)
    assert high == pytest.approx(0.3662, abs=5e-5)


def test_wilson_edges():
    low, high = stats.wilson(0, 10)
    assert low == 0 and 0 < high < 0.35  # never below zero, unlike the simple +/- formula
    low, high = stats.wilson(10, 10)
    assert high == pytest.approx(1) and 0.65 < low < 1
    with pytest.raises(ValueError):
        stats.wilson(1, 0)
    with pytest.raises(ValueError):
        stats.wilson(5, 4)


def test_difference_matches_newcombe_1998():
    # Newcombe (1998), Statistics in Medicine 17:873-890, example (a): 56/70 - 48/80, method 10
    d = stats.difference(56, 70, 48, 80)
    assert d.estimate == pytest.approx(0.2)
    assert d.low == pytest.approx(0.0524, abs=5e-5)
    assert d.high == pytest.approx(0.3339, abs=5e-5)


def test_ratio_by_hand():
    # 20/100 against 10/100: ratio 2, log standard error sqrt(1/20 - 1/100 + 1/10 - 1/100)
    r = stats.ratio(20, 100, 10, 100)
    se = math.sqrt(1 / 20 - 1 / 100 + 1 / 10 - 1 / 100)
    assert r is not None
    assert r.estimate == pytest.approx(2)
    assert r.low == pytest.approx(2 * math.exp(-1.959964 * se), rel=1e-5)
    assert r.high == pytest.approx(2 * math.exp(1.959964 * se), rel=1e-5)


def test_ratio_with_a_zero_count_has_no_interval():
    assert stats.ratio(0, 100, 10, 100) is None
    assert stats.ratio(10, 100, 0, 100) is None
