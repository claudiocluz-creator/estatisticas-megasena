"""Fast combinatorial packing solver for P(60, 6, 2).

Uses 64-bit integer adjacency bitmasks to enforce |A_i ∩ A_j| <= 1 at O(k) cost
per insertion, combined with degree-balanced greedy construction and a
Stinson-style removal/reinsertion local search (plateau walks + ruin-and-recreate).
"""

from __future__ import annotations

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
    singleton_groups_placed: list[dict] | None = None
    priority_target_degree: int | None = None
    singleton_owners: dict[int, list[str]] | None = None
    priority_demoted: list[int] | None = None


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

    __slots__ = ("adj", "degrees", "pair_owner", "tickets", "ticket_masks")

    def __init__(self) -> None:
        self.adj: list[int] = [0] * UNIVERSE_SIZE
        self.degrees: list[int] = [0] * UNIVERSE_SIZE
        # pair_owner[u * 60 + v] (with u < v) stores ticket index or -1
        self.pair_owner: list[int] = [-1] * (UNIVERSE_SIZE * UNIVERSE_SIZE)
        self.tickets: list[tuple[int, ...]] = []
        self.ticket_masks: list[int] = []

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
        priority_mask: int = 0,
        priority_target: int = 0,
    ) -> tuple[int, ...] | None:
        """Build a single 6-element ticket compatible with all existing tickets.

        `blocked_mask` excludes vertices from ever being chosen. `forced_vertices`
        requires the ticket to contain exactly those vertices (used to seed
        concentrado priority tickets), provided they are pairwise non-adjacent
        and not in blocked_mask.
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

        def _eff_deg(v: int) -> float:
            if priority_mask and ((priority_mask >> v) & 1) and degrees[v] < priority_target:
                return degrees[v] - 1.2
            return float(degrees[v])

        if prefer_compat:
            # Bias toward vertices with the largest remaining free neighborhood
            eligible.sort(key=lambda v: (adj[v].bit_count(), _eff_deg(v), rng.random()))
            start_order = eligible[: min(len(eligible), 12)]
            rng.shuffle(start_order)
        elif balanced:
            min_deg = min(_eff_deg(v) for v in eligible)
            pool = [v for v in eligible if _eff_deg(v) <= min_deg + 0.5]
            if len(pool) < 6:
                pool = [v for v in eligible if _eff_deg(v) <= min_deg + 1.5]
            pool.sort(key=lambda v: (_eff_deg(v), adj[v].bit_count(), rng.random()))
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
                        scored.append((_eff_deg(u) * 4 - compat * 0.25 + rng.random() * 0.6, u))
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
        self,
        rng: random.Random,
        blocked_mask: int = 0,
        protected_masks: frozenset[int] = frozenset(),
    ) -> tuple[int, tuple[int, ...]] | None:
        """Classic Stinson 1-conflict move for 2-(v, k, 1) packings.

        Find a valid 5-clique {a, b, c, d, e} of unused pairs, then pick a 6th
        vertex f that conflicts with AT MOST ONE existing pair (hence one ticket).
        If f has 0 conflicts, return (-1, block) indicating a pure +1 expansion.
        A ticket whose mask is in `protected_masks` (e.g. a concentrado
        priority anchor) is never chosen as the victim to evict.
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
        chosen_mask = 0
        for x in chosen:
            chosen_mask |= 1 << x
        pool_mask = free_mask & ~chosen_mask

        cands = _iter_bits(pool_mask)
        rng.shuffle(cands)
        for f in cands[:24]:
            conflict_ticket: int | None = None
            ok = True
            for x in chosen:
                if (adj[x] >> f) & 1:
                    a, b = (x, f) if x < f else (f, x)
                    t_idx = owner[a * UNIVERSE_SIZE + b]
                    if t_idx == -1:
                        # Pre-seeded forbidden pair (phantom edge, not a real ticket).
                        ok = False
                        break
                    if conflict_ticket is None:
                        conflict_ticket = t_idx
                    elif conflict_ticket != t_idx:
                        ok = False
                        break
            if ok and conflict_ticket is not None:
                if blocked_mask and any(
                    (blocked_mask >> v) & 1 for v in self.tickets[conflict_ticket]
                ):
                    continue
                if self.ticket_masks[conflict_ticket] in protected_masks:
                    continue
                return (conflict_ticket, tuple(sorted(chosen + [f])))
        return None

    def rebalance_degrees(
        self,
        rng: random.Random,
        ideal_low: int,
        ideal_high: int,
        max_steps: int = 800,
        blocked_mask: int = 0,
        protected_masks: frozenset[int] = frozenset(),
        priority_set: frozenset[int] = frozenset(),
    ) -> int:
        """Reduce degree spread using invariant-preserving single-ticket replacements.

        Minimizes sum((deg[v] - target[v])^2) without ever violating
        |A_i ∩ A_j| <= 1, where priority vertices target `ideal_high` and
        non-priority vertices target `ideal_low` (or all share the same mean
        when `priority_set` is empty). A ticket whose mask is in
        `protected_masks` is never chosen as the victim to replace.
        """
        degrees = self.degrees
        accepted = 0
        has_prio = bool(priority_set)

        def _cost() -> int:
            if not has_prio:
                return sum(d * d for d in degrees)
            total = 0
            for v, d in enumerate(degrees):
                if v in priority_set:
                    diff = d - ideal_high
                    # Weight under-promoted priority vertices slightly higher.
                    total += diff * diff * 2 if d < ideal_high else diff * diff * 4
                else:
                    if d < ideal_low:
                        diff = ideal_low - d
                        total += diff * diff * 4
                    elif d > ideal_high:
                        diff = d - ideal_high
                        total += diff * diff * 4
                    elif d == ideal_high:
                        total += 1
            return total

        for _ in range(max_steps):
            cur_min = min(degrees)
            cur_max = max(degrees)
            prio_ok = (not has_prio) or all(degrees[v] == ideal_high for v in priority_set)
            if cur_min >= ideal_low and cur_max <= ideal_high and prio_ok:
                break

            if has_prio and cur_min >= ideal_low and cur_max <= ideal_high:
                over_idxs = [
                    i
                    for i, t in enumerate(self.tickets)
                    if any(v not in priority_set and degrees[v] == ideal_high for v in t)
                    and not (blocked_mask and any((blocked_mask >> v) & 1 for v in t))
                    and self.ticket_masks[i] not in protected_masks
                ]
            else:
                over_idxs = [
                    i
                    for i, t in enumerate(self.tickets)
                    if any(degrees[v] == cur_max for v in t)
                    and not (blocked_mask and any((blocked_mask >> v) & 1 for v in t))
                    and self.ticket_masks[i] not in protected_masks
                ]
            if not over_idxs:
                break
            victim_idx = rng.choice(over_idxs)
            old_cost = _cost()
            old_block = self.remove_at(victim_idx)

            cand = self.try_build_ticket(
                rng,
                balanced=True,
                max_backtracks=60,
                max_deg_cap=max(ideal_high, cur_max),
                blocked_mask=blocked_mask,
                priority_mask=sum(1 << v for v in priority_set) if has_prio else 0,
                priority_target=ideal_high if has_prio else 0,
            )
            if cand is not None:
                self.add_ticket(cand)
                new_cost = _cost()
                if new_cost <= old_cost:
                    if new_cost < old_cost:
                        accepted += 1
                    continue
                self.remove_at(len(self.tickets) - 1)

            self.add_ticket(old_block)
        return accepted


def _promote_priority_degrees(
    state: _PackingState,
    priority_vertices: list[int],
    ideal_high: int,
    rng: random.Random,
    max_attempts: int = 400,
    protected_masks: frozenset[int] = frozenset(),
) -> bool:
    """Swap-promote every priority vertex to degree == ideal_high.

    Phase A (exact 1-for-1 swaps): for an under-promoted priority vertex v
    (degree < ideal_high), scan non-protected tickets containing a non-priority
    vertex u at ideal_high; if v is compatible with the other 5 elements,
    replace u with v.

    Phase B (single-ticket rebuild): when no direct swap exists for a stuck v,
    temporarily remove a non-protected ticket holding non-priority vertices at
    ideal_high and try to rebuild a valid ticket containing v without dropping
    any priority vertex or exceeding ideal_high.
    """
    priority_set = set(priority_vertices)
    adj = state.adj
    degrees = state.degrees

    # Phase A: deterministic-pass direct swaps (fast & exact)
    made_progress = True
    while made_progress:
        under = [v for v in priority_vertices if degrees[v] < ideal_high]
        if not under:
            return True
        made_progress = False
        rng.shuffle(under)
        for v in under:
            if degrees[v] >= ideal_high:
                continue
            ticket_order = [
                i
                for i in range(len(state.tickets))
                if state.ticket_masks[i] not in protected_masks
            ]
            rng.shuffle(ticket_order)
            swapped = False
            for t_idx in ticket_order:
                block = state.tickets[t_idx]
                if v in block:
                    continue
                swappable = [u for u in block if u not in priority_set and degrees[u] == ideal_high]
                if not swappable:
                    continue
                rng.shuffle(swappable)
                for u in swappable:
                    rest = [x for x in block if x != u]
                    if any((adj[x] >> v) & 1 for x in rest):
                        continue
                    state.remove_at(t_idx)
                    state.add_ticket(tuple(sorted(rest + [v])))
                    swapped = True
                    made_progress = True
                    break
                if swapped:
                    break

    # Phase B: single-ticket rebuilds for any remaining stuck priority vertex
    # Preserve the strict [ideal_low, ideal_high] balance while raising priority degrees.
    ideal_low = ideal_high - 1
    for _ in range(max_attempts):
        under = [v for v in priority_vertices if degrees[v] < ideal_high]
        if not under:
            return True
        v = rng.choice(under)
        candidates = [
            i
            for i, block in enumerate(state.tickets)
            if state.ticket_masks[i] not in protected_masks
            and v not in block
            and all(u in priority_set or degrees[u] > ideal_low for u in block)
            and any(u not in priority_set and degrees[u] == ideal_high for u in block)
        ]
        if not candidates:
            break
        t_idx = rng.choice(candidates)
        old_block = state.remove_at(t_idx)
        old_under_total = sum(
            max(0, ideal_high - degrees[p]) for p in priority_vertices if p != v
        )
        # Try rebuilding a ticket that includes v and keeps all degrees <= ideal_high.
        blocked_over = 0
        for w in range(UNIVERSE_SIZE):
            if degrees[w] >= ideal_high:
                blocked_over |= 1 << w
        cand = state.try_build_ticket(
            rng,
            balanced=False,
            max_backtracks=60,
            blocked_mask=blocked_over,
            forced_vertices=(v,),
        )
        if cand is not None:
            state.add_ticket(cand)
            new_under_total = sum(max(0, ideal_high - degrees[p]) for p in priority_vertices)
            old_total_with_v = old_under_total + max(0, ideal_high - (degrees[v] - 1))
            if (
                new_under_total < old_total_with_v
                and min(degrees) >= ideal_low
                and max(degrees) <= ideal_high
            ):
                if all(degrees[p] >= ideal_high for p in priority_vertices):
                    return True
                continue
            state.remove_at(len(state.tickets) - 1)
        state.add_ticket(old_block)

    return not any(degrees[v] < ideal_high for v in priority_vertices)


SingletonMode = Literal["concentrado", "distribuido"]


@dataclass
class SingletonGroup:
    """A named set of 1..60 numbers suggested by one pool member to receive
    priority treatment: every number in the group is guaranteed the maximum
    possible degree (`ideal_high`, e.g. 8 of 75 tickets) instead of landing
    randomly in the low-degree bucket (7). Two modes layer on top of that
    guarantee:

    - "distribuido": numbers of the SAME group may never share a ticket with
      each other (though each remains free to share a ticket with a number
      from a different group).
    - "concentrado": all numbers of the group are forced onto one shared
      ticket (counting as one of each number's guaranteed appearances); the
      rest of their appearances stay free, like any other number.

    A number suggested by more than one person (with the same mode) is
    treated as a single shared requirement: one ticket satisfies everyone
    who asked for it, and the result's `singleton_owners` records every
    name attached to that number.
    """

    name: str
    numbers: list[int]
    mode: SingletonMode = "distribuido"


def _select_soft_priority_numbers(
    groups: list[SingletonGroup],
    owner_names: dict[int, list[str]],
    all_owned_numbers: set[int],
    high_slots: int,
    rng: random.Random,
) -> tuple[list[int], list[int]]:
    """Select `high_slots` numbers for degree `ideal_high` when total owned
    numbers exceed `high_slots`.

    Numbers are grouped by vote count (distinct owners, descending). Any tier
    that fits completely is promoted wholesale. On the boundary tier, remaining
    slots are filled fairly by round-robin across participants (with each
    participant's pool deterministically shuffled via `rng`).

    Returns `(promoted_1based_sorted, demoted_1based_sorted)`.
    """
    tiers: dict[int, list[int]] = {}
    for num in sorted(all_owned_numbers):
        votes = len(set(owner_names.get(num, ())))
        tiers.setdefault(votes, []).append(num)

    promoted: set[int] = set()
    remaining = high_slots
    for votes in sorted(tiers.keys(), reverse=True):
        if remaining <= 0:
            break
        tier_nums = tiers[votes]
        if len(tier_nums) <= remaining:
            promoted.update(tier_nums)
            remaining -= len(tier_nums)
            continue

        # Boundary tier: fair round-robin across participants.
        tier_set = set(tier_nums)
        by_owner: dict[str, list[int]] = {}
        owner_order: list[str] = []
        for g in groups:
            key = g.name or "(sem nome)"
            if key not in by_owner:
                by_owner[key] = []
                owner_order.append(key)
            for num in g.numbers:
                if num in tier_set and num not in by_owner[key]:
                    by_owner[key].append(num)

        for key in owner_order:
            rng.shuffle(by_owner[key])

        while remaining > 0:
            picked_any = False
            for key in owner_order:
                if remaining <= 0:
                    break
                pool = by_owner[key]
                while pool and pool[-1] in promoted:
                    pool.pop()
                if pool:
                    promoted.add(pool.pop())
                    remaining -= 1
                    picked_any = True
            if not picked_any:
                break

        # Safety fallback in case any number was somehow unassigned.
        if remaining > 0:
            leftover = [x for x in tier_nums if x not in promoted]
            rng.shuffle(leftover)
            for x in leftover[:remaining]:
                promoted.add(x)
                remaining -= 1

    demoted = sorted(all_owned_numbers - promoted)
    return sorted(promoted), demoted


def generate_packing(
    n: int = DEFAULT_N,
    seed: int | None = None,
    strategy: StrategyName = "balanced",
    time_budget_s: float = 15.0,
    singletons: list[int] | None = None,
    singletons_mode: SingletonMode = "distribuido",
    singleton_groups: list[SingletonGroup] | None = None,
    soft_priority: bool = False,
) -> PackingResult:
    """Generate N Mega-Sena tickets satisfying the packing invariant P(60, 6, 2).

    Every returned ticket is sorted ascending in 1..60, distinct, and satisfies
    |A_i ∩ A_j| <= 1 for all i != j.

    `singletons`/`singletons_mode` is the legacy single-group form (equivalent
    to one unnamed `SingletonGroup`). `singleton_groups` supports multiple
    named groups (e.g. one per person in a pool), each with its own mode. See
    `SingletonGroup` for the priority-degree semantics of each mode. A number
    may not be claimed by both a "concentrado" and a "distribuido" group at
    the same time.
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

    groups: list[SingletonGroup] = list(singleton_groups) if singleton_groups else []
    if singletons:
        if singletons_mode not in ("concentrado", "distribuido"):
            raise ValueError(f"Modo de singleton inválido: {singletons_mode!r}.")
        groups.append(SingletonGroup(name="", numbers=list(singletons), mode=singletons_mode))

    for g in groups:
        if g.mode not in ("concentrado", "distribuido"):
            raise ValueError(f"Modo de singleton inválido no grupo {g.name!r}: {g.mode!r}.")
        if len(set(g.numbers)) != len(g.numbers):
            raise ValueError(f"Grupo {g.name!r} tem dezenas repetidas dentro de si mesmo.")
        for s in g.numbers:
            if not isinstance(s, int) or isinstance(s, bool) or not (1 <= s <= UNIVERSE_SIZE):
                raise ValueError(
                    f"Dezena inválida no grupo {g.name!r}: {s!r} (deve estar entre 1 e {UNIVERSE_SIZE})."
                )
        if g.mode == "concentrado" and len(g.numbers) > TICKET_SIZE:
            raise ValueError(
                f"Grupo {g.name!r} em modo concentrado aceita no máximo {TICKET_SIZE} dezenas."
            )

    concentrado_idxs = [i for i, g in enumerate(groups) if g.mode == "concentrado"]
    distribuido_idxs = [i for i, g in enumerate(groups) if g.mode == "distribuido"]

    # A number may belong to both a concentrado and a distribuido group at
    # once (e.g. two pool members sharing a suggested number but choosing
    # different modes): the concentrado ticket is built honoring the
    # distribuido forbidden-pair constraints already pre-seeded into
    # adjacency (see `_seed_forbidden_pairs`), so both requirements are
    # satisfied simultaneously without conflict.
    conc_owners: dict[int, list[int]] = {}
    for i in concentrado_idxs:
        for num in groups[i].numbers:
            conc_owners.setdefault(num, []).append(i)

    # Union-Find merge of concentrado groups that share >= 2 numbers (by
    # P(60,6,2), two distinct tickets may share at most 1 number, so sharing
    # >= 2 forces them onto the same physical anchor ticket). Two concentrado
    # groups that share only 1 number stay as separate anchor tickets.
    parent = list(range(len(groups)))

    def _find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def _union(a: int, b: int) -> None:
        ra, rb = _find(a), _find(b)
        if ra != rb:
            parent[ra] = rb

    for pos, i in enumerate(concentrado_idxs):
        set_i = set(groups[i].numbers)
        for j in concentrado_idxs[pos + 1 :]:
            shared = set_i & set(groups[j].numbers)
            if len(shared) >= 2:
                _union(i, j)

    merged_concentrado: dict[int, dict] = {}
    for i in concentrado_idxs:
        root = _find(i)
        entry = merged_concentrado.setdefault(root, {"names": [], "numbers": set()})
        if groups[i].name:
            entry["names"].append(groups[i].name)
        entry["numbers"].update(groups[i].numbers)
    concentrado_merged_list = list(merged_concentrado.values())
    for entry in concentrado_merged_list:
        if len(entry["numbers"]) > TICKET_SIZE:
            raise ValueError(
                f"Grupos concentrados {entry['names']} compartilham 2 ou mais dezenas e juntos somam "
                f"{len(entry['numbers'])} dezenas distintas, mais que {TICKET_SIZE} (um bilhete)."
            )
    if len(concentrado_merged_list) > n:
        raise ValueError(
            "N é menor que o número de bilhetes concentrados necessários para os grupos de prioridade."
        )

    # Pairs already belonging to a concentrado anchor ticket are exempt from
    # pre-seeding as phantom forbidden edges: the anchor ticket itself gets
    # built intact, and once placed, P(60,6,2) automatically forbids those
    # pairs from ever co-occurring in any of the other N-1 tickets.
    conc_anchor_pairs: set[tuple[int, int]] = set()
    for entry in concentrado_merged_list:
        nums_sorted = sorted(entry["numbers"])
        for a_idx in range(len(nums_sorted)):
            for b_idx in range(a_idx + 1, len(nums_sorted)):
                conc_anchor_pairs.add((nums_sorted[a_idx], nums_sorted[b_idx]))

    # For distribuido numbers: map each number -> OTHER numbers sharing any of
    # its original groups (these can never land on the same ticket as it).
    dist_peers: dict[int, set[int]] = {}
    for i in distribuido_idxs:
        nums = groups[i].numbers
        for num in nums:
            dist_peers.setdefault(num, set()).update(x for x in nums if x != num)

    owner_names: dict[int, list[str]] = {}
    for g in groups:
        for num in g.numbers:
            owner_names.setdefault(num, []).append(g.name or "(sem nome)")

    all_owned_numbers: set[int] = set()
    for g in groups:
        all_owned_numbers.update(g.numbers)
    all_owned_0based = [v - 1 for v in sorted(all_owned_numbers)]

    actual_seed = seed if seed is not None else random.SystemRandom().randrange(0, 2**31 - 1)
    rng = random.Random(actual_seed)
    balanced = strategy == "balanced"
    start_time = time.perf_counter()

    total_marks = n * TICKET_SIZE
    ideal_low = total_marks // UNIVERSE_SIZE
    ideal_high = ideal_low if total_marks % UNIVERSE_SIZE == 0 else ideal_low + 1
    high_slots = total_marks - UNIVERSE_SIZE * ideal_low
    use_strict_balance = balanced and (n <= 85)
    needs_promotion = bool(all_owned_0based) and high_slots > 0

    priority_demoted: list[int] | None = None
    promoted_0based = all_owned_0based

    if needs_promotion and len(all_owned_0based) > high_slots:
        if not soft_priority:
            raise ValueError(
                f"Combinação inviável: {len(all_owned_0based)} dezenas priorizadas para N={n} apostas, "
                f"mas apenas {high_slots} dezenas podem ter o grau máximo ({ideal_high}) simultaneamente "
                f"(as outras {UNIVERSE_SIZE - high_slots} ficam em grau {ideal_low}). "
                f"Reduza para no máximo {high_slots} dezenas priorizadas, aumente N ou ative o modo flexível (soft)."
            )
        promoted_1based, demoted_1based = _select_soft_priority_numbers(
            groups, owner_names, all_owned_numbers, high_slots, rng
        )
        promoted_0based = [v - 1 for v in promoted_1based]
        priority_demoted = demoted_1based

    def _seed_forbidden_pairs(state: _PackingState) -> None:
        """Pre-populate adjacency with same-group ("distribuido") forbidden
        pairs before any ticket is built, so they can never co-occur —
        without creating a ticket or incrementing any degree.

        Pairs that already belong to a concentrado anchor ticket are skipped
        here (Solution 1): the anchor keeps them together once, and P(60,6,2)
        forbids them from ever co-occurring again in any other ticket."""
        for num, peers in dist_peers.items():
            v = num - 1
            for p in peers:
                pair = (num, p) if num < p else (p, num)
                if pair in conc_anchor_pairs:
                    continue
                w = p - 1
                state.adj[v] |= 1 << w
                state.adj[w] |= 1 << v

    def _seed_concentrado_tickets(state: _PackingState) -> bool:
        """Force one shared ticket per merged concentrado group."""
        for entry in concentrado_merged_list:
            forced = tuple(sorted(num - 1 for num in entry["numbers"]))
            block = state.try_build_ticket(
                rng, balanced=False, max_backtracks=300, forced_vertices=forced
            )
            if block is None:
                return False
            state.add_ticket(block)
        return True

    best_tickets: list[tuple[int, ...]] = []
    best_deg_spread = UNIVERSE_SIZE
    best_under_count = UNIVERSE_SIZE
    priority_frozenset = frozenset(promoted_0based)
    priority_bitmask = 0
    for _pv in promoted_0based:
        priority_bitmask |= 1 << _pv
    restarts = 0
    swaps_accepted = 0

    while (time.perf_counter() - start_time) < time_budget_s:
        restarts += 1
        state = _PackingState()
        _seed_forbidden_pairs(state)

        if not _seed_concentrado_tickets(state):
            continue  # unlucky draw; retry with a fresh state

        # The concentrado anchor tickets (just seeded, one per merged group)
        # must never be evicted by the Stinson hill-climb or the degree
        # rebalancer below — only their content identifies them, since
        # ticket indices shift as other tickets are added/removed.
        protected_masks = frozenset(
            state.ticket_masks[i] for i in range(len(concentrado_merged_list))
        )

        # Phase 1: Constructive greedy fill
        while len(state.tickets) < n:
            block = state.try_build_ticket(
                rng,
                balanced=balanced,
                max_backtracks=24,
                priority_mask=priority_bitmask if needs_promotion else 0,
                priority_target=ideal_high,
            )
            if block is None:
                block = state.try_build_ticket(
                    rng,
                    balanced=False,
                    max_backtracks=60,
                    prefer_compat=True,
                    priority_mask=priority_bitmask if needs_promotion else 0,
                    priority_target=ideal_high,
                )
            if block is None:
                break
            state.add_ticket(block)

        if len(state.tickets) == n:
            if use_strict_balance:
                swaps_accepted += state.rebalance_degrees(
                    rng,
                    ideal_low,
                    ideal_high,
                    max_steps=1200,
                    protected_masks=protected_masks,
                    priority_set=priority_frozenset if needs_promotion else frozenset(),
                )
            ok_promotion = (
                _promote_priority_degrees(
                    state, promoted_0based, ideal_high, rng, protected_masks=protected_masks
                )
                if needs_promotion
                else True
            )
            ok_balance = (not use_strict_balance) or (
                min(state.degrees) >= ideal_low and max(state.degrees) <= ideal_high
            )
            spread = max(state.degrees) - min(state.degrees)
            under_cnt = (
                sum(1 for v in promoted_0based if state.degrees[v] < ideal_high)
                if needs_promotion
                else 0
            )
            if ok_balance and ok_promotion:
                best_tickets = state.tickets[:]
                best_deg_spread = spread
                best_under_count = under_cnt
                break
            if (
                len(best_tickets) < n
                or (under_cnt, spread) < (best_under_count, best_deg_spread)
            ):
                best_tickets = state.tickets[:]
                best_deg_spread = spread
                best_under_count = under_cnt
            continue

        # Phase 2: Stinson 1-conflict hill-climbing (always preserves packing invariant!)
        max_steps = 1500 if n <= 82 else (4000 if n <= 92 else 12000)
        for step in range(max_steps):
            if len(state.tickets) == n:
                break
            if (step & 63) == 0 and (time.perf_counter() - start_time) >= time_budget_s:
                break

            move = state.try_stinson_swap(rng, protected_masks=protected_masks)
            if move is None:
                continue

            victim_idx, new_block = move
            if victim_idx == -1:
                # Pure +1 expansion!
                state.add_ticket(new_block)
                swaps_accepted += 1
                while len(state.tickets) < n:
                    extra = state.try_build_ticket(rng, balanced=False, max_backtracks=50, prefer_compat=True)
                    if extra is None:
                        break
                    state.add_ticket(extra)
            else:
                state.remove_at(victim_idx)
                state.add_ticket(new_block)
                swaps_accepted += 1
                if (step & 15) == 0 and len(state.tickets) < n:
                    extra = state.try_build_ticket(rng, balanced=False, max_backtracks=40, prefer_compat=True)
                    if extra is not None:
                        state.add_ticket(extra)

            if len(state.tickets) > len(best_tickets):
                best_tickets = state.tickets[:]
                best_deg_spread = max(state.degrees) - min(state.degrees)
        if len(state.tickets) == n:
            if use_strict_balance:
                swaps_accepted += state.rebalance_degrees(
                    rng,
                    ideal_low,
                    ideal_high,
                    max_steps=1200,
                    protected_masks=protected_masks,
                    priority_set=priority_frozenset if needs_promotion else frozenset(),
                )
            ok_promotion = (
                _promote_priority_degrees(
                    state, promoted_0based, ideal_high, rng, protected_masks=protected_masks
                )
                if needs_promotion
                else True
            )
            ok_balance = (not use_strict_balance) or (
                min(state.degrees) >= ideal_low and max(state.degrees) <= ideal_high
            )
            spread = max(state.degrees) - min(state.degrees)
            under_cnt = (
                sum(1 for v in promoted_0based if state.degrees[v] < ideal_high)
                if needs_promotion
                else 0
            )
            if ok_balance and ok_promotion:
                best_tickets = state.tickets[:]
                best_deg_spread = spread
                best_under_count = under_cnt
                break
            if (
                len(best_tickets) < n
                or (under_cnt, spread) < (best_under_count, best_deg_spread)
            ):
                best_tickets = state.tickets[:]
                best_deg_spread = spread
                best_under_count = under_cnt
            continue  # imperfect balance/promotion; retry with a fresh restart

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    # Convert from 0-based internal representation to sorted 1..60 tickets
    formatted = sorted([[v + 1 for v in t] for t in best_tickets])

    flat_singletons = sorted(all_owned_numbers) if all_owned_numbers else None
    # Legacy single-mode field: only meaningful when every group agrees on one mode.
    distinct_modes = {g.mode for g in groups}
    flat_mode = next(iter(distinct_modes)) if len(distinct_modes) == 1 else None
    groups_placed = (
        [{"name": g.name, "numbers": sorted(g.numbers), "mode": g.mode} for g in groups]
        if groups
        else None
    )

    return PackingResult(
        tickets=formatted,
        target_n=n,
        achieved_n=len(formatted),
        seed=actual_seed,
        strategy=strategy,
        elapsed_ms=round(elapsed_ms, 2),
        restarts=restarts,
        swaps_accepted=swaps_accepted,
        singletons_placed=flat_singletons,
        singletons_mode=flat_mode,
        singleton_groups_placed=groups_placed,
        priority_target_degree=ideal_high if groups else None,
        singleton_owners=owner_names if groups else None,
        priority_demoted=priority_demoted,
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
