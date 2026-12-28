"""Repro script for the real 4-person pool dataset (Alice/Soso/Isabelle/Esau),
including the cross-mode shared numbers (21: Soso+Esau, both distribuido;
42: Alice concentrado + Esau distribuido). Run with:
    .venv/Scripts/python.exe scripts/debug_priority_groups.py

KNOWN BUG as of 2026-12-28 (see HANDOVER.md): numbers 42/10/21/19/54 can
still end up violating the distribuido forbidden-pair constraint (e.g. 42
co-occurring with 35 or 10, both Esau's) and/or fail to reach the full
priority_target_degree, specifically when a number is shared across a
concentrado group and a distribuido group. Root cause not yet found; ruled
out so far: _seed_forbidden_pairs bit direction, try_build_ticket's DFS
avail-mask propagation, _promote_priority_degrees' compatibility check,
remove_at's mask-based bit clearing, try_stinson_swap's "+1 expansion"
branch. Suspect: the try_stinson_swap "single real-ticket conflict" branch
(the `conflict_ticket` tracking against `pair_owner`, which is never set
for pre-seeded phantom forbidden bits) and/or something in how a shared
(multi-group) priority number gets handled by multiple passes at once —
not yet confirmed. Add prints/asserts after each phase (seed, phase 1,
phase 2, rebalance, promotion) to localize exactly when the violation
first appears.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from megapack.generator import generate_packing, SingletonGroup

groups = [
    SingletonGroup(name="Alice", numbers=[1, 9, 25, 42], mode="concentrado"),
    SingletonGroup(name="Soso", numbers=[4, 8, 21, 23, 49, 53], mode="distribuido"),
    SingletonGroup(name="Isabelle", numbers=[6, 19, 27, 56], mode="concentrado"),
    SingletonGroup(name="Esau", numbers=[37, 21, 54, 42, 35, 10], mode="distribuido"),
]

import time
t0 = time.perf_counter()
res = generate_packing(n=75, seed=42, singleton_groups=groups, time_budget_s=20.0)
t1 = time.perf_counter()

print(f"success={res.success} achieved_n={res.achieved_n} elapsed_ms={res.elapsed_ms:.1f} "
      f"restarts={res.restarts} swaps={res.swaps_accepted} wall={1000*(t1-t0):.1f}ms")
print(f"priority_target_degree={res.priority_target_degree}")
print(f"singletons_placed={res.singletons_placed}")
print(f"singleton_owners={res.singleton_owners}")

degrees = [0] * 60
for t in res.tickets:
    for v in t:
        degrees[v - 1] += 1

all_owned = sorted(set(n for g in groups for n in g.numbers))
print("\nDegree check for owned numbers (expect all == priority_target_degree):")
for num in all_owned:
    print(f"  {num:2d}: degree={degrees[num-1]}  owners={res.singleton_owners.get(num)}")

other_degrees = [d for i, d in enumerate(degrees, start=1) if i not in all_owned]
print(f"\nOther numbers degree range: min={min(other_degrees)} max={max(other_degrees)}")

# Validate invariant |A_i ∩ A_j| <= 1
import itertools
viol = 0
for a, b in itertools.combinations(res.tickets, 2):
    if len(set(a) & set(b)) > 1:
        viol += 1
print(f"Overlap violations: {viol}")

# Validate concentrado anchors
for g in groups:
    if g.mode == "concentrado":
        found = any(all(num in t for num in g.numbers) for t in res.tickets)
        print(f"Concentrado anchor ticket found for {g.name} {g.numbers}: {found}")

# Validate distribuido peers never share a ticket
for g in groups:
    if g.mode == "distribuido":
        nums = g.numbers
        bad = [t for t in res.tickets if sum(1 for x in nums if x in t) > 1]
        print(f"Distribuido group {g.name} same-group co-occurrence violations: {len(bad)}  example={bad[:2]}")

print(f"\nTotal tickets: {len(res.tickets)} distinct: {len(set(tuple(t) for t in res.tickets))}")
