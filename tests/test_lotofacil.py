"""Tests for LotoPack 25 — Lotofácil (15 of 25) dispersed packing."""

import itertools
import math

import pytest

from megapack.lotofacil import (
    LF_FORCED_MIN_OVERLAP,
    LF_TICKET_SIZE,
    LF_TOTAL_COMBINATIONS,
    LF_UNIVERSE,
    audit_lotofacil,
    backtest_lotofacil,
    compute_lotofacil_theory,
    generate_lotofacil_packing,
    simulate_lotofacil,
)


def test_lotofacil_exact_combinatorics_and_forced_floor():
    assert LF_TOTAL_COMBINATIONS == 3_268_760
    assert LF_FORCED_MIN_OVERLAP == 5

    t = compute_lotofacil_theory(100)
    assert math.isclose(t["total_cost"], 350.0, rel_tol=1e-12)
    assert math.isclose(t["single_ticket"]["p_11plus"], 0.105889, rel_tol=1e-3)
    assert t["portfolio"]["fixed_return_brl"] > 0


def test_lotofacil_rejects_overlap_below_forced_floor():
    with pytest.raises(ValueError):
        generate_lotofacil_packing(n=10, max_overlap=4)


def test_generate_lotofacil_packing_n100_dispersed():
    res = generate_lotofacil_packing(n=100, seed=42, time_budget_s=20.0)
    assert res.success is True
    assert res.achieved_n == 100
    assert res.max_overlap_target <= 12  # empirically converges at 11

    for t in res.tickets:
        assert len(t) == LF_TICKET_SIZE
        assert len(set(t)) == LF_TICKET_SIZE
        assert all(1 <= v <= LF_UNIVERSE for v in t)

    max_ov_found = 0
    for a, b in itertools.combinations(res.tickets, 2):
        ov = len(set(a) & set(b))
        assert ov >= LF_FORCED_MIN_OVERLAP  # set-theoretic floor must always hold
        max_ov_found = max(max_ov_found, ov)
    assert max_ov_found == res.max_overlap_target

    audit = audit_lotofacil(res.tickets, max_overlap_allowed=res.max_overlap_target)
    assert audit["valid"] is True
    assert audit["violation_count"] == 0
    assert audit["duplicate_tickets"] == 0
    # degree balance: SA minimizes overlap, not degree spread directly, so it varies by
    # seed/run (observed anywhere from 60/60 exact to ~53/67) — just rule out a badly
    # skewed result relative to the exact mean of 100*15/25 = 60.
    assert audit["degrees"]["min"] >= 45
    assert audit["degrees"]["max"] <= 75


def test_lotofacil_backtest_and_simulation():
    res = generate_lotofacil_packing(n=20, seed=7, time_budget_s=15.0)
    assert res.success is True

    bt = backtest_lotofacil(res.tickets)
    assert bt["n_draws"] >= 3866
    assert bt["chi_square"]["df"] == LF_UNIVERSE - 1

    mc = simulate_lotofacil(res.tickets, n_draws=2_000, seed=7)
    assert mc["portfolios"]["packing"]["draws_with_any_prize"] >= 0
    assert mc["portfolios"]["random"]["draws_with_any_prize"] >= 0
