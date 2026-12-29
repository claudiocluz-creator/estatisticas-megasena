"""Tests rigorously verifying P(60, 6, 2) packing solver invariants."""

import itertools

import pytest

from megapack.auditor import audit_packing
from megapack.constants import DEFAULT_N, JOHNSON_BOUND, MAX_ELEMENT_DEGREE, TICKET_SIZE, UNIVERSE_SIZE
from megapack.generator import SingletonGroup, generate_packing, generate_random_portfolio


def _assert_valid_packing(tickets: list[list[int]], expected_n: int) -> None:
    assert len(tickets) == expected_n
    seen = set()
    degrees = [0] * UNIVERSE_SIZE
    for t in tickets:
        assert len(t) == TICKET_SIZE
        assert t == sorted(t)
        assert len(set(t)) == TICKET_SIZE
        assert all(1 <= v <= UNIVERSE_SIZE for v in t)
        tup = tuple(t)
        assert tup not in seen
        seen.add(tup)
        for v in t:
            degrees[v - 1] += 1

    assert max(degrees) <= MAX_ELEMENT_DEGREE
    for a, b in itertools.combinations(tickets, 2):
        assert len(set(a) & set(b)) <= 1


@pytest.mark.parametrize("seed", [0, 7, 42, 2026])
def test_default_n75_balanced_invariants(seed: int):
    res = generate_packing(n=DEFAULT_N, seed=seed, strategy="balanced")
    assert res.success is True
    assert res.achieved_n == DEFAULT_N
    assert res.elapsed_ms < 2000.0
    _assert_valid_packing(res.tickets, DEFAULT_N)

    audit = audit_packing(res.tickets)
    assert audit["valid"] is True
    assert audit["exclusivity_guaranteed"] is True
    assert audit["max_overlap_found"] <= 1
    assert audit["violation_count"] == 0
    # Strict tight balance for N=75: every number appears exactly 7 or 8 times (30x7 + 30x8 = 450)
    assert audit["degrees"]["min"] == 7
    assert audit["degrees"]["max"] == 8
    assert audit["coverage"]["pairs_covered"] == DEFAULT_N * 15
    assert audit["coverage"]["pair_redundancy"] == 0
    assert audit["coverage"]["triples_covered"] == DEFAULT_N * 20
    assert audit["coverage"]["quads_covered"] == DEFAULT_N * 15
    assert audit["coverage"]["quad_redundancy"] == 0


def test_random_greedy_strategy():
    res = generate_packing(n=60, seed=123, strategy="random_greedy")
    assert res.success is True
    _assert_valid_packing(res.tickets, 60)


def test_higher_n_packing():
    res = generate_packing(n=85, seed=99, strategy="balanced", time_budget_s=10.0)
    assert res.success is True
    _assert_valid_packing(res.tickets, 85)


def test_determinism_with_same_seed():
    r1 = generate_packing(n=75, seed=1337, strategy="balanced")
    r2 = generate_packing(n=75, seed=1337, strategy="balanced")
    assert r1.tickets == r2.tickets


def test_small_edge_cases():
    r1 = generate_packing(n=1, seed=1)
    assert r1.success is True
    _assert_valid_packing(r1.tickets, 1)

    r2 = generate_packing(n=2, seed=2)
    assert r2.success is True
    _assert_valid_packing(r2.tickets, 2)


def test_out_of_bounds_parameters():
    with pytest.raises(ValueError):
        generate_packing(n=0)
    with pytest.raises(ValueError):
        generate_packing(n=JOHNSON_BOUND + 1)
    with pytest.raises(ValueError):
        generate_packing(n=10, strategy="invalid")  # type: ignore[arg-type]


def test_random_portfolio_basic():
    tickets = generate_random_portfolio(n=75, seed=42)
    assert len(tickets) == 75
    assert len({tuple(t) for t in tickets}) == 75


def _singleton_counts(tickets: list[list[int]], singletons: list[int]) -> dict[int, int]:
    counts = {s: 0 for s in singletons}
    for t in tickets:
        for s in singletons:
            if s in t:
                counts[s] += 1
    return counts


@pytest.mark.parametrize("seed", [0, 7, 42])
def test_singletons_distribuido(seed: int):
    singletons = [6, 23, 27]
    res = generate_packing(n=75, seed=seed, singletons=singletons, singletons_mode="distribuido")
    assert res.success is True
    assert res.singletons_placed == sorted(singletons)
    assert res.singletons_mode == "distribuido"
    assert res.priority_target_degree == 8
    _assert_valid_packing(res.tickets, 75)

    counts = _singleton_counts(res.tickets, singletons)
    assert all(c == 8 for c in counts.values())

    # Distributed: no two priority numbers from the same group may share a ticket.
    for t in res.tickets:
        assert sum(1 for s in singletons if s in t) <= 1


@pytest.mark.parametrize("seed", [0, 7, 42])
def test_singletons_concentrado(seed: int):
    singletons = [6, 23, 27]
    res = generate_packing(n=75, seed=seed, singletons=singletons, singletons_mode="concentrado")
    assert res.success is True
    assert res.singletons_placed == sorted(singletons)
    assert res.singletons_mode == "concentrado"
    assert res.priority_target_degree == 8
    _assert_valid_packing(res.tickets, 75)

    counts = _singleton_counts(res.tickets, singletons)
    assert all(c == 8 for c in counts.values())

    # Concentrado: all numbers of the group must share an anchor ticket.
    assert any(all(s in t for s in singletons) for t in res.tickets)


def test_singletons_single_number():
    res = generate_packing(n=75, seed=42, singletons=[1], singletons_mode="distribuido")
    assert res.success is True
    assert res.priority_target_degree == 8
    _assert_valid_packing(res.tickets, 75)
    assert _singleton_counts(res.tickets, [1])[1] == 8


def test_singletons_preserve_degree_balance_for_other_numbers():
    # Priority numbers receive degree 8 (ideal_high); every other number stays
    # within the strict [7, 8] balance expected for N=75.
    singletons = [6, 23, 27]
    res = generate_packing(n=75, seed=42, singletons=singletons, singletons_mode="distribuido")
    degrees = [0] * UNIVERSE_SIZE
    for t in res.tickets:
        for v in t:
            degrees[v - 1] += 1
    for s in singletons:
        assert degrees[s - 1] == 8
    other_degrees = [d for i, d in enumerate(degrees, start=1) if i not in singletons]
    assert min(other_degrees) >= 7
    assert max(other_degrees) <= 8


def test_priority_groups_multi_person_shared_cross_mode():
    groups = [
        SingletonGroup(name="Alice", numbers=[1, 9, 25, 42], mode="concentrado"),
        SingletonGroup(name="Soso", numbers=[4, 8, 21, 23, 49, 53], mode="distribuido"),
        SingletonGroup(name="Isabelle", numbers=[6, 19, 27, 56], mode="concentrado"),
        SingletonGroup(name="Esau", numbers=[37, 21, 54, 42, 35, 10], mode="distribuido"),
    ]
    res = generate_packing(n=75, seed=42, singleton_groups=groups, time_budget_s=20.0)
    assert res.success is True
    _assert_valid_packing(res.tickets, 75)

    assert res.singleton_owners is not None
    assert res.singleton_owners[21] == ["Soso", "Esau"]
    assert res.singleton_owners[42] == ["Alice", "Esau"]

    # Concentrado anchor tickets must exist.
    for g in groups:
        if g.mode == "concentrado":
            assert any(all(num in t for num in g.numbers) for t in res.tickets)

    # Distribuido same-group numbers must never co-occur (including cross-mode shared 42!).
    for g in groups:
        if g.mode == "distribuido":
            for t in res.tickets:
                assert sum(1 for num in g.numbers if num in t) <= 1


def test_singletons_too_many_priority_numbers():
    # For N=75, only 30 numbers can hold degree 8 simultaneously.
    with pytest.raises(ValueError):
        generate_packing(n=75, seed=1, singletons=list(range(1, 32)), singletons_mode="distribuido")


def test_singletons_invalid_number():
    with pytest.raises(ValueError):
        generate_packing(n=75, seed=1, singletons=[0])
    with pytest.raises(ValueError):
        generate_packing(n=75, seed=1, singletons=[61])


def test_singletons_too_many_for_concentrado():
    with pytest.raises(ValueError):
        generate_packing(
            n=75, seed=1, singletons=[1, 2, 3, 4, 5, 6, 7], singletons_mode="concentrado"
        )


def test_singletons_more_than_n():
    # 3 concentrado groups need at least 3 anchor tickets.
    groups = [
        SingletonGroup(name="A", numbers=[1], mode="concentrado"),
        SingletonGroup(name="B", numbers=[2], mode="concentrado"),
        SingletonGroup(name="C", numbers=[3], mode="concentrado"),
    ]
    with pytest.raises(ValueError):
        generate_packing(n=2, seed=1, singleton_groups=groups)


def test_singletons_invalid_mode():
    with pytest.raises(ValueError):
        generate_packing(n=75, seed=1, singletons=[1], singletons_mode="invalido")  # type: ignore[arg-type]


def test_no_singletons_is_backward_compatible():
    res = generate_packing(n=75, seed=42)
    assert res.singletons_placed is None
    assert res.singletons_mode is None
    assert res.singleton_groups_placed is None
    assert res.priority_target_degree is None
    assert res.singleton_owners is None


def test_concentrado_anchor_pair_exempt_from_distribuido_conflict():
    # Two 6-number concentrado anchors sharing only 1 number (25) coexist as
    # separate anchor tickets; the distribuido pair (9, 47) is allowed SOLELY
    # inside Elaine (2)'s anchor ticket and forbidden in every other ticket.
    groups = [
        SingletonGroup(name="May Alice", numbers=[1, 2, 5, 18, 25, 42], mode="concentrado"),
        SingletonGroup(name="May Alice", numbers=[9, 47, 49], mode="distribuido"),
        SingletonGroup(name="May Soso", numbers=[4, 8, 21, 23, 49, 53], mode="distribuido"),
        SingletonGroup(name="Isabelle", numbers=[6, 19, 27, 56], mode="concentrado"),
        SingletonGroup(name="Esaú", numbers=[37, 21, 54, 42, 35, 10], mode="distribuido"),
        SingletonGroup(name="Elaine (1)", numbers=[7, 14, 23, 36, 48, 59], mode="concentrado"),
        SingletonGroup(name="Elaine (2)", numbers=[9, 16, 25, 34, 47, 60], mode="concentrado"),
    ]
    res = generate_packing(n=75, seed=42, singleton_groups=groups, time_budget_s=15.0)
    assert res.success is True
    _assert_valid_packing(res.tickets, 75)

    for g in groups:
        if g.mode == "concentrado":
            assert any(all(num in t for num in g.numbers) for t in res.tickets)

    elaine2 = [9, 16, 25, 34, 47, 60]
    co_9_47 = [t for t in res.tickets if 9 in t and 47 in t]
    assert co_9_47 == [elaine2]

    # Other distribuido groups must have zero same-group co-occurrences.
    for g in groups:
        if g.mode == "distribuido" and g.name != "May Alice":
            for t in res.tickets:
                assert sum(1 for num in g.numbers if num in t) <= 1


def test_concentrado_groups_sharing_two_numbers_over_ticket_size_fail_fast():
    groups = [
        SingletonGroup(name="May Alice", numbers=[1, 2, 5, 9, 18, 25], mode="concentrado"),
        SingletonGroup(name="Elaine (2)", numbers=[9, 16, 25, 34, 47, 60], mode="concentrado"),
    ]
    with pytest.raises(ValueError, match="2 ou mais dezenas"):
        generate_packing(n=75, seed=42, singleton_groups=groups)


def test_soft_priority_mode_fits_38_numbers_into_n75():
    groups = [
        SingletonGroup(name="May Alice", numbers=[1, 2, 5, 18, 25, 42], mode="concentrado"),
        SingletonGroup(name="May Alice", numbers=[9, 47, 49], mode="distribuido"),
        SingletonGroup(name="May Soso", numbers=[4, 8, 21, 23, 49, 53], mode="concentrado"),
        SingletonGroup(name="Isabelle", numbers=[6, 15, 19, 26, 27, 56], mode="concentrado"),
        SingletonGroup(name="Esaú", numbers=[10, 21, 35, 37, 42, 54], mode="concentrado"),
        SingletonGroup(name="Elaine (1)", numbers=[7, 14, 23, 36, 48, 59], mode="concentrado"),
        SingletonGroup(name="Elaine (2)", numbers=[9, 16, 25, 34, 47, 60], mode="concentrado"),
        SingletonGroup(name="Cláudio", numbers=[17, 30, 31, 41, 46, 51], mode="concentrado"),
    ]
    # Strict mode still rejects 38 > 30 for N=75.
    with pytest.raises(ValueError, match="soft"):
        generate_packing(n=75, seed=42, singleton_groups=groups, soft_priority=False)

    res = generate_packing(
        n=75, seed=42, singleton_groups=groups, soft_priority=True, time_budget_s=15.0
    )
    assert res.success is True
    _assert_valid_packing(res.tickets, 75)

    assert res.priority_demoted is not None
    assert len(res.priority_demoted) == 8

    # All 7 concentrado anchor tickets remain intact.
    for g in groups:
        if g.mode == "concentrado":
            assert any(all(num in t for num in g.numbers) for t in res.tickets)

    degs = [sum(1 for t in res.tickets if v in t) for v in range(1, 61)]
    assert min(degs) == 7 and max(degs) == 8

    # All 7 multi-vote numbers (2+ owners) must be guaranteed degree 8.
    for mv in (9, 21, 23, 25, 42, 47, 49):
        assert mv not in res.priority_demoted
        assert degs[mv - 1] == 8
