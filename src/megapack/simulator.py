"""Vectorized NumPy Monte Carlo simulator for P(60, 6, 2) empirical validation."""

from __future__ import annotations

import math
import time
from typing import Any

import numpy as np

from .constants import (
    P_PRIZE_SINGLE,
    PRIZE_MIN_HITS,
    SINGLE_TICKET_PROBS,
    TICKET_SIZE,
    UNIVERSE_SIZE,
)
from .generator import generate_random_portfolio


def _tickets_to_matrix(tickets: list[list[int]]) -> np.ndarray:
    """Convert a list of 1-based tickets into an (N, 60) float32 incidence matrix."""
    n = len(tickets)
    mat = np.zeros((n, UNIVERSE_SIZE), dtype=np.float32)
    for i, ticket in enumerate(tickets):
        for v in ticket:
            mat[i, v - 1] = 1.0
    return mat


def _generate_clustered_portfolio(n: int, seed: int | None = None, pool_size: int = 12) -> tuple[list[list[int]], int]:
    """Generate N distinct tickets drawn from a smaller subset to illustrate overlap penalty.

    Strictly for empirical comparison (demonstrates why overlapping tickets produce
    simultaneous prizes and lower P(at least 1 prize)).
    Returns (tickets, effective_pool_size).
    """
    eff_pool = max(TICKET_SIZE, min(UNIVERSE_SIZE, pool_size))
    # Ensure C(eff_pool, 6) >= n
    while math.comb(eff_pool, TICKET_SIZE) < n and eff_pool < UNIVERSE_SIZE:
        eff_pool += 1
    rng = np.random.default_rng(seed)
    pool = np.sort(rng.choice(UNIVERSE_SIZE, size=eff_pool, replace=False) + 1)
    seen: set[tuple[int, ...]] = set()
    tickets: list[list[int]] = []
    while len(tickets) < n:
        pick = tuple(sorted(int(x) for x in rng.choice(pool, size=TICKET_SIZE, replace=False)))
        if pick not in seen:
            seen.add(pick)
            tickets.append(list(pick))
    tickets.sort()
    return tickets, eff_pool


def _evaluate_portfolio_batch(
    draws_mat: np.ndarray,
    port_mat: np.ndarray,
    stats: dict[str, Any],
) -> None:
    """Accumulate exact hit & prize statistics for a batch of draws against one portfolio."""
    # Integer values in 0..6 are represented exactly in float32 BLAS matmul.
    hits = np.rint(draws_mat @ port_mat.T).astype(np.int8)

    # Full hit distribution across all (draw, ticket) evaluations
    for h in range(TICKET_SIZE + 1):
        stats["hit_counts"][h] += int((hits == h).sum())

    prizes_per_draw = (hits >= PRIZE_MIN_HITS).sum(axis=1)
    quadras = (hits == 4).sum(axis=1)
    quinas = (hits == 5).sum(axis=1)
    senas = (hits == 6).sum(axis=1)

    stats["total_quadras"] += int(quadras.sum())
    stats["total_quinas"] += int(quinas.sum())
    stats["total_senas"] += int(senas.sum())
    stats["total_prizes"] += int(prizes_per_draw.sum())
    stats["sum_prizes_sq"] += int((prizes_per_draw.astype(np.int64) ** 2).sum())

    stats["draws_0"] += int((prizes_per_draw == 0).sum())
    stats["draws_1"] += int((prizes_per_draw == 1).sum())
    stats["draws_2"] += int((prizes_per_draw == 2).sum())
    stats["draws_3plus"] += int((prizes_per_draw >= 3).sum())
    batch_max = int(prizes_per_draw.max()) if prizes_per_draw.size else 0
    if batch_max > stats["max_prizes_single_draw"]:
        stats["max_prizes_single_draw"] = batch_max


def _new_stats() -> dict[str, Any]:
    return {
        "hit_counts": [0] * (TICKET_SIZE + 1),
        "total_quadras": 0,
        "total_quinas": 0,
        "total_senas": 0,
        "total_prizes": 0,
        "sum_prizes_sq": 0,
        "draws_0": 0,
        "draws_1": 0,
        "draws_2": 0,
        "draws_3plus": 0,
        "max_prizes_single_draw": 0,
    }


def _finalize_stats(
    label: str,
    n_tickets: int,
    n_draws: int,
    stats: dict[str, Any],
    max_overlap: int,
) -> dict[str, Any]:
    draws_any = n_draws - stats["draws_0"]
    p_any = draws_any / n_draws
    # 95% confidence interval half-width (normal approx)
    ci95 = 1.96 * math.sqrt(max(0.0, p_any * (1.0 - p_any)) / n_draws)

    mean_prizes = stats["total_prizes"] / n_draws
    mean_sq = stats["sum_prizes_sq"] / n_draws
    var_prizes = max(0.0, mean_sq - mean_prizes * mean_prizes)
    mean_prizes_given_win = (stats["total_prizes"] / draws_any) if draws_any > 0 else 0.0
    conservation_product = p_any * mean_prizes_given_win
    draws_multi = stats["draws_2"] + stats["draws_3plus"]

    total_evals = n_draws * n_tickets
    hit_dist = [
        {
            "hits": h,
            "observed_count": stats["hit_counts"][h],
            "observed_pct": (stats["hit_counts"][h] / total_evals) * 100.0,
            "theoretical_pct": SINGLE_TICKET_PROBS[h] * 100.0,
        }
        for h in range(TICKET_SIZE + 1)
    ]

    return {
        "label": label,
        "n_tickets": n_tickets,
        "max_overlap": max_overlap,
        "draws_with_any_prize": draws_any,
        "draws_0_prizes": stats["draws_0"],
        "draws_1_prize": stats["draws_1"],
        "draws_2_prizes": stats["draws_2"],
        "draws_3plus_prizes": stats["draws_3plus"],
        "draws_multi_prize": draws_multi,
        "multi_prize_rate_pct": (draws_multi / n_draws) * 100.0,
        "max_prizes_single_draw": stats["max_prizes_single_draw"],
        "total_prizes": stats["total_prizes"],
        "total_quadras": stats["total_quadras"],
        "total_quinas": stats["total_quinas"],
        "total_senas": stats["total_senas"],
        "empirical_p_any_prize": p_any,
        "empirical_p_any_prize_pct": p_any * 100.0,
        "ci95_pct": ci95 * 100.0,
        "empirical_odds": (1.0 / p_any) if p_any > 0 else None,
        "mean_prizes_per_draw": mean_prizes,
        "var_prizes_per_draw": var_prizes,
        "mean_prizes_given_win": mean_prizes_given_win,
        "conservation_product": conservation_product,
        "conservation_error_abs": abs(conservation_product - (n_tickets * P_PRIZE_SINGLE)),
        "hit_distribution": hit_dist,
    }


def _max_pairwise_overlap(mat: np.ndarray) -> int:
    n = mat.shape[0]
    if n < 2:
        return 0
    gram = np.rint(mat @ mat.T).astype(np.int16)
    iu = np.triu_indices(n, k=1)
    return int(gram[iu].max())


def run_monte_carlo_comparison(
    packing_tickets: list[list[int]],
    n_draws: int = 50_000,
    seed: int | None = None,
    include_clustered: bool = True,
    clustered_pool_size: int = 12,
    batch_size: int = 5_000,
) -> dict[str, Any]:
    """Run paired Monte Carlo draws comparing packing vs random (and clustered) portfolios.

    All portfolios are evaluated against the exact same sequence of simulated draws
    (common random numbers) to minimize comparison variance.
    """
    if not packing_tickets:
        raise ValueError("Carteira de empacotamento vazia.")
    if n_draws < 100:
        raise ValueError("Informe ao menos 100 sorteios simulados.")
    if n_draws > 500_000:
        raise ValueError("Limite máximo de simulação: 500.000 sorteios por execução.")

    t0 = time.perf_counter()
    n_tickets = len(packing_tickets)
    actual_seed = seed if seed is not None else int(np.random.SeedSequence().entropy % (2**31 - 1))
    rng = np.random.default_rng(actual_seed)

    # Build comparison portfolios with distinct seeds derived from actual_seed
    random_tickets = generate_random_portfolio(n_tickets, seed=actual_seed + 1)
    pack_mat = _tickets_to_matrix(packing_tickets)
    rand_mat = _tickets_to_matrix(random_tickets)

    pack_max_ov = _max_pairwise_overlap(pack_mat)
    rand_max_ov = _max_pairwise_overlap(rand_mat)

    portfolios: dict[str, tuple[np.ndarray, dict[str, Any], int, str]] = {
        "packing": (pack_mat, _new_stats(), pack_max_ov, "MegaPack P(60,6,2)"),
        "random": (rand_mat, _new_stats(), rand_max_ov, "Aleatória (sem restrição)"),
    }
    effective_pool_size: int | None = None
    if include_clustered and n_tickets >= 2:
        clustered_tickets, effective_pool_size = _generate_clustered_portfolio(
            n_tickets,
            seed=actual_seed + 2,
            pool_size=clustered_pool_size,
        )
        clust_mat = _tickets_to_matrix(clustered_tickets)
        clust_max_ov = _max_pairwise_overlap(clust_mat)
        portfolios["clustered"] = (
            clust_mat,
            _new_stats(),
            clust_max_ov,
            f"Fechamento concentrado ({effective_pool_size} dezenas)",
        )

    remaining = n_draws
    while remaining > 0:
        cur = min(batch_size, remaining)
        # Uniform random 6-subsets from 0..59 using argpartition (exact uniform distribution)
        picks = np.argpartition(rng.random((cur, UNIVERSE_SIZE)), TICKET_SIZE, axis=1)[:, :TICKET_SIZE]
        draws_mat = np.zeros((cur, UNIVERSE_SIZE), dtype=np.float32)
        draws_mat[np.arange(cur)[:, None], picks] = 1.0

        for mat, stats, _, _ in portfolios.values():
            _evaluate_portfolio_batch(draws_mat, mat, stats)
        remaining -= cur

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    theoretical_p_any = min(1.0, n_tickets * P_PRIZE_SINGLE)

    results = {
        key: _finalize_stats(label, n_tickets, n_draws, stats, max_ov)
        for key, (_, stats, max_ov, label) in portfolios.items()
    }

    return {
        "n_tickets": n_tickets,
        "n_draws": n_draws,
        "seed": actual_seed,
        "elapsed_ms": round(elapsed_ms, 2),
        "clustered_pool_size": effective_pool_size,
        "theoretical_expected_prizes_per_draw": n_tickets * P_PRIZE_SINGLE,
        "theoretical_p_any_prize_pct": theoretical_p_any * 100.0,
        "theoretical_odds_any_prize": (1.0 / theoretical_p_any) if theoretical_p_any > 0 else None,
        "portfolios": results,
    }
