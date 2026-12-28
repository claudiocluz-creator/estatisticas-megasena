"""MegaPack 60 — Combinatorial packing P(60, 6, 2) generator and lab."""

from .auditor import audit_packing
from .constants import (
    DEFAULT_N,
    JOHNSON_BOUND,
    MAX_ELEMENT_DEGREE,
    MAX_OVERLAP,
    SIMPLE_PAIR_BOUND,
    TICKET_SIZE,
    TOTAL_COMBINATIONS,
    TOTAL_PAIRS,
    TOTAL_TRIPLES,
    UNIVERSE_SIZE,
)
from .generator import generate_packing, generate_random_portfolio
from .math_core import compute_theoretical_metrics
from .simulator import run_monte_carlo_comparison

__all__ = [
    "DEFAULT_N",
    "JOHNSON_BOUND",
    "MAX_ELEMENT_DEGREE",
    "MAX_OVERLAP",
    "SIMPLE_PAIR_BOUND",
    "TICKET_SIZE",
    "TOTAL_COMBINATIONS",
    "TOTAL_PAIRS",
    "TOTAL_TRIPLES",
    "UNIVERSE_SIZE",
    "audit_packing",
    "compute_theoretical_metrics",
    "generate_packing",
    "generate_random_portfolio",
    "run_monte_carlo_comparison",
]
