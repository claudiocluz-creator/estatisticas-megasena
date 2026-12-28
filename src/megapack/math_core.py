"""Exact probability calculations and theoretical guarantees for P(60, 6, 2)."""

from __future__ import annotations

from typing import Any

from .constants import (
    HIT_COUNTS,
    JOHNSON_BOUND,
    MAX_ELEMENT_DEGREE,
    MAX_OVERLAP,
    P_PRIZE_SINGLE,
    P_QUADRA,
    P_QUINA,
    P_SENA,
    PAIRS_PER_TICKET,
    PRIZE_MIN_HITS,
    SIMPLE_PAIR_BOUND,
    STRENGTH,
    TICKET_SIZE,
    TOTAL_COMBINATIONS,
    TOTAL_PAIRS,
    TOTAL_PRIZE_COMBINATIONS,
    TOTAL_TRIPLES,
    TRIPLES_PER_TICKET,
    UNIVERSE_SIZE,
)


def compute_theoretical_metrics(n: int) -> dict[str, Any]:
    """Return exact theoretical probability metrics for N tickets under P(60, 6, 2).

    Because |A_i ∩ A_j| <= 1, the events E_i = {|S ∩ A_i| >= 4} are strictly
    mutually exclusive:
        |S ∩ A_i| + |S ∩ A_j| <= |S| + |A_i ∩ A_j| <= 6 + 1 = 7 < 8.
    Therefore P(at least 1 prize) = N * p_prize exactly (zero overlap penalty).
    """
    if n < 1:
        raise ValueError("N deve ser maior ou igual a 1.")

    p_any_prize = min(1.0, n * P_PRIZE_SINGLE)
    p_quadra_any = min(1.0, n * P_QUADRA)
    p_quina_any = min(1.0, n * P_QUINA)
    p_sena_any = min(1.0, n * P_SENA)

    # Exact naive independence approximation for comparison (NOT exact for distinct
    # tickets without packing constraint, shown as baseline reference).
    p_indep_approx = 1.0 - (1.0 - P_PRIZE_SINGLE) ** n

    # Exact upper bound on covered pairs/triples if packing invariant holds.
    pairs_covered_if_packed = n * PAIRS_PER_TICKET
    triples_covered_if_packed = n * TRIPLES_PER_TICKET

    return {
        "n": n,
        "universe_size": UNIVERSE_SIZE,
        "ticket_size": TICKET_SIZE,
        "strength": STRENGTH,
        "max_overlap": MAX_OVERLAP,
        "prize_min_hits": PRIZE_MIN_HITS,
        "total_combinations": TOTAL_COMBINATIONS,
        "total_pairs": TOTAL_PAIRS,
        "total_triples": TOTAL_TRIPLES,
        "max_element_degree": MAX_ELEMENT_DEGREE,
        "simple_pair_bound": SIMPLE_PAIR_BOUND,
        "johnson_bound": JOHNSON_BOUND,
        "single_ticket": {
            "hit_counts": {str(h): HIT_COUNTS[h] for h in range(TICKET_SIZE + 1)},
            "prize_combinations": TOTAL_PRIZE_COMBINATIONS,
            "p_quadra": P_QUADRA,
            "p_quina": P_QUINA,
            "p_sena": P_SENA,
            "p_prize": P_PRIZE_SINGLE,
            "odds_prize": TOTAL_COMBINATIONS / TOTAL_PRIZE_COMBINATIONS,
        },
        "portfolio": {
            "expected_prizes": n * P_PRIZE_SINGLE,
            "p_any_prize_packing": p_any_prize,
            "p_any_prize_packing_pct": p_any_prize * 100.0,
            "odds_any_prize_packing": (1.0 / p_any_prize) if p_any_prize > 0 else float("inf"),
            "p_quadra_any": p_quadra_any,
            "p_quina_any": p_quina_any,
            "p_sena_any": p_sena_any,
            "p_multi_prize_packing": 0.0,
            "p_any_prize_independent_ref": p_indep_approx,
            "p_any_prize_independent_ref_pct": p_indep_approx * 100.0,
            "packing_gain_vs_indep_abs": p_any_prize - p_indep_approx,
            "packing_gain_vs_indep_rel_pct": (
                ((p_any_prize - p_indep_approx) / p_indep_approx) * 100.0
                if p_indep_approx > 0
                else 0.0
            ),
            "ideal_avg_degree": (n * TICKET_SIZE) / UNIVERSE_SIZE,
            "pairs_covered_if_packed": pairs_covered_if_packed,
            "pair_coverage_pct_if_packed": (pairs_covered_if_packed / TOTAL_PAIRS) * 100.0,
            "triples_covered_if_packed": triples_covered_if_packed,
            "triple_coverage_pct_if_packed": (triples_covered_if_packed / TOTAL_TRIPLES) * 100.0,
            "exclusivity_proof_max_sum": TICKET_SIZE + MAX_OVERLAP,
            "exclusivity_proof_required_for_two_prizes": 2 * PRIZE_MIN_HITS,
        },
    }
