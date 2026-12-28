"""Tests for exact Mega-Sena combinatorial constants and theoretical formulas."""

import math

import pytest

from megapack.constants import (
    DEFAULT_N,
    HIT_COUNTS,
    JOHNSON_BOUND,
    MAX_ELEMENT_DEGREE,
    MAX_OVERLAP,
    P_PRIZE_SINGLE,
    P_QUADRA,
    P_QUINA,
    P_SENA,
    SIMPLE_PAIR_BOUND,
    TICKET_SIZE,
    TOTAL_COMBINATIONS,
    TOTAL_PAIRS,
    TOTAL_PRIZE_COMBINATIONS,
    TOTAL_TRIPLES,
    UNIVERSE_SIZE,
)
from megapack.math_core import compute_theoretical_metrics


def test_exact_binomial_counts():
    assert UNIVERSE_SIZE == 60
    assert TICKET_SIZE == 6
    assert MAX_OVERLAP == 1
    assert TOTAL_COMBINATIONS == 50_063_860
    assert TOTAL_PAIRS == 1_770
    assert TOTAL_TRIPLES == 34_220
    assert sum(HIT_COUNTS.values()) == TOTAL_COMBINATIONS
    assert HIT_COUNTS[6] == 1
    assert HIT_COUNTS[5] == 324
    assert HIT_COUNTS[4] == 21_465
    assert TOTAL_PRIZE_COMBINATIONS == 21_790


def test_packing_upper_bounds():
    assert MAX_ELEMENT_DEGREE == 11
    assert JOHNSON_BOUND == 110
    assert SIMPLE_PAIR_BOUND == 118
    assert JOHNSON_BOUND <= SIMPLE_PAIR_BOUND


def test_exact_default_n75_probability():
    m = compute_theoretical_metrics(DEFAULT_N)
    p = m["portfolio"]["p_any_prize_packing"]
    odds = m["portfolio"]["odds_any_prize_packing"]
    assert math.isclose(p, 75 * P_PRIZE_SINGLE, rel_tol=1e-12)
    assert math.isclose(p * 100, 3.264331, abs_tol=1e-4)
    assert math.isclose(odds, 30.6341, abs_tol=1e-3)
    assert math.isclose(P_QUADRA + P_QUINA + P_SENA, P_PRIZE_SINGLE, rel_tol=1e-12)
    assert m["portfolio"]["p_multi_prize_packing"] == 0.0
    assert m["portfolio"]["exclusivity_proof_max_sum"] == 7
    assert m["portfolio"]["exclusivity_proof_required_for_two_prizes"] == 8


def test_invalid_n_raises():
    with pytest.raises(ValueError):
        compute_theoretical_metrics(0)
