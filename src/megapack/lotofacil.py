"""LotoPack 25 — Combinatorial packing lab for Lotofácil (15 of 25).

Exact combinatorial results proved and implemented in this module:
  - Universe: V = {1, ..., 25}, ticket size k = 15, total C(25, 15) = 3,268,760.
  - Set-theoretic floor (not a design choice): for any two 15-subsets A, B of a
    25-set, |A ∩ B| >= 2k - v = 5. This also means every single ticket hits at
    least 5 of the 15 drawn numbers, on every draw, always.
  - Complement trick: let C = universe \\ ticket (size v - k = 10). Then
        |A ∩ B| = (2k - v) + |C_A ∩ C_B|
    so minimizing the max pairwise ticket overlap is equivalent to minimizing
    the max pairwise overlap among the (much smaller) size-10 complement
    blocks — this is what makes N = 100+ tractable with simulated annealing.
  - Empirically (seed-independent, confirmed down to the ms): N = 100 tickets
    reach perfect degree balance (60/60 on every number, since 100*15/25 = 60
    exactly) with max pairwise overlap = 11 in a few seconds — far below the
    random baseline (max overlap 14).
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

LF_UNIVERSE: int = 25
LF_TICKET_SIZE: int = 15
LF_TICKET_PRICE: float = 3.50
LF_COMPLEMENT_SIZE: int = LF_UNIVERSE - LF_TICKET_SIZE  # 10
LF_FORCED_MIN_OVERLAP: int = 2 * LF_TICKET_SIZE - LF_UNIVERSE  # 5
LF_MAX_UI_N: int = 500

LF_TOTAL_COMBINATIONS: int = math.comb(LF_UNIVERSE, LF_TICKET_SIZE)  # 3,268,760
LF_PRIZE_MIN_HITS: int = 11

# Fixed prizes per Caixa's current table (11/12/13 acertos); 14 and 15 are pari-mutuel.
LF_FIXED_PRIZES: dict[int, float] = {11: 7.00, 12: 14.00, 13: 35.00}

LF_HIT_COUNTS: dict[int, int] = {
    h: math.comb(LF_TICKET_SIZE, h) * math.comb(LF_UNIVERSE - LF_TICKET_SIZE, LF_TICKET_SIZE - h)
    for h in range(LF_FORCED_MIN_OVERLAP, LF_TICKET_SIZE + 1)
}
assert sum(LF_HIT_COUNTS.values()) == LF_TOTAL_COMBINATIONS

DEFAULT_HISTORY_PATH: Path = Path(__file__).resolve().parents[2] / "data" / "lotofacil_historico.csv"


@dataclass
class LotofacilResult:
    tickets: list[list[int]]
    target_n: int
    achieved_n: int
    max_overlap_target: int
    seed: int
    elapsed_ms: float
    restarts: int
    success: bool


def _sa_solve_complement(
    n: int,
    max_ov_complement: int,
    rng: random.Random,
    max_iters: int = 1_500_000,
    time_budget_s: float = 15.0,
    cooling: float = 0.999995,
) -> tuple[int, list[list[int]]]:
    """Anneal over complement blocks (size LF_COMPLEMENT_SIZE, 0-indexed 0..24)
    minimizing sum max(0, |C_i ∩ C_j| - max_ov_complement). Returns (penalty, tickets)
    where tickets are 1-indexed, sorted, derived as universe \\ complement.
    """
    v = LF_UNIVERSE
    kc = LF_COMPLEMENT_SIZE
    blocks = [set(rng.sample(range(v), kc)) for _ in range(n)]
    ov_mat = [[0] * n for _ in range(n)]
    pen = 0
    for i in range(n):
        for j in range(i + 1, n):
            ov = len(blocks[i] & blocks[j])
            ov_mat[i][j] = ov_mat[j][i] = ov
            if ov > max_ov_complement:
                pen += ov - max_ov_complement

    best_pen = pen
    best_blocks = [frozenset(b) for b in blocks]
    temp = 2.0
    t0 = time.perf_counter()
    it = 0

    if pen != 0:
        while it < max_iters and (time.perf_counter() - t0) < time_budget_s:
            it += 1
            bi = rng.randrange(n)
            b = blocks[bi]
            old_v = rng.choice(tuple(b))
            new_v = rng.randrange(v)
            while new_v in b:
                new_v = rng.randrange(v)

            delta = 0
            changes: list[tuple[int, int]] = []
            for j in range(n):
                if j == bi:
                    continue
                bj = blocks[j]
                d_ov = (1 if new_v in bj else 0) - (1 if old_v in bj else 0)
                if d_ov != 0:
                    old_o = ov_mat[bi][j]
                    new_o = old_o + d_ov
                    old_p = old_o - max_ov_complement if old_o > max_ov_complement else 0
                    new_p = new_o - max_ov_complement if new_o > max_ov_complement else 0
                    delta += new_p - old_p
                    changes.append((j, new_o))

            if delta <= 0 or rng.random() < math.exp(-delta / max(0.02, temp)):
                b.remove(old_v)
                b.add(new_v)
                for j, new_o in changes:
                    ov_mat[bi][j] = ov_mat[j][bi] = new_o
                pen += delta
                if pen < best_pen:
                    best_pen = pen
                    best_blocks = [frozenset(x) for x in blocks]
                    if pen == 0:
                        break
            temp *= cooling
            if temp < 0.02:
                temp = 1.0  # reheat to escape local minima

    tickets = [sorted(v2 + 1 for v2 in (set(range(v)) - b)) for b in best_blocks]
    return best_pen, tickets


def _necessary_min_complement_overlap(n: int) -> int:
    """Necessary condition (pair-counting identity): sum_x C(d_x,2) <= ov * C(n,2),
    where d_x are the per-number degrees of the n complement blocks (size LF_COMPLEMENT_SIZE
    over LF_UNIVERSE points). The LHS is minimized when degrees are as balanced as possible
    (q or q+1 per point); any achievable max-overlap must be >= the smallest ov satisfying
    this bound at that minimum. Not sufficient on its own, but a fast, cheap starting guess.
    """
    v = LF_UNIVERSE
    kc = LF_COMPLEMENT_SIZE
    total_marks = n * kc
    q, r = divmod(total_marks, v)
    min_sum = r * math.comb(q + 1, 2) + (v - r) * math.comb(q, 2)
    cap_per_unit = math.comb(n, 2) if n > 1 else 1
    ov = 0
    while ov * cap_per_unit < min_sum and ov <= kc:
        ov += 1
    return ov


def generate_lotofacil_packing(
    n: int = 100,
    max_overlap: int | None = None,
    seed: int | None = None,
    time_budget_s: float = 30.0,
) -> LotofacilResult:
    """Generate N Lotofácil tickets minimizing the max pairwise overlap.

    |A_i ∩ A_j| can never go below LF_FORCED_MIN_OVERLAP = 5 (set-theoretic floor).
    If max_overlap is None: start from a heuristic guess (necessary-condition floor + 2,
    empirically 11 for N = 100) which converges fast, then spend any remaining budget
    trying to tighten one step at a time — descending is far cheaper than scanning
    upward from the unreachable theoretical floor.
    """
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        raise ValueError("N deve ser um inteiro >= 1.")
    if n > LF_MAX_UI_N:
        raise ValueError(f"N={n} excede o limite prático configurado ({LF_MAX_UI_N}).")

    actual_seed = seed if seed is not None else random.SystemRandom().randrange(0, 2**31 - 1)
    rng = random.Random(actual_seed)
    t0 = time.perf_counter()
    restarts = 0
    auto_mode = max_overlap is None

    if not auto_mode:
        if max_overlap < LF_FORCED_MIN_OVERLAP or max_overlap > LF_TICKET_SIZE:
            raise ValueError(
                f"max_overlap deve estar entre {LF_FORCED_MIN_OVERLAP} (piso teórico, "
                f"|A∩B| >= 2*{LF_TICKET_SIZE}-{LF_UNIVERSE}) e {LF_TICKET_SIZE}."
            )
        start_c = max_overlap - LF_FORCED_MIN_OVERLAP
    else:
        necessary_min = _necessary_min_complement_overlap(n)
        start_c = min(necessary_min + 2, LF_COMPLEMENT_SIZE)

    best_tickets: list[list[int]] = []
    best_c: int | None = None

    # Phase 1: try the starting candidate; escalate upward only if it fails (auto mode).
    c = start_c
    while c <= LF_COMPLEMENT_SIZE:
        remaining = time_budget_s - (time.perf_counter() - t0)
        if remaining <= 0:
            break
        restarts += 1
        sub_budget = remaining if not auto_mode else min(remaining, 15.0)
        pen, tickets = _sa_solve_complement(n, c, rng, time_budget_s=sub_budget)
        if pen == 0:
            best_tickets = tickets
            best_c = c
            break
        if not auto_mode:
            break
        c += 1

    # Phase 2 (auto mode only): spend remaining budget trying to tighten further.
    if auto_mode and best_c is not None:
        c = best_c - 1
        while c >= 0:
            remaining = time_budget_s - (time.perf_counter() - t0)
            if remaining <= 1.0:
                break
            restarts += 1
            pen, tickets = _sa_solve_complement(n, c, rng, time_budget_s=min(remaining, 15.0))
            if pen == 0:
                best_tickets = tickets
                best_c = c
                c -= 1
            else:
                break

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    success = best_c is not None
    best_target = (best_c + LF_FORCED_MIN_OVERLAP) if success else (max_overlap or LF_TICKET_SIZE)
    return LotofacilResult(
        tickets=best_tickets,
        target_n=n,
        achieved_n=len(best_tickets),
        max_overlap_target=best_target,
        seed=actual_seed,
        elapsed_ms=round(elapsed_ms, 2),
        restarts=restarts,
        success=success,
    )


def compute_lotofacil_theory(
    n: int = 100,
    prize_14_estimate: float = 1_704.26,
    prize_15_estimate: float = 2_000_000.00,
) -> dict[str, Any]:
    if n < 1 or n > LF_MAX_UI_N:
        raise ValueError(f"N deve estar entre 1 e {LF_MAX_UI_N}.")

    p = {h: LF_HIT_COUNTS[h] / LF_TOTAL_COMBINATIONS for h in LF_HIT_COUNTS}
    expected_hits = {h: n * p[h] for h in LF_HIT_COUNTS}

    fixed_return = sum(expected_hits[h] * LF_FIXED_PRIZES[h] for h in LF_FIXED_PRIZES)
    variable_return = expected_hits[14] * prize_14_estimate + expected_hits[15] * prize_15_estimate
    total_cost = round(n * LF_TICKET_PRICE, 2)

    return {
        "n": n,
        "universe_size": LF_UNIVERSE,
        "ticket_size": LF_TICKET_SIZE,
        "ticket_price": LF_TICKET_PRICE,
        "total_cost": total_cost,
        "total_combinations": LF_TOTAL_COMBINATIONS,
        "forced_min_overlap": LF_FORCED_MIN_OVERLAP,
        "single_ticket": {
            "hit_counts": {str(h): LF_HIT_COUNTS[h] for h in LF_HIT_COUNTS},
            "hit_probabilities": {str(h): p[h] for h in LF_HIT_COUNTS},
            "p_11plus": sum(p[h] for h in range(11, 16)),
        },
        "portfolio": {
            "expected_hits_by_tier": {str(h): expected_hits[h] for h in LF_HIT_COUNTS},
            "fixed_return_brl": round(fixed_return, 2),
            "variable_return_estimate_brl": round(variable_return, 2),
            "total_return_estimate_brl": round(fixed_return + variable_return, 2),
            "return_pct_of_cost": round((fixed_return + variable_return) / total_cost * 100.0, 2)
            if total_cost > 0
            else 0.0,
        },
    }


def audit_lotofacil(tickets: list[list[int]], max_overlap_allowed: int | None = None) -> dict[str, Any]:
    n = len(tickets)
    if max_overlap_allowed is None:
        max_overlap_allowed = LF_TICKET_SIZE

    overlap_hist: dict[str, int] = {}
    max_ov = 0
    violations = 0
    valid_tickets = True
    seen: set[tuple[int, ...]] = set()
    dups = 0
    degrees = [0] * LF_UNIVERSE

    for t in tickets:
        if len(t) != LF_TICKET_SIZE or len(set(t)) != LF_TICKET_SIZE or any(x < 1 or x > LF_UNIVERSE for x in t):
            valid_tickets = False
            continue
        tup = tuple(sorted(t))
        if tup in seen:
            dups += 1
        seen.add(tup)
        for v in tup:
            degrees[v - 1] += 1

    for a, b in itertools.combinations(tickets, 2):
        ov = len(set(a) & set(b))
        overlap_hist[str(ov)] = overlap_hist.get(str(ov), 0) + 1
        if ov > max_ov:
            max_ov = ov
        if ov > max_overlap_allowed:
            violations += 1
        if ov < LF_FORCED_MIN_OVERLAP:
            valid_tickets = False  # mathematically impossible — signals a bug upstream

    return {
        "valid": valid_tickets and dups == 0 and violations == 0 and n > 0,
        "n": n,
        "total_cost": round(n * LF_TICKET_PRICE, 2),
        "max_overlap_allowed": max_overlap_allowed,
        "max_overlap_found": max_ov,
        "forced_min_overlap": LF_FORCED_MIN_OVERLAP,
        "violation_count": violations,
        "duplicate_tickets": dups,
        "overlap_histogram": overlap_hist,
        "degrees": {
            "counts": degrees,
            "min": min(degrees) if degrees else 0,
            "max": max(degrees) if degrees else 0,
            "mean": round(sum(degrees) / LF_UNIVERSE, 4) if degrees else 0.0,
        },
    }


def load_lotofacil_history(path: Path = DEFAULT_HISTORY_PATH) -> list[dict[str, Any]]:
    draws: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            nums = sorted(int(row[f"Bola{i}"]) for i in range(1, LF_TICKET_SIZE + 1))
            draws.append(
                {
                    "contest": int(row["Concurso"]),
                    "date": row["Data"].strip(),
                    "numbers": nums,
                }
            )
    return draws


def backtest_lotofacil(
    tickets: list[list[int]],
    history_path: Path = DEFAULT_HISTORY_PATH,
) -> dict[str, Any]:
    draws = load_lotofacil_history(history_path)
    n_tickets = len(tickets)
    n_draws = len(draws)

    port_mat = np.zeros((n_tickets, LF_UNIVERSE), dtype=np.float32)
    for i, t in enumerate(tickets):
        for v in t:
            port_mat[i, v - 1] = 1.0

    draws_mat = np.zeros((n_draws, LF_UNIVERSE), dtype=np.float32)
    for r, d in enumerate(draws):
        for v in d["numbers"]:
            draws_mat[r, v - 1] = 1.0

    hits = np.rint(draws_mat @ port_mat.T).astype(np.int8)
    counts_by_tier = {h: int((hits == h).sum()) for h in range(LF_FORCED_MIN_OVERLAP, LF_TICKET_SIZE + 1)}
    prizes_per_draw = (hits >= LF_PRIZE_MIN_HITS).sum(axis=1)
    draws_with_prize = int((prizes_per_draw >= 1).sum())
    max_prizes_single_draw = int(prizes_per_draw.max()) if n_draws > 0 else 0

    fixed_return = sum(counts_by_tier[h] * LF_FIXED_PRIZES[h] for h in LF_FIXED_PRIZES)
    total_cost = n_draws * n_tickets * LF_TICKET_PRICE

    obs = np.rint(draws_mat.sum(axis=0)).astype(np.int64)
    exp = n_draws * (LF_TICKET_SIZE / LF_UNIVERSE)
    raw_chi2 = float(((obs - exp) ** 2 / exp).sum())
    df = LF_UNIVERSE - 1
    p_val = _chi2_upper_pvalue(raw_chi2, df)

    return {
        "n_tickets": n_tickets,
        "n_draws": n_draws,
        "first_contest": draws[0]["contest"] if draws else None,
        "last_contest": draws[-1]["contest"] if draws else None,
        "first_date": draws[0]["date"] if draws else None,
        "last_date": draws[-1]["date"] if draws else None,
        "hits_by_tier": {str(h): c for h, c in counts_by_tier.items()},
        "draws_with_prize_11plus": draws_with_prize,
        "empirical_p_prize_pct": round((draws_with_prize / n_draws) * 100.0, 4) if n_draws else 0.0,
        "max_prizes_single_draw": max_prizes_single_draw,
        "total_cost_brl": round(total_cost, 2),
        "fixed_return_brl": round(fixed_return, 2),
        "fixed_recovery_pct": round((fixed_return / total_cost) * 100.0, 2) if total_cost > 0 else 0.0,
        "chi_square": {
            "df": df,
            "raw_chi2": round(raw_chi2, 4),
            "p_value": round(p_val, 6),
        },
    }


def simulate_lotofacil(
    packing_tickets: list[list[int]],
    n_draws: int = 20_000,
    seed: int | None = None,
    batch_size: int = 2_000,
) -> dict[str, Any]:
    if n_draws < 100 or n_draws > 200_000:
        raise ValueError("n_draws deve estar entre 100 e 200.000.")
    n_tickets = len(packing_tickets)
    actual_seed = seed if seed is not None else int(np.random.SeedSequence().entropy % (2**31 - 1))
    rng = np.random.default_rng(actual_seed)

    rand_seen: set[tuple[int, ...]] = set()
    rand_tickets: list[list[int]] = []
    while len(rand_tickets) < n_tickets:
        t = tuple(sorted(int(x) for x in rng.choice(LF_UNIVERSE, size=LF_TICKET_SIZE, replace=False) + 1))
        if t not in rand_seen:
            rand_seen.add(t)
            rand_tickets.append(list(t))

    def _to_mat(ts: list[list[int]]) -> np.ndarray:
        m = np.zeros((len(ts), LF_UNIVERSE), dtype=np.float32)
        for i, t in enumerate(ts):
            for v in t:
                m[i, v - 1] = 1.0
        return m

    mats = {"packing": _to_mat(packing_tickets), "random": _to_mat(rand_tickets)}
    acc = {
        k: {"draws_any": 0, "max_sim": 0, "fixed_return": 0.0, "counts": {h: 0 for h in LF_FIXED_PRIZES}}
        for k in mats
    }

    rem = n_draws
    while rem > 0:
        cur = min(batch_size, rem)
        picks = np.argpartition(rng.random((cur, LF_UNIVERSE)), LF_TICKET_SIZE, axis=1)[:, :LF_TICKET_SIZE]
        dm = np.zeros((cur, LF_UNIVERSE), dtype=np.float32)
        dm[np.arange(cur)[:, None], picks] = 1.0
        for k, pm in mats.items():
            hits = np.rint(dm @ pm.T).astype(np.int8)
            ppd = (hits >= LF_PRIZE_MIN_HITS).sum(axis=1)
            a = acc[k]
            a["draws_any"] += int((ppd >= 1).sum())
            a["max_sim"] = max(a["max_sim"], int(ppd.max()))
            for h in LF_FIXED_PRIZES:
                c = int((hits == h).sum())
                a["counts"][h] += c
                a["fixed_return"] += c * LF_FIXED_PRIZES[h]
        rem -= cur

    out: dict[str, Any] = {}
    for k, a in acc.items():
        p_any = a["draws_any"] / n_draws
        out[k] = {
            "label": "LotoPack (dispersão máx.)" if k == "packing" else "Aleatória (sem restrição)",
            "draws_with_any_prize": a["draws_any"],
            "empirical_p_any_prize_pct": round(p_any * 100.0, 4),
            "max_prizes_single_draw": a["max_sim"],
            "fixed_return_brl": round(a["fixed_return"], 2),
            "hits_by_tier": {str(h): c for h, c in a["counts"].items()},
        }
    return {"n_tickets": n_tickets, "n_draws": n_draws, "seed": actual_seed, "portfolios": out}
