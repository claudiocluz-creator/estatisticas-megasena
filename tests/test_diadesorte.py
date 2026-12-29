"""Tests for DiaPack 31 — Dia de Sorte exact packing D(2,7,31)=9 and P(31,7,3)."""

import itertools
import math

import pytest

from megapack.diadesorte import (
    DS_COLLISION_DRAWS_BY_OV,
    DS_EXACT_MAX_OV1,
    DS_TICKET_SIZE,
    DS_TOTAL_COMBINATIONS,
    DS_UNIVERSE,
    audit_diadesorte,
    backtest_diadesorte,
    compute_diadesorte_theory,
    compute_emphasis_degree_targets,
    emphasis_variance_bound_ok,
    generate_diadesorte_packing,
    generate_diadesorte_packing_emphasis,
    simulate_diadesorte,
    variance_bound_allows_ov1,
)


def test_diadesorte_exact_variance_bound_and_collisions():
    assert DS_TOTAL_COMBINATIONS == 2_629_575
    assert DS_EXACT_MAX_OV1 == 9
    assert variance_bound_allows_ov1(9) is True
    assert variance_bound_allows_ov1(10) is False
    assert DS_COLLISION_DRAWS_BY_OV[0] == 0
    assert DS_COLLISION_DRAWS_BY_OV[1] == 400
    assert DS_COLLISION_DRAWS_BY_OV[2] > DS_COLLISION_DRAWS_BY_OV[1]

    t = compute_diadesorte_theory(12)
    assert math.isclose(t["total_cost"], 30.0, rel_tol=1e-12)
    assert math.isclose(t["portfolio"]["p_any_month_balanced_pct"], 100.0, rel_tol=1e-12)


def test_diadesorte_exact_optimum_n9_ov1():
    res = generate_diadesorte_packing(n=9, max_overlap=1, seed=42, time_budget_s=10.0)
    assert res.success is True
    assert res.max_overlap_target == 1
    assert len(res.tickets) == 9
    for t in res.tickets:
        assert len(t) == DS_TICKET_SIZE
        assert t == sorted(t)
        assert all(1 <= v <= DS_UNIVERSE for v in t)
    for a, b in itertools.combinations(res.tickets, 2):
        assert len(set(a) & set(b)) <= 1

    audit = audit_diadesorte(res.tickets, res.months, max_overlap_allowed=1)
    assert audit["valid"] is True
    assert audit["violation_count"] == 0
    assert audit["max_overlap_found"] <= 1


def test_diadesorte_n12_auto_ov2_covers_all_12_months():
    res = generate_diadesorte_packing(n=12, seed=42, time_budget_s=6.0)
    assert res.success is True
    assert res.max_overlap_target == 2
    assert len(set(res.months)) == 12
    audit = audit_diadesorte(res.tickets, res.months)
    assert audit["valid"] is True
    assert audit["max_overlap_found"] <= 2
    assert audit["months"]["guaranteed_month_hit"] is True


def test_diadesorte_rejects_impossible_n10_ov1():
    with pytest.raises(ValueError, match="impossível"):
        generate_diadesorte_packing(n=10, max_overlap=1)


def test_diadesorte_backtest_and_simulation():
    res = generate_diadesorte_packing(n=12, seed=42, time_budget_s=6.0)
    bt = backtest_diadesorte(res.tickets, res.months)
    assert bt["n_draws"] >= 1383
    assert bt["month_hits"] == bt["n_draws"]
    assert bt["chi_square"]["df"] == 30
    assert math.isclose(bt["chi_square"]["correction_factor"], 1.25, rel_tol=1e-12)

    mc = simulate_diadesorte(res.tickets, n_draws=2_000, seed=7)
    assert mc["portfolios"]["packing"]["draws_with_any_prize"] >= 0


def test_emphasis_degree_targets_preserve_total_marks():
    nums = [11, 20, 24, 8, 6, 29, 27]
    targets = compute_emphasis_degree_targets(160, nums, 0.3)
    assert len(targets) == DS_UNIVERSE
    assert math.isclose(sum(targets), 160 * DS_TICKET_SIZE, rel_tol=1e-9)
    baseline = 160 * DS_TICKET_SIZE / DS_UNIVERSE
    for num in nums:
        assert math.isclose(targets[num - 1], baseline * 1.3, rel_tol=1e-9)
    for v in range(DS_UNIVERSE):
        if (v + 1) not in nums:
            assert targets[v] < baseline


def test_emphasis_degree_targets_rejects_impossible_pct():
    with pytest.raises(ValueError):
        compute_emphasis_degree_targets(160, list(range(1, 25)), 0.9)


def test_emphasis_variance_bound_ok_catches_extreme_case():
    targets = [159.0] * DS_UNIVERSE  # every vertex in nearly every ticket: impossible
    assert emphasis_variance_bound_ok(160, 3, targets) is False
    baseline_targets = [160 * DS_TICKET_SIZE / DS_UNIVERSE] * DS_UNIVERSE
    assert emphasis_variance_bound_ok(160, 3, baseline_targets) is True


def test_generate_diadesorte_packing_emphasis_n160():
    nums = [11, 20, 24, 8, 6, 29, 27]
    res = generate_diadesorte_packing_emphasis(
        n=160, emphasis_numbers=nums, emphasis_pct=0.3, seed=42, time_budget_s=20.0
    )
    assert res.success is True
    assert res.achieved_n == 160
    assert res.max_overlap_target == 3
    for t in res.tickets:
        assert len(t) == DS_TICKET_SIZE
        assert len(set(t)) == DS_TICKET_SIZE
        assert all(1 <= v <= DS_UNIVERSE for v in t)
    for a, b in itertools.combinations(res.tickets, 2):
        assert len(set(a) & set(b)) <= 3

    audit = audit_diadesorte(res.tickets, res.months, max_overlap_allowed=3)
    assert audit["valid"] is True
    assert audit["violation_count"] == 0

    baseline = 160 * DS_TICKET_SIZE / DS_UNIVERSE
    for num in nums:
        achieved = res.emphasis_achieved[num]
        assert achieved > baseline  # genuinely boosted vs. the unweighted mean
    assert res.emphasis_pct == 0.3
    assert sorted(res.emphasis_numbers) == sorted(nums)


def test_generate_diadesorte_packing_emphasis_rejects_bad_input():
    with pytest.raises(ValueError):
        generate_diadesorte_packing_emphasis(n=160, emphasis_numbers=[], emphasis_pct=0.3)
    with pytest.raises(ValueError):
        generate_diadesorte_packing_emphasis(n=160, emphasis_numbers=[1, 99], emphasis_pct=0.3)
    with pytest.raises(ValueError):
        generate_diadesorte_packing_emphasis(n=160, emphasis_numbers=[1, 2], emphasis_pct=1.5)
