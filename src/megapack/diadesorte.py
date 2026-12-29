"""DiaPack 31 — Combinatorial packing lab for Dia de Sorte (7 of 31 + Mês da Sorte).

Exact combinatorial results proved and implemented in this module:
  - Universe: V = {1, ..., 31}, ticket size k = 7, total C(31, 7) = 2,629,575.
  - Pair-degree variance bound for |A_i ∩ A_j| <= 1:
        sum_{v=1}^{31} d_v (d_v - 1) <= N (N - 1)
    For N = 10: min sum d_v(d_v - 1) = 94 > 90 => IMPOSSIBLE!
    Therefore D(2, 7, 31) <= 9 (MUCH tighter than the naive Johnson bound of 22).
  - Constructive optimum: N = 9 IS achievable with |A_i ∩ A_j| <= 1, so D(2, 7, 31) = 9 EXACTLY!
  - For N >= 10 (e.g. N = 12 to guarantee hitting 1 Mês da Sorte every draw),
    the minimum achievable pairwise overlap is |A_i ∩ A_j| <= 2, i.e. P(31, 7, 3).
"""

from __future__ import annotations

import csv
import itertools
import math
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from .backtest import _chi2_upper_pvalue

DS_UNIVERSE: int = 31
DS_TICKET_SIZE: int = 7
DS_PRIZE_MIN_HITS: int = 4
DS_TICKET_PRICE: float = 2.50

DS_TOTAL_COMBINATIONS: int = math.comb(DS_UNIVERSE, DS_TICKET_SIZE)  # 2,629,575
DS_TOTAL_PAIRS: int = math.comb(DS_UNIVERSE, 2)  # 465
DS_NAIVE_JOHNSON_BOUND: int = (DS_UNIVERSE * ((DS_UNIVERSE - 1) // (DS_TICKET_SIZE - 1))) // DS_TICKET_SIZE  # 22
DS_EXACT_MAX_OV1: int = 9  # Proved exact optimum D(2, 7, 31) = 9!
DS_MAX_UI_N: int = 24
DS_MAX_EMPHASIS_N: int = 300

DS_MONTHS: tuple[str, ...] = (
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
)

# Post July 2025 Caixa fixed prizes
DS_FIXED_PRIZES: dict[int, float] = {4: 5.00, 5: 25.00}
DS_MONTH_PRIZE: float = 2.50

# Exact hypergeometric hit counts for 7-from-31
DS_HIT_COUNTS: dict[int, int] = {
    h: math.comb(DS_TICKET_SIZE, h) * math.comb(DS_UNIVERSE - DS_TICKET_SIZE, DS_TICKET_SIZE - h)
    for h in range(DS_TICKET_SIZE + 1)
}
DS_PRIZE_COMBINATIONS: int = sum(DS_HIT_COUNTS[h] for h in range(DS_PRIZE_MIN_HITS, DS_TICKET_SIZE + 1))
DS_P_PRIZE_SINGLE: float = DS_PRIZE_COMBINATIONS / DS_TOTAL_COMBINATIONS

DEFAULT_HISTORY_PATH: Path = Path(__file__).resolve().parents[2] / "data" / "diadesorte_historico.csv"


def exact_pair_collision_draws(overlap: int) -> int:
    """Exact number of 7-from-31 draws where both tickets with given overlap hit >= 4."""
    excl = DS_TICKET_SIZE - overlap
    outside = DS_UNIVERSE - (2 * DS_TICKET_SIZE - overlap)
    total = 0
    for m in range(0, min(overlap, DS_TICKET_SIZE) + 1):
        for r1 in range(0, min(excl, DS_TICKET_SIZE - m) + 1):
            if m + r1 < DS_PRIZE_MIN_HITS:
                continue
            for r2 in range(0, min(excl, DS_TICKET_SIZE - m - r1) + 1):
                if m + r2 < DS_PRIZE_MIN_HITS:
                    continue
                rem = DS_TICKET_SIZE - m - r1 - r2
                if 0 <= rem <= outside:
                    total += (
                        math.comb(overlap, m)
                        * math.comb(excl, r1)
                        * math.comb(excl, r2)
                        * math.comb(outside, rem)
                    )
    return total


DS_COLLISION_DRAWS_BY_OV: dict[int, int] = {
    ov: exact_pair_collision_draws(ov) for ov in range(DS_TICKET_SIZE + 1)
}


def variance_bound_allows_ov1(n: int) -> bool:
    """Check sum d_v(d_v - 1) <= N(N - 1) necessary condition for |A_i ∩ A_j| <= 1."""
    if n <= 1:
        return True
    q, r = divmod(DS_TICKET_SIZE * n, DS_UNIVERSE)
    min_sum = r * (q + 1) * q + (DS_UNIVERSE - r) * q * (q - 1)
    return min_sum <= n * (n - 1)


def compute_emphasis_degree_targets(
    n: int, emphasis_numbers: list[int], emphasis_pct: float
) -> list[float]:
    """Compute a per-vertex target degree (0-indexed) that gives extra weight to
    ``emphasis_numbers`` while keeping the total mark count sum(d_v) == n * 7 exact.

    baseline = n*7/31 (the degree every number would have if marks were split evenly).
    high = baseline * (1 + emphasis_pct)   -> target for each emphasized number.
    low  = whatever is left, split evenly across the other 31 - m numbers, so the
           total still adds up to n*7 marks (never invents or removes marks).
    """
    baseline = n * DS_TICKET_SIZE / DS_UNIVERSE
    high = baseline * (1.0 + emphasis_pct)
    m = len(emphasis_numbers)
    rest = DS_UNIVERSE - m
    total_marks = n * DS_TICKET_SIZE
    low = (total_marks - m * high) / rest if rest > 0 else 0.0
    if low < 1.0:
        raise ValueError(
            f"emphasis_pct={emphasis_pct:.0%} com {m} números é alto demais para N={n}: "
            f"sobraria grau médio {low:.2f} para as outras {rest} dezenas (mínimo prático: 1)."
        )
    targets = [low] * DS_UNIVERSE
    for num in emphasis_numbers:
        targets[num - 1] = high
    return targets


def emphasis_variance_bound_ok(n: int, max_ov: int, targets: list[float]) -> bool:
    """Necessary condition: sum_v C(d_v, 2) <= max_ov * C(n, 2) (pair-collision counting:
    for any two tickets i, j, overlap(i,j) <= max_ov; summing overlap(i,j) over all pairs
    equals sum_v C(d_v, 2), so the RHS caps how skewed the degree sequence can be)."""
    if n <= 1:
        return True
    needed = sum(t * (t - 1) / 2.0 for t in targets)
    cap = max_ov * math.comb(n, 2)
    return needed <= cap


@dataclass
class DiaDeSorteResult:
    tickets: list[list[int]]
    months: list[str]
    target_n: int
    achieved_n: int
    max_overlap_target: int
    seed: int
    elapsed_ms: float
    restarts: int
    success: bool
    emphasis_numbers: list[int] | None = None
    emphasis_pct: float | None = None
    emphasis_targets: dict[int, float] | None = None
    emphasis_achieved: dict[int, int] | None = None


def assign_balanced_months(n: int, seed: int | None = None) -> list[str]:
    """Assign the 12 months as evenly as possible across N tickets."""
    rng = random.Random(seed)
    order = list(DS_MONTHS)
    rng.shuffle(order)
    months: list[str] = []
    while len(months) < n:
        rem = n - len(months)
        if rem >= len(order):
            months.extend(order)
        else:
            months.extend(order[:rem])
        rng.shuffle(order)
    return months


def _sa_solve(
    target_n: int,
    max_ov: int,
    rng: random.Random,
    max_iters: int = 80_000,
) -> tuple[int, list[list[int]]]:
    """Simulated annealing minimizing sum_{i<j} max(0, |A_i ∩ A_j| - max_ov)."""
    blocks = [set(rng.sample(range(DS_UNIVERSE), DS_TICKET_SIZE)) for _ in range(target_n)]
    ov_mat = [[0] * target_n for _ in range(target_n)]
    pen = 0
    for i in range(target_n):
        for j in range(i + 1, target_n):
            ov = len(blocks[i] & blocks[j])
            ov_mat[i][j] = ov_mat[j][i] = ov
            if ov > max_ov:
                pen += ov - max_ov

    if pen == 0:
        return 0, sorted(sorted(v + 1 for v in b) for b in blocks)

    best_pen = pen
    best_blocks = [sorted(v + 1 for v in b) for b in blocks]
    temp = 1.5
    cooling = 0.99990

    for _ in range(max_iters):
        bi = rng.randrange(target_n)
        b = blocks[bi]
        old_v = rng.choice(tuple(b))
        new_v = rng.randrange(DS_UNIVERSE)
        while new_v in b:
            new_v = rng.randrange(DS_UNIVERSE)

        delta = 0
        changes: list[tuple[int, int]] = []
        for j in range(target_n):
            if j == bi:
                continue
            bj = blocks[j]
            d_ov = (1 if new_v in bj else 0) - (1 if old_v in bj else 0)
            if d_ov != 0:
                old_o = ov_mat[bi][j]
                new_o = old_o + d_ov
                old_p = old_o - max_ov if old_o > max_ov else 0
                new_p = new_o - max_ov if new_o > max_ov else 0
                delta += new_p - old_p
                changes.append((j, new_o))

        if delta <= 0 or rng.random() < math.exp(-delta / max(0.03, temp)):
            b.remove(old_v)
            b.add(new_v)
            for j, new_o in changes:
                ov_mat[bi][j] = ov_mat[j][bi] = new_o
            pen += delta
            if pen < best_pen:
                best_pen = pen
                best_blocks = [sorted(v + 1 for v in x) for x in blocks]
                if pen == 0:
                    return 0, sorted(best_blocks)
        temp *= cooling

    return best_pen, sorted(best_blocks)


def _sa_solve_weighted(
    target_n: int,
    max_ov: int,
    rng: random.Random,
    degree_targets: list[float],
    degree_weight: float = 0.08,
    max_iters: int = 150_000,
) -> tuple[int, float, list[list[int]]]:
    """Simulated annealing minimizing, in priority order:
      1) overlap-violation penalty: sum max(0, |A_i ∩ A_j| - max_ov)  (must reach 0)
      2) weighted squared deviation from the per-vertex degree_targets (best-effort)

    Overlap violations are scaled by OV_SCALE so the search always prefers a
    feasible packing over a better degree fit; degree fit is refined only among
    moves that do not worsen (or that fix) overlap feasibility.
    """
    OV_SCALE = 1000.0
    blocks = [set(rng.sample(range(DS_UNIVERSE), DS_TICKET_SIZE)) for _ in range(target_n)]
    ov_mat = [[0] * target_n for _ in range(target_n)]
    deg = [0] * DS_UNIVERSE
    for b in blocks:
        for v in b:
            deg[v] += 1
    ov_pen = 0
    for i in range(target_n):
        for j in range(i + 1, target_n):
            ov = len(blocks[i] & blocks[j])
            ov_mat[i][j] = ov_mat[j][i] = ov
            if ov > max_ov:
                ov_pen += ov - max_ov

    def _cost(v: int) -> float:
        return degree_weight * (deg[v] - degree_targets[v]) ** 2

    deg_pen = sum(_cost(v) for v in range(DS_UNIVERSE))

    best_ov_pen = ov_pen
    best_deg_pen = deg_pen
    best_blocks = [sorted(v + 1 for v in b) for b in blocks]
    temp = 1.5
    cooling = 0.99990

    for _ in range(max_iters):
        bi = rng.randrange(target_n)
        b = blocks[bi]
        old_v = rng.choice(tuple(b))
        new_v = rng.randrange(DS_UNIVERSE)
        while new_v in b:
            new_v = rng.randrange(DS_UNIVERSE)

        d_ov_pen = 0
        changes: list[tuple[int, int]] = []
        for j in range(target_n):
            if j == bi:
                continue
            bj = blocks[j]
            d_ov = (1 if new_v in bj else 0) - (1 if old_v in bj else 0)
            if d_ov != 0:
                old_o = ov_mat[bi][j]
                new_o = old_o + d_ov
                old_p = old_o - max_ov if old_o > max_ov else 0
                new_p = new_o - max_ov if new_o > max_ov else 0
                d_ov_pen += new_p - old_p
                changes.append((j, new_o))

        old_cost = _cost(old_v) + _cost(new_v)
        new_deg_old_v = deg[old_v] - 1
        new_deg_new_v = deg[new_v] + 1
        new_cost = (
            degree_weight * (new_deg_old_v - degree_targets[old_v]) ** 2
            + degree_weight * (new_deg_new_v - degree_targets[new_v]) ** 2
        )
        d_deg_pen = new_cost - old_cost
        delta = d_ov_pen * OV_SCALE + d_deg_pen

        if delta <= 0 or rng.random() < math.exp(-delta / max(0.03, temp)):
            b.remove(old_v)
            b.add(new_v)
            deg[old_v] -= 1
            deg[new_v] += 1
            for j, new_o in changes:
                ov_mat[bi][j] = ov_mat[j][bi] = new_o
            ov_pen += d_ov_pen
            deg_pen += d_deg_pen
            if (ov_pen, deg_pen) < (best_ov_pen, best_deg_pen):
                best_ov_pen = ov_pen
                best_deg_pen = deg_pen
                best_blocks = [sorted(v + 1 for v in x) for x in blocks]
                if ov_pen == 0 and deg_pen < 1e-6:
                    return 0, 0.0, sorted(best_blocks)
        temp *= cooling

    return best_ov_pen, best_deg_pen, sorted(best_blocks)


def generate_diadesorte_packing_emphasis(
    n: int,
    emphasis_numbers: list[int],
    emphasis_pct: float = 0.3,
    max_overlap: int | None = None,
    seed: int | None = None,
    time_budget_s: float = 20.0,
    degree_weight: float = 0.08,
) -> DiaDeSorteResult:
    """Generate N Dia de Sorte tickets where emphasis_numbers get a target degree
    boosted by emphasis_pct over the baseline mean (best-effort, soft target —
    |A_i ∩ A_j| <= max_overlap is always enforced as a hard constraint first).
    """
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("N deve ser um inteiro >= 1.")
    if n > DS_MAX_EMPHASIS_N:
        raise ValueError(f"N={n} excede o limite prático configurado ({DS_MAX_EMPHASIS_N}).")
    if not emphasis_numbers:
        raise ValueError("Informe ao menos um número para enfatizar.")
    nums = sorted(set(emphasis_numbers))
    if any(not isinstance(v, int) or v < 1 or v > DS_UNIVERSE for v in nums):
        raise ValueError(f"Números devem ser inteiros entre 1 e {DS_UNIVERSE}.")
    if not (0.0 < emphasis_pct <= 1.0):
        raise ValueError("emphasis_pct deve estar entre 0 e 1 (ex.: 0.3 = +30%).")

    target_ov = max_overlap if max_overlap is not None else (1 if n <= DS_EXACT_MAX_OV1 else 3)

    targets = compute_emphasis_degree_targets(n, nums, emphasis_pct)
    if not emphasis_variance_bound_ok(n, target_ov, targets):
        raise ValueError(
            f"Ênfase de {emphasis_pct:.0%} em {len(nums)} números com N={n} e sobreposição "
            f"máxima {target_ov} viola a cota de variância (sum C(d_v,2) > {target_ov}*C(N,2)) "
            "— reduza a % de ênfase, o número de dezenas enfatizadas, ou aumente max_overlap."
        )

    actual_seed = seed if seed is not None else random.SystemRandom().randrange(0, 2**31 - 1)
    rng = random.Random(actual_seed)
    t0 = time.perf_counter()

    best_ov_pen = 10**9
    best_deg_pen = float("inf")
    best_tickets: list[list[int]] = []
    restarts = 0

    while (time.perf_counter() - t0) < time_budget_s:
        restarts += 1
        ov_pen, deg_pen, blks = _sa_solve_weighted(
            n, target_ov, rng, targets, degree_weight=degree_weight, max_iters=150_000
        )
        if (ov_pen, deg_pen) < (best_ov_pen, best_deg_pen):
            best_ov_pen = ov_pen
            best_deg_pen = deg_pen
            best_tickets = blks
        if ov_pen == 0 and deg_pen < 1e-6:
            break

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    months = assign_balanced_months(len(best_tickets), seed=actual_seed + 99)

    achieved = [0] * DS_UNIVERSE
    for t in best_tickets:
        for v in t:
            achieved[v - 1] += 1

    return DiaDeSorteResult(
        tickets=best_tickets,
        months=months,
        target_n=n,
        achieved_n=len(best_tickets),
        max_overlap_target=target_ov,
        seed=actual_seed,
        elapsed_ms=round(elapsed_ms, 2),
        restarts=restarts,
        success=(best_ov_pen == 0),
        emphasis_numbers=nums,
        emphasis_pct=emphasis_pct,
        emphasis_targets={v: round(targets[v - 1], 3) for v in nums},
        emphasis_achieved={v: achieved[v - 1] for v in nums},
    )


def generate_diadesorte_packing(
    n: int = 9,
    max_overlap: int | None = None,
    seed: int | None = None,
    time_budget_s: float = 8.0,
) -> DiaDeSorteResult:
    """Generate N Dia de Sorte tickets with minimum pairwise overlap.

    By default chooses the tightest mathematically possible overlap:
      - N <= 9:  max_overlap = 1  (P(31, 7, 2) — exact optimum D(2, 7, 31) = 9)
      - N >= 10: max_overlap = 2  (P(31, 7, 3) — proved impossible for <= 1!)
    """
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("N deve ser um inteiro >= 1.")
    if n > DS_MAX_UI_N:
        raise ValueError(f"N={n} excede o limite prático configurado ({DS_MAX_UI_N}).")

    if max_overlap is None:
        target_ov = 1 if n <= DS_EXACT_MAX_OV1 else 2
    else:
        if max_overlap < 0 or max_overlap > 6:
            raise ValueError("max_overlap deve estar entre 0 e 6.")
        if max_overlap == 0 and n > DS_UNIVERSE // DS_TICKET_SIZE:
            raise ValueError(f"Com sobreposição 0, cabem no máximo {DS_UNIVERSE // DS_TICKET_SIZE} jogos em 31 dezenas.")
        if max_overlap == 1 and not variance_bound_allows_ov1(n):
            raise ValueError(
                f"N={n} com sobreposição ≤ 1 é matematicamente impossível pela cota de variância "
                f"(sum d(d-1) > N(N-1)). O máximo exato para P(31, 7, 2) é D(2, 7, 31) = {DS_EXACT_MAX_OV1}."
            )
        target_ov = max_overlap

    actual_seed = seed if seed is not None else random.SystemRandom().randrange(0, 2**31 - 1)
    rng = random.Random(actual_seed)
    t0 = time.perf_counter()

    best_pen = 10**9
    best_tickets: list[list[int]] = []
    restarts = 0
    iters_per_restart = 100_000 if (target_ov == 1 and n == 9) else 50_000

    while (time.perf_counter() - t0) < time_budget_s:
        restarts += 1
        pen, blks = _sa_solve(n, target_ov, rng, max_iters=iters_per_restart)
        if pen < best_pen:
            best_pen = pen
            best_tickets = blks
        if pen == 0:
            break

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    months = assign_balanced_months(len(best_tickets), seed=actual_seed + 99)
    return DiaDeSorteResult(
        tickets=best_tickets,
        months=months,
        target_n=n,
        achieved_n=len(best_tickets),
        max_overlap_target=target_ov,
        seed=actual_seed,
        elapsed_ms=round(elapsed_ms, 2),
        restarts=restarts,
        success=(best_pen == 0),
    )


def compute_diadesorte_theory(n: int = 9) -> dict[str, Any]:
    if n < 1 or n > DS_MAX_UI_N:
        raise ValueError(f"N deve estar entre 1 e {DS_MAX_UI_N}.")
    expected_prizes = n * DS_P_PRIZE_SINGLE
    return {
        "n": n,
        "universe_size": DS_UNIVERSE,
        "ticket_size": DS_TICKET_SIZE,
        "ticket_price": DS_TICKET_PRICE,
        "total_cost": round(n * DS_TICKET_PRICE, 2),
        "total_combinations": DS_TOTAL_COMBINATIONS,
        "total_pairs": DS_TOTAL_PAIRS,
        "naive_johnson_bound": DS_NAIVE_JOHNSON_BOUND,
        "exact_max_ov1": DS_EXACT_MAX_OV1,
        "recommended_max_overlap": 1 if n <= DS_EXACT_MAX_OV1 else 2,
        "single_ticket": {
            "hit_counts": {str(h): DS_HIT_COUNTS[h] for h in range(DS_TICKET_SIZE + 1)},
            "prize_combinations": DS_PRIZE_COMBINATIONS,
            "p_prize": DS_P_PRIZE_SINGLE,
            "odds_prize": DS_TOTAL_COMBINATIONS / DS_PRIZE_COMBINATIONS,
            "p_month": 1.0 / 12.0,
        },
        "portfolio": {
            "expected_number_prizes": expected_prizes,
            "p_any_number_prize_upper_pct": min(1.0, expected_prizes) * 100.0,
            "p_any_month_balanced_pct": min(1.0, n / 12.0) * 100.0,
            "expected_month_return_brl": (n / 12.0) * DS_MONTH_PRIZE,
            "collision_draws_by_overlap": {str(k): v for k, v in DS_COLLISION_DRAWS_BY_OV.items()},
        },
    }


def audit_diadesorte(
    tickets: list[list[int]],
    months: list[str] | None = None,
    max_overlap_allowed: int | None = None,
) -> dict[str, Any]:
    n = len(tickets)
    if max_overlap_allowed is None:
        max_overlap_allowed = 1 if n <= DS_EXACT_MAX_OV1 else 2

    overlap_hist = {str(h): 0 for h in range(DS_TICKET_SIZE + 1)}
    max_ov = 0
    violations = 0
    valid_tickets = True
    seen: set[tuple[int, ...]] = set()
    dups = 0
    degrees = [0] * DS_UNIVERSE
    covered_pairs: set[tuple[int, int]] = set()

    for t in tickets:
        if len(t) != DS_TICKET_SIZE or len(set(t)) != DS_TICKET_SIZE or any(x < 1 or x > DS_UNIVERSE for x in t):
            valid_tickets = False
            continue
        tup = tuple(sorted(t))
        if tup in seen:
            dups += 1
        seen.add(tup)
        for v in tup:
            degrees[v - 1] += 1
        for p in itertools.combinations(tup, 2):
            covered_pairs.add(p)

    sum_pair_collision_draws = 0
    for a, b in itertools.combinations(tickets, 2):
        ov = len(set(a) & set(b))
        overlap_hist[str(ov)] += 1
        sum_pair_collision_draws += DS_COLLISION_DRAWS_BY_OV[ov]
        if ov > max_ov:
            max_ov = ov
        if ov > max_overlap_allowed:
            violations += 1

    p_lower = (n * DS_PRIZE_COMBINATIONS - sum_pair_collision_draws) / DS_TOTAL_COMBINATIONS
    p_upper = (n * DS_PRIZE_COMBINATIONS) / DS_TOTAL_COMBINATIONS

    month_counts: dict[str, int] = {m: 0 for m in DS_MONTHS}
    if months:
        for m in months:
            if m in month_counts:
                month_counts[m] += 1

    return {
        "valid": valid_tickets and dups == 0 and violations == 0 and n > 0,
        "n": n,
        "total_cost": round(n * DS_TICKET_PRICE, 2),
        "max_overlap_allowed": max_overlap_allowed,
        "max_overlap_found": max_ov,
        "violation_count": violations,
        "duplicate_tickets": dups,
        "overlap_histogram": overlap_hist,
        "degrees": {
            "counts": degrees,
            "min": min(degrees) if degrees else 0,
            "max": max(degrees) if degrees else 0,
            "mean": round(sum(degrees) / DS_UNIVERSE, 4),
        },
        "coverage": {
            "pairs_covered": len(covered_pairs),
            "total_pairs": DS_TOTAL_PAIRS,
            "pair_coverage_pct": round((len(covered_pairs) / DS_TOTAL_PAIRS) * 100.0, 2),
        },
        "collision_analysis": {
            "sum_pair_collision_draws": sum_pair_collision_draws,
            "p_any_prize_lower_pct": round(max(0.0, p_lower) * 100.0, 4),
            "p_any_prize_upper_pct": round(min(1.0, p_upper) * 100.0, 4),
            "note": (
                "Com |Aᵢ∩Aⱼ| ≤ 1 (N ≤ 9), colisões 5+4 são impossíveis e duas Quadras simultâneas (4+4=8) "
                "ocorrem em apenas 400 / 2.629.575 sorteios (~0,0152%) por par com 1 dezena em comum. "
                "Acima de N = 9, a cota de variância prova que |Aᵢ∩Aⱼ| ≤ 1 é impossível; usa-se |Aᵢ∩Aⱼ| ≤ 2."
            ),
        },
        "months": {
            "counts": month_counts,
            "distinct_months": sum(1 for c in month_counts.values() if c > 0),
            "min_count": min(month_counts.values()) if months else 0,
            "max_count": max(month_counts.values()) if months else 0,
            "guaranteed_month_hit": sum(1 for c in month_counts.values() if c > 0) == 12,
        },
    }


def load_diadesorte_history(path: Path = DEFAULT_HISTORY_PATH) -> list[dict[str, Any]]:
    draws: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            nums = sorted(int(row[f"Bola{i}"]) for i in range(1, DS_TICKET_SIZE + 1))
            draws.append(
                {
                    "contest": int(row["Concurso"]),
                    "date": row["Data"].strip(),
                    "numbers": nums,
                    "month": row["MesSorte"].strip(),
                }
            )
    return draws


def backtest_diadesorte(
    tickets: list[list[int]],
    months: list[str],
    history_path: Path = DEFAULT_HISTORY_PATH,
) -> dict[str, Any]:
    draws = load_diadesorte_history(history_path)
    n_tickets = len(tickets)
    n_draws = len(draws)

    port_mat = np.zeros((n_tickets, DS_UNIVERSE), dtype=np.float32)
    for i, t in enumerate(tickets):
        for v in t:
            port_mat[i, v - 1] = 1.0

    draws_mat = np.zeros((n_draws, DS_UNIVERSE), dtype=np.float32)
    for r, d in enumerate(draws):
        for v in d["numbers"]:
            draws_mat[r, v - 1] = 1.0

    hits = np.rint(draws_mat @ port_mat.T).astype(np.int8)
    c4 = int((hits == 4).sum())
    c5 = int((hits == 5).sum())
    c6 = int((hits == 6).sum())
    c7 = int((hits == 7).sum())
    prizes_per_draw = (hits >= DS_PRIZE_MIN_HITS).sum(axis=1)
    draws_with_num_prize = int((prizes_per_draw >= 1).sum())
    draws_multi_num_prize = int((prizes_per_draw >= 2).sum())
    max_sim = int(prizes_per_draw.max())

    month_hits = sum(1 for d in draws for m in months if m == d["month"])
    fixed_return = c4 * DS_FIXED_PRIZES[4] + c5 * DS_FIXED_PRIZES[5] + month_hits * DS_MONTH_PRIZE
    total_cost = n_draws * n_tickets * DS_TICKET_PRICE

    obs = np.rint(draws_mat.sum(axis=0)).astype(np.int64)
    exp = n_draws * (DS_TICKET_SIZE / DS_UNIVERSE)
    raw_chi2 = float(((obs - exp) ** 2 / exp).sum())
    corr_chi2 = raw_chi2 * (30.0 / 24.0)
    p_val = _chi2_upper_pvalue(corr_chi2, 30)

    notable = []
    idx_5plus = np.nonzero((hits >= 5).any(axis=1))[0]
    for r_idx in idx_5plus.tolist()[:40]:
        best_h = int(hits[r_idx].max())
        ti = int(hits[r_idx].argmax())
        notable.append(
            {
                "contest": draws[r_idx]["contest"],
                "date": draws[r_idx]["date"],
                "numbers": draws[r_idx]["numbers"],
                "month": draws[r_idx]["month"],
                "best_hits": best_h,
                "ticket_index": ti + 1,
            }
        )

    return {
        "n_tickets": n_tickets,
        "n_draws": n_draws,
        "first_contest": draws[0]["contest"],
        "last_contest": draws[-1]["contest"],
        "first_date": draws[0]["date"],
        "last_date": draws[-1]["date"],
        "hits_4": c4,
        "hits_5": c5,
        "hits_6": c6,
        "hits_7": c7,
        "month_hits": month_hits,
        "draws_with_number_prize": draws_with_num_prize,
        "empirical_p_number_prize_pct": round((draws_with_num_prize / n_draws) * 100.0, 4),
        "draws_multi_number_prize": draws_multi_num_prize,
        "max_number_prizes_single_draw": max_sim,
        "total_cost_brl": round(total_cost, 2),
        "fixed_return_brl": round(fixed_return, 2),
        "fixed_recovery_pct": round((fixed_return / total_cost) * 100.0, 2) if total_cost > 0 else 0.0,
        "notable_draws": notable,
        "chi_square": {
            "df": 30,
            "correction_factor": 1.25,
            "raw_chi2": round(raw_chi2, 4),
            "chi2_corrected": round(corr_chi2, 4),
            "p_value": round(p_val, 6),
        },
    }


def simulate_diadesorte(
    packing_tickets: list[list[int]],
    n_draws: int = 50_000,
    seed: int | None = None,
    batch_size: int = 5_000,
) -> dict[str, Any]:
    if n_draws < 100 or n_draws > 500_000:
        raise ValueError("n_draws deve estar entre 100 e 500.000.")
    n_tickets = len(packing_tickets)
    actual_seed = seed if seed is not None else int(np.random.SeedSequence().entropy % (2**31 - 1))
    rng = np.random.default_rng(actual_seed)

    rand_seen: set[tuple[int, ...]] = set()
    rand_tickets: list[list[int]] = []
    while len(rand_tickets) < n_tickets:
        t = tuple(sorted(int(x) for x in rng.choice(DS_UNIVERSE, size=DS_TICKET_SIZE, replace=False) + 1))
        if t not in rand_seen:
            rand_seen.add(t)
            rand_tickets.append(list(t))

    def _to_mat(ts: list[list[int]]) -> np.ndarray:
        m = np.zeros((len(ts), DS_UNIVERSE), dtype=np.float32)
        for i, t in enumerate(ts):
            for v in t:
                m[i, v - 1] = 1.0
        return m

    mats = {"packing": _to_mat(packing_tickets), "random": _to_mat(rand_tickets)}
    acc = {
        k: {"draws_any": 0, "draws_multi": 0, "max_sim": 0, "total_prizes": 0, "c4": 0, "c5": 0, "c6": 0, "c7": 0}
        for k in mats
    }

    rem = n_draws
    while rem > 0:
        cur = min(batch_size, rem)
        picks = np.argpartition(rng.random((cur, DS_UNIVERSE)), DS_TICKET_SIZE, axis=1)[:, :DS_TICKET_SIZE]
        dm = np.zeros((cur, DS_UNIVERSE), dtype=np.float32)
        dm[np.arange(cur)[:, None], picks] = 1.0
        for k, pm in mats.items():
            hits = np.rint(dm @ pm.T).astype(np.int8)
            ppd = (hits >= DS_PRIZE_MIN_HITS).sum(axis=1)
            a = acc[k]
            a["draws_any"] += int((ppd >= 1).sum())
            a["draws_multi"] += int((ppd >= 2).sum())
            a["total_prizes"] += int(ppd.sum())
            a["max_sim"] = max(a["max_sim"], int(ppd.max()))
            a["c4"] += int((hits == 4).sum())
            a["c5"] += int((hits == 5).sum())
            a["c6"] += int((hits == 6).sum())
            a["c7"] += int((hits == 7).sum())
        rem -= cur

    out: dict[str, Any] = {}
    for k, a in acc.items():
        p_any = a["draws_any"] / n_draws
        out[k] = {
            "label": "DiaPack (dispersão máx.)" if k == "packing" else "Aleatória (sem restrição)",
            "draws_with_any_prize": a["draws_any"],
            "empirical_p_any_prize_pct": round(p_any * 100.0, 4),
            "empirical_odds": round(1.0 / p_any, 2) if p_any > 0 else None,
            "draws_multi_prize": a["draws_multi"],
            "max_prizes_single_draw": a["max_sim"],
            "total_prizes": a["total_prizes"],
            "mean_prizes_given_win": round(a["total_prizes"] / a["draws_any"], 4) if a["draws_any"] else 0.0,
            "hits_4": a["c4"],
            "hits_5": a["c5"],
            "hits_6": a["c6"],
            "hits_7": a["c7"],
        }
    return {"n_tickets": n_tickets, "n_draws": n_draws, "seed": actual_seed, "portfolios": out}
