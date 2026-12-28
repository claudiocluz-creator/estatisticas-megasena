"""Tests for the vectorized NumPy Monte Carlo simulator."""

import math
import pytest

from megapack.generator import generate_packing
from megapack.simulator import run_monte_carlo_comparison


def test_packing_never_wins_multiple_prizes():
    # Use a deterministic packing and simulate 30,000 draws
    packing = generate_packing(n=75, seed=101).tickets
    sim = run_monte_carlo_comparison(
        packing_tickets=packing,
        n_draws=30_000,
        seed=2026,
        include_clustered=True,
        clustered_pool_size=12,
    )
    assert sim["clustered_pool_size"] == 12
    pack_stats = sim["portfolios"]["packing"]
    clust_stats = sim["portfolios"]["clustered"]

    # Mathematical guarantee: strictly zero multi-prize draws for valid P(60,6,2)
    assert pack_stats["max_overlap"] <= 1
    assert pack_stats["draws_multi_prize"] == 0
    assert pack_stats["max_prizes_single_draw"] <= 1
    assert pack_stats["draws_with_any_prize"] == pack_stats["total_prizes"]
    if pack_stats["draws_with_any_prize"] > 0:
        assert math.isclose(pack_stats["mean_prizes_given_win"], 1.0, rel_tol=1e-12)
    # Conservation law identity: P(win) * E[prizes | win] == E[prizes]
    assert math.isclose(
        pack_stats["conservation_product"],
        pack_stats["mean_prizes_per_draw"],
        rel_tol=1e-12,
    )
    assert math.isclose(
        clust_stats["conservation_product"],
        clust_stats["mean_prizes_per_draw"],
        rel_tol=1e-12,
    )

    # Empirical hit distribution sums cleanly
    assert sum(row["observed_count"] for row in pack_stats["hit_distribution"]) == 30_000 * 75

    # Clustered 12-number wheel has high overlap and produces simultaneous prizes
    assert clust_stats["max_overlap"] >= 4
    assert clust_stats["draws_multi_prize"] > 0
    assert clust_stats["mean_prizes_given_win"] > 1.5
    assert clust_stats["empirical_p_any_prize"] < pack_stats["empirical_p_any_prize"]


def test_adversarial_worst_case_draw_has_at_most_one_prize():
    """Explicitly test draws constructed to hit 6 numbers of any ticket A_i."""
    packing = generate_packing(n=75, seed=314).tickets
    for draw in packing:
        draw_set = set(draw)
        prizes = sum(1 for ticket in packing if len(draw_set & set(ticket)) >= 4)
        assert prizes == 1


def test_simulator_validation():
    with pytest.raises(ValueError):
        run_monte_carlo_comparison([], n_draws=1000)
    with pytest.raises(ValueError):
        run_monte_carlo_comparison([[1, 2, 3, 4, 5, 6]], n_draws=10)
