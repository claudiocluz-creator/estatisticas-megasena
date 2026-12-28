"""Fast combinatorial packing solver for P(60, 6, 2).

Uses 64-bit integer adjacency bitmasks to enforce |A_i ∩ A_j| <= 1 at O(k) cost
per insertion, combined with degree-balanced greedy construction and a
Stinson-style removal/reinsertion local search (plateau walks + ruin-and-recreate).
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass
from typing import Literal

from .constants import (
    DEFAULT_N,
    JOHNSON_BOUND,
    MAX_ELEMENT_DEGREE,
    TICKET_SIZE,
    UNIVERSE_SIZE,
)

FULL_MASK: int = (1 << UNIVERSE_SIZE) - 1
StrategyName = Literal["balanced", "random_greedy"]


@dataclass
class PackingResult:
    """Result returned by the P(60, 6, 2) packing solver."""

    tickets: list[list[int]]
    target_n: int
    achieved_n: int
    seed: int | None
    strategy: str
    elapsed_ms: float
    restarts: int
    swaps_accepted: int
    success: bool
    singletons_placed: list[int] | None = None
    singletons_mode: str | None = None


def _iter_bits(mask: int) -> list[int]:
    """Extract 0-based indices of all set bits in a positive integer mask."""
    out: list[int] = []
    while mask:
        lsb = mask & -mask
        out.append(lsb.bit_length() - 1)
        mask ^= lsb
    return out


class _PackingState:
    """Mutable bitmask state maintaining a valid P(60, 6, 2) partial packing."""

    __slots__ = ("adj", "degrees", "pair_owner", "tickets", "ticket_masks", "singletons_used")

    def __init__(self) -> None:
        self.adj: list[int] = [0] * UNIVERSE_SIZE
        self.degrees: list[int] = [0] * UNIVERSE_SIZE
        # pair_owner[u * 60 + v] (with u < v) stores ticket index or -1
        self.pair_owner: list[int] = [-1] * (UNIVERSE_SIZE * UNIVERSE_SIZE)
        self.tickets: list[tuple[int, ...]] = []
        self.ticket_masks: list[int] = []
        self.singletons_used: set[int] = set()  # Track which singletons (0-based) have been placed

    def add_ticket(self, block: tuple[int, ...]) -> None:
        idx = len(self.tickets)
        mask = 0
        for v in block:
            mask |= 1 << v
        owner = self.pair_owner
        for i in range(TICKET_SIZE):
            u = block[i]
            self.adj[u] |= mask ^ (1 << u)
            self.degrees[u] += 1
            base = u * UNIVERSE_SIZE
            for j in range(i + 1, TICKET_SIZE):
                owner[base + block[j]] = idx
        self.tickets.append(block)
        self.ticket_masks.append(mask)

    def remove_at(self, idx: int) -> tuple[int, ...]:
        last = len(self.tickets) - 1
        block = self.tickets[idx]
        mask = self.ticket_masks[idx]
        owner = self.pair_owner
        for i in range(TICKET_SIZE):
            u = block[i]
            self.adj[u] &= ~(mask ^ (1 << u))
            self.degrees[u] -= 1
            base = u * UNIVERSE_SIZE
            for j in range(i + 1, TICKET_SIZE):
                owner[base + block[j]] = -1
        if idx != last:
            moved = self.tickets[last]
            moved_mask = self.ticket_masks[last]
            self.tickets[idx] = moved
            self.ticket_masks[idx] = moved_mask
            for i in range(TICKET_SIZE):
                base = moved[i] * UNIVERSE_SIZE
                for j in range(i + 1, TICKET_SIZE):
                    owner[base + moved[j]] = idx
        self.tickets.pop()
        self.ticket_masks.pop()
        return block

    def try_build_ticket(
        self,
        rng: random.Random,
        balanced: bool = True,
        max_backtracks: int = 24,
        prefer_compat: bool = False,
        max_deg_cap: int | None = None,
        blocked_mask: int = 0,
        forced_vertices: tuple[int, ...] | None = None,
    ) -> tuple[int, ...] | None:
        """Build a single 6-element ticket compatible with all existing tickets.

        `blocked_mask` excludes vertices (e.g. already-placed singletons) from
        ever being chosen. `forced_vertices` requires the ticket to contain
        exactly those vertices (used to seed singleton tickets), provided they
        are pairwise non-adjacent and not in blocked_mask.
        """
        adj = self.adj
        degrees = self.degrees

        if forced_vertices:
            forced_mask = 0
            for v in forced_vertices:
                if (blocked_mask >> v) & 1:
                    return None
                forced_mask |= 1 << v
            for i, u in enumerate(forced_vertices):
                for w in forced_vertices[i + 1 :]:
                    if (adj[u] >> w) & 1:
                        return None  # forced vertices conflict with each other
            avail = FULL_MASK & ~blocked_mask & ~forced_mask
            for v in forced_vertices:
                avail &= ~adj[v]
            chosen = list(forced_vertices)
            backtracks = 0

            def _dfs_forced(chosen: list[int], avail_mask: int) -> tuple[int, ...] | None:
                nonlocal backtracks
                need = TICKET_SIZE - len(chosen)
                if need == 0:
                    return tuple(sorted(chosen))
                if avail_mask.bit_count() < need:
                    return None
                cands = _iter_bits(avail_mask)
                rng.shuffle(cands)
                for u in cands[: max(8, need * 3)]:
                    chosen.append(u)
                    next_avail = avail_mask & ~adj[u] & ~(1 << u)
                    res = _dfs_forced(chosen, next_avail)
                    if res is not None:
                        return res
                    chosen.pop()
                    backtracks += 1
                    if backtracks >= max_backtracks:
                        return None
                return None

            return _dfs_forced(chosen, avail)

        cap_mask = FULL_MASK & ~blocked_mask
        if max_deg_cap is not None:
            cap_mask = 0
            for v in range(UNIVERSE_SIZE):
                if degrees[v] < max_deg_cap and not ((blocked_mask >> v) & 1):
                    cap_mask |= 1 << v

        eligible: list[int] = [
            v
            for v in range(UNIVERSE_SIZE)
            if ((cap_mask >> v) & 1)
            and (UNIVERSE_SIZE - 1 - adj[v].bit_count()) >= (TICKET_SIZE - 1)
        ]
        if len(eligible) < TICKET_SIZE:
            return None

        if prefer_compat:
            # Bias toward vertices with the largest remaining free neighborhood
            eligible.sort(key=lambda v: (adj[v].bit_count(), degrees[v], rng.random()))
            start_order = eligible[: min(len(eligible), 12)]
            rng.shuffle(start_order)
        elif balanced:
            min_deg = min(degrees[v] for v in eligible)
            pool = [v for v in eligible if degrees[v] == min_deg]
            if len(pool) < 6:
                pool = [v for v in eligible if degrees[v] <= min_deg + 1]
            pool.sort(key=lambda v: (degrees[v], adj[v].bit_count(), rng.random()))
            start_order = pool[: min(len(pool), 8)]
            rng.shuffle(start_order)
        else:
            start_order = eligible[:]
            rng.shuffle(start_order)
            start_order = start_order[: min(len(start_order), 6)]

        backtracks = 0

        def _choose_candidates(avail_mask: int, need: int) -> list[int]:
            cands = _iter_bits(avail_mask)
            if not cands:
                return []
            if prefer_compat:
                scored = []
                for u in cands:
                    compat = (avail_mask & ~adj[u]).bit_count()
                    if compat >= need - 1:
                        scored.append((-compat + rng.random() * 1.2, u))
                scored.sort()
                return [u for _, u in scored[:5]]
            if balanced:
                scored = []
                for u in cands:
                    compat = (avail_mask & ~adj[u]).bit_count()
                    if compat >= need - 1:
                        scored.append((degrees[u] * 4 - compat * 0.25 + rng.random() * 0.6, u))
                scored.sort()
                return [u for _, u in scored[:5]]
            rng.shuffle(cands)
            filtered = [u for u in cands if (avail_mask & ~adj[u]).bit_count() >= need - 1]
            return filtered[:4]

        def _dfs(chosen: list[int], avail_mask: int) -> tuple[int, ...] | None:
            nonlocal backtracks
            need = TICKET_SIZE - len(chosen)
            if need == 0:
                return tuple(sorted(chosen))
            if avail_mask.bit_count() < need:
                return None
            for u in _choose_candidates(avail_mask, need):
                chosen.append(u)
                next_avail = avail_mask & ~adj[u] & ~(1 << u)
                res = _dfs(chosen, next_avail)
                if res is not None:
                    return res
                chosen.pop()
                backtracks += 1
                if backtracks >= max_backtracks:
                    return None
            return None

        for v0 in start_order:
            avail = FULL_MASK & cap_mask & ~adj[v0] & ~(1 << v0)
            res = _dfs([v0], avail)
            if res is not None:
                return res
            if backtracks >= max_backtracks:
                break
        return None

    def try_stinson_swap(
        self, rng: random.Random, blocked_mask: int = 0
    ) -> tuple[int, tuple[int, ...]] | None:
        """Classic Stinson 1-conflict move for 2-(v, k, 1) packings.

        Find a valid 5-clique {a, b, c, d, e} of unused pairs, then pick a 6th
        vertex f that conflicts with AT MOST ONE existing pair (hence one ticket).
        If f has 0 conflicts, return (-1, block) indicating a pure +1 expansion!
        `blocked_mask` vertices (e.g. placed singletons) are never chosen and
        tickets containing them are never selected as the victim to replace.
        """
        adj = self.adj
        owner = self.pair_owner
        free_mask = FULL_MASK & ~blocked_mask
        # Prefer low-degree / high-free-neighbor starting vertices
        eligible = [
            v
            for v in _iter_bits(free_mask)
            if (UNIVERSE_SIZE - 1 - adj[v].bit_count()) >= 4
        ]
        if len(eligible) < TICKET_SIZE:
            return None
        v0 = rng.choice(eligible)
        chosen = [v0]
        avail = free_mask & ~adj[v0] & ~(1 << v0)
        while len(chosen) < TICKET_SIZE - 1:
            cands = _iter_bits(avail)
            if not cands:
                return None
            u = rng.choice(cands)
            chosen.append(u)
            avail &= ~adj[u] & ~(1 << u)

        # If a 6th conflict-free vertex exists, we immediately expand by +1!
        if avail:
            f = rng.choice(_iter_bits(avail))
            return (-1, tuple(sorted(chosen + [f])))

        # Otherwise look for a vertex f not in chosen that conflicts with exactly 1 pair
        # (equivalently: at most 1 vertex in chosen has bit f set in adj[x], wait:
        # multiple vertices in chosen could belong to the SAME existing ticket!)
        chosen_mask = 0
        for x in chosen:
            chosen_mask |= 1 << x
        pool_mask = free_mask & ~chosen_mask

        # Fast scan: collect candidates where exactly 1 existing ticket is hit
        # (since chosen has no used internal pairs, any vertex f hits ticket T with
        # |T ∩ chosen| >= 1 -> wait: |T ∩ chosen| <= 1 for each T if we want
        # a single pair conflict, OR even better: ANY single ticket T!).
        cands = _iter_bits(pool_mask)
        rng.shuffle(cands)
        for f in cands[:24]:
            conflict_ticket = -1
            ok = True
            for x in chosen:
                if (adj[x] >> f) & 1:
                    a, b = (x, f) if x < f else (f, x)
                    t_idx = owner[a * UNIVERSE_SIZE + b]
                    if conflict_ticket == -1:
                        conflict_ticket = t_idx
                    elif conflict_ticket != t_idx:
                        ok = False
                        break
            if ok and conflict_ticket != -1:
                if blocked_mask and any(
                    (blocked_mask >> v) & 1 for v in self.tickets[conflict_ticket]
                ):
                    continue  # never evict a ticket holding a blocked singleton
                return (conflict_ticket, tuple(sorted(chosen + [f])))
        return None


    def rebalance_degrees(
        self,
        rng: random.Random,
        ideal_low: int,
        ideal_high: int,
        max_steps: int = 800,
        blocked_mask: int = 0,
    ) -> int:
        """Reduce degree spread using invariant-preserving single-ticket replacements.

        Minimizes sum((deg[v] - mean)^2) without ever violating |A_i ∩ A_j| <= 1.
        Tickets containing a `blocked_mask` vertex (e.g. placed singletons) are
        never chosen as the victim to replace. Returns the number of accepted
        balancing swaps.
        """
        degrees = self.degrees
        accepted = 0
        free_vertices = (
            range(UNIVERSE_SIZE)
            if not blocked_mask
            else [v for v in range(UNIVERSE_SIZE) if not ((blocked_mask >> v) & 1)]
        )
        for _ in range(max_steps):
            # Degree bounds restricted to non-blocked vertices: a blocked
            # singleton's fixed degree-1 must never influence convergence.
            cur_min = min(degrees[v] for v in free_vertices)
            cur_max = max(degrees[v] for v in free_vertices)
            if cur_min >= ideal_low and cur_max <= ideal_high:
                break

            # Choose a ticket touching the most over-represented vertices
            over_idxs = [
                i
                for i, t in enumerate(self.tickets)
                if any(degrees[v] == cur_max for v in t)
                and not (blocked_mask and any((blocked_mask >> v) & 1 for v in t))
            ]
            if not over_idxs:
                break
            victim_idx = rng.choice(over_idxs)
            # Since total degree sum 6*N is fixed, minimizing sum(d^2) minimizes variance.
            old_sq = sum(d * d for d in degrees)
            old_block = self.remove_at(victim_idx)

            # Build a replacement strongly favoring lowest-degree vertices (<= cur_max)
            cand = self.try_build_ticket(
                rng,
                balanced=True,
                max_backtracks=60,
                max_deg_cap=max(ideal_high, cur_max),
                blocked_mask=blocked_mask,
            )
            if cand is not None:
                self.add_ticket(cand)
                new_sq = sum(d * d for d in degrees)
                if new_sq <= old_sq:
                    # Strictly better or plateau (always keeps invariant valid!)
                    if new_sq < old_sq:
                        accepted += 1
                    continue
                self.remove_at(len(self.tickets) - 1)

            # Rollback when no valid improving/neutral replacement exists
            self.add_ticket(old_block)
        return accepted


SingletonMode = Literal["concentrado", "distribuido"]


def generate_packing(
    n: int = DEFAULT_N,
    seed: int | None = None,
    strategy: StrategyName = "balanced",
    time_budget_s: float = 15.0,
    singletons: list[int] | None = None,
    singletons_mode: SingletonMode = "distribuido",
) -> PackingResult:
    """Generate N Mega-Sena tickets satisfying the packing invariant P(60, 6, 2).

    Every returned ticket is sorted ascending in 1..60, distinct, and satisfies
    |A_i ∩ A_j| <= 1 for all i != j.

    `singletons` is an optional list of 1..60 numbers that must each appear
    exactly once across the whole portfolio. In "concentrado" mode all of them
    share a single ticket; in "distribuido" mode each gets its own dedicated
    ticket, guaranteeing the numbers never co-occur.
    """
    if not isinstance(n, int) or isinstance(n, bool):
        raise ValueError("N deve ser um número inteiro.")
    if n < 1:
        raise ValueError("N deve ser pelo menos 1.")
    if n > JOHNSON_BOUND:
        raise ValueError(
            f"N={n} excede a cota superior de Johnson para P(60, 6, 2) "
            f"(máximo teórico <= {JOHNSON_BOUND}, grau máx. por dezena = {MAX_ELEMENT_DEGREE})."
        )
    if strategy not in ("balanced", "random_greedy"):
        raise ValueError(f"Estratégia inválida: {strategy!r}.")
    if singletons_mode not in ("concentrado", "distribuido"):
        raise ValueError(f"Modo de singleton inválido: {singletons_mode!r}.")

    singletons_list = sorted(set(singletons)) if singletons else []
    for s in singletons_list:
        if not isinstance(s, int) or isinstance(s, bool) or not (1 <= s <= UNIVERSE_SIZE):
            raise ValueError(f"Número singleton inválido: {s!r} (deve estar entre 1 e {UNIVERSE_SIZE}).")
    if singletons_mode == "concentrado" and len(singletons_list) > TICKET_SIZE:
        raise ValueError(
            f"Modo concentrado aceita no máximo {TICKET_SIZE} singletons (um bilhete inteiro)."
        )
    singleton_tickets_needed = 1 if (singletons_list and singletons_mode == "concentrado") else len(singletons_list)
    if singleton_tickets_needed > n:
        raise ValueError("N é menor que o número de bilhetes necessários para os singletons.")

    actual_seed = seed if seed is not None else random.SystemRandom().randrange(0, 2**31 - 1)
    rng = random.Random(actual_seed)
    balanced = strategy == "balanced"
    start_time = time.perf_counter()

    singletons_0based = [s - 1 for s in singletons_list]
    singletons_blocked_mask = 0
    for v in singletons_0based:
        singletons_blocked_mask |= 1 << v

    # Singletons have degree 1 by construction, which is excluded from the
    # ideal-balance target: the remaining marks are spread over the free
    # (non-singleton) numbers only.
    free_count = UNIVERSE_SIZE - len(singletons_0based)
    free_marks = n * TICKET_SIZE - len(singletons_0based)
    ideal_low = free_marks // free_count
    ideal_high = math.ceil(free_marks / free_count)
    use_strict_balance = balanced and (n <= 85)

    def _free_degree_spread(degrees: list[int]) -> tuple[int, int]:
        """Min/max degree restricted to non-singleton vertices."""
        if not singletons_0based:
            return min(degrees), max(degrees)
        free_degrees = [d for v, d in enumerate(degrees) if not ((singletons_blocked_mask >> v) & 1)]
        return min(free_degrees), max(free_degrees)

    def _place_singletons(state: _PackingState) -> bool:
        """Seed state with the required singleton ticket(s). Returns success."""
        if not singletons_0based:
            return True
        if singletons_mode == "concentrado":
            block = state.try_build_ticket(
                rng, balanced=False, max_backtracks=200, forced_vertices=tuple(singletons_0based)
            )
            if block is None:
                return False
            state.add_ticket(block)
        else:
            all_singleton_mask = 0
            for v in singletons_0based:
                all_singleton_mask |= 1 << v
            order = singletons_0based[:]
            rng.shuffle(order)
            for s in order:
                # Block every OTHER singleton (placed or not yet placed) so two
                # singletons never land on the same ticket in distributed mode.
                other_singletons_mask = all_singleton_mask & ~(1 << s)
                block = state.try_build_ticket(
                    rng,
                    balanced=False,
                    max_backtracks=200,
                    forced_vertices=(s,),
                    blocked_mask=other_singletons_mask,
                )
                if block is None:
                    return False
                state.add_ticket(block)
        return True

    best_tickets: list[tuple[int, ...]] = []
    best_deg_spread = UNIVERSE_SIZE
    restarts = 0
    swaps_accepted = 0

    while (time.perf_counter() - start_time) < time_budget_s:
        restarts += 1
        state = _PackingState()

        if not _place_singletons(state):
            continue  # unlucky draw; retry with a fresh state
        blocked_mask = singletons_blocked_mask

        # Phase 1: Constructive greedy fill
        while len(state.tickets) < n:
            block = state.try_build_ticket(
                rng,
                balanced=balanced,
                max_backtracks=24,
                blocked_mask=blocked_mask,
            )
            if block is None:
                block = state.try_build_ticket(
                    rng,
                    balanced=False,
                    max_backtracks=60,
                    prefer_compat=True,
                    blocked_mask=blocked_mask,
                )
            if block is None:
                break
            state.add_ticket(block)

        if len(state.tickets) == n:
            if use_strict_balance:
                swaps_accepted += state.rebalance_degrees(
                    rng, ideal_low, ideal_high, max_steps=1200, blocked_mask=blocked_mask
                )
            free_min, free_max = _free_degree_spread(state.degrees)
            spread = free_max - free_min
            if spread < best_deg_spread or len(best_tickets) < n:
                best_tickets = state.tickets[:]
                best_deg_spread = spread
            if (not use_strict_balance) or (free_min >= ideal_low and free_max <= ideal_high):
                break
            continue

        # Phase 2: Stinson 1-conflict hill-climbing (always preserves packing invariant!)
        max_steps = 1500 if n <= 82 else (4000 if n <= 92 else 12000)
        for step in range(max_steps):
            if len(state.tickets) == n:
                break
            if (step & 63) == 0 and (time.perf_counter() - start_time) >= time_budget_s:
                break

            move = state.try_stinson_swap(rng, blocked_mask=blocked_mask)
            if move is None:
                continue

            victim_idx, new_block = move
            if victim_idx == -1:
                # Pure +1 expansion!
                state.add_ticket(new_block)
                swaps_accepted += 1
                while len(state.tickets) < n:
                    extra = state.try_build_ticket(
                        rng,
                        balanced=False,
                        max_backtracks=50,
                        prefer_compat=True,
                        blocked_mask=blocked_mask,
                    )
                    if extra is None:
                        break
                    state.add_ticket(extra)
            else:
                state.remove_at(victim_idx)
                state.add_ticket(new_block)
                swaps_accepted += 1
                # Periodically check whether removing/replacing unlocked a fresh +1 block
                if (step & 15) == 0 and len(state.tickets) < n:
                    extra = state.try_build_ticket(
                        rng,
                        balanced=False,
                        max_backtracks=40,
                        prefer_compat=True,
                        blocked_mask=blocked_mask,
                    )
                    if extra is not None:
                        state.add_ticket(extra)

            if len(state.tickets) > len(best_tickets):
                best_tickets = state.tickets[:]
                free_min, free_max = _free_degree_spread(state.degrees)
                best_deg_spread = free_max - free_min
        if len(state.tickets) == n:
            if use_strict_balance:
                swaps_accepted += state.rebalance_degrees(
                    rng, ideal_low, ideal_high, max_steps=1200, blocked_mask=blocked_mask
                )
            free_min, free_max = _free_degree_spread(state.degrees)
            spread = free_max - free_min
            if spread < best_deg_spread:
                best_tickets = state.tickets[:]
                best_deg_spread = spread
            if (not use_strict_balance) or (free_min >= ideal_low and free_max <= ideal_high):
                break
            continue  # imperfect balance; retry with a fresh restart

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    # Convert from 0-based internal representation to sorted 1..60 tickets
    formatted = sorted([[v + 1 for v in t] for t in best_tickets])

    return PackingResult(
        tickets=formatted,
        target_n=n,
        achieved_n=len(formatted),
        seed=actual_seed,
        strategy=strategy,
        elapsed_ms=round(elapsed_ms, 2),
        restarts=restarts,
        swaps_accepted=swaps_accepted,
        singletons_placed=singletons_list if singletons_list else None,
        singletons_mode=singletons_mode if singletons_list else None,
        success=(len(formatted) == n),
    )


def generate_random_portfolio(n: int = DEFAULT_N, seed: int | None = None) -> list[list[int]]:
    """Generate N distinct uniformly random Mega-Sena tickets (no packing constraint)."""
    if n < 1:
        raise ValueError("N deve ser pelo menos 1.")
    rng = random.Random(seed)
    seen: set[tuple[int, ...]] = set()
    tickets: list[list[int]] = []
    universe = range(1, UNIVERSE_SIZE + 1)
    while len(tickets) < n:
        t = tuple(sorted(rng.sample(universe, TICKET_SIZE)))
        if t not in seen:
            seen.add(t)
            tickets.append(list(t))
    tickets.sort()
    return tickets
