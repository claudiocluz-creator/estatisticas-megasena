"""Exact combinatorial constants for Mega-Sena packing P(60, 6, 2)."""

from __future__ import annotations

import math

UNIVERSE_SIZE: int = 60
TICKET_SIZE: int = 6
STRENGTH: int = 2
MAX_OVERLAP: int = STRENGTH - 1  # |A_i ∩ A_j| <= 1 for all i != j
PRIZE_MIN_HITS: int = 4  # Quadra (4), Quina (5), Sena (6)

DEFAULT_N: int = 75

# Exact binomial counts
TOTAL_COMBINATIONS: int = math.comb(UNIVERSE_SIZE, TICKET_SIZE)  # 50,063,860
TOTAL_PAIRS: int = math.comb(UNIVERSE_SIZE, 2)  # 1,770
PAIRS_PER_TICKET: int = math.comb(TICKET_SIZE, 2)  # 15
TOTAL_TRIPLES: int = math.comb(UNIVERSE_SIZE, 3)  # 34,220
TRIPLES_PER_TICKET: int = math.comb(TICKET_SIZE, 3)  # 20
TOTAL_QUADS: int = math.comb(UNIVERSE_SIZE, 4)  # 487,635
QUADS_PER_TICKET: int = math.comb(TICKET_SIZE, 4)  # 15

# Packing upper bounds for P(60, 6, 2)
# Every ticket containing x covers (k-1)=5 distinct other elements without overlap:
MAX_ELEMENT_DEGREE: int = (UNIVERSE_SIZE - 1) // (TICKET_SIZE - 1)  # 11
SIMPLE_PAIR_BOUND: int = TOTAL_PAIRS // PAIRS_PER_TICKET  # 118
# Johnson bound: D(2, 6, 60) <= floor((60 / 6) * floor(59 / 5)) = 110
JOHNSON_BOUND: int = (UNIVERSE_SIZE * MAX_ELEMENT_DEGREE) // TICKET_SIZE  # 110

# Exact hypergeometric hit counts for a single 6-number ticket against a 6-number draw
HIT_COUNTS: dict[int, int] = {
    h: math.comb(TICKET_SIZE, h) * math.comb(UNIVERSE_SIZE - TICKET_SIZE, TICKET_SIZE - h)
    for h in range(TICKET_SIZE + 1)
}
PRIZE_HIT_COUNTS: dict[int, int] = {
    h: HIT_COUNTS[h] for h in range(PRIZE_MIN_HITS, TICKET_SIZE + 1)
}
TOTAL_PRIZE_COMBINATIONS: int = sum(PRIZE_HIT_COUNTS.values())  # 21,790

# Exact single-ticket probabilities
SINGLE_TICKET_PROBS: dict[int, float] = {
    h: count / TOTAL_COMBINATIONS for h, count in HIT_COUNTS.items()
}
P_QUADRA: float = SINGLE_TICKET_PROBS[4]
P_QUINA: float = SINGLE_TICKET_PROBS[5]
P_SENA: float = SINGLE_TICKET_PROBS[6]
P_PRIZE_SINGLE: float = TOTAL_PRIZE_COMBINATIONS / TOTAL_COMBINATIONS  # ~0.0004352441

PRIZE_LABELS: dict[int, str] = {
    4: "Quadra",
    5: "Quina",
    6: "Sena",
}
