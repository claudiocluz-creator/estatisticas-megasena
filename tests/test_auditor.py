"""Tests for the formal combinatorial auditor."""

from megapack.auditor import audit_packing
from megapack.generator import generate_packing


def test_auditor_accepts_valid_packing():
    res = generate_packing(n=75, seed=55)
    audit = audit_packing(res.tickets)
    assert audit["valid"] is True
    assert audit["exclusivity_guaranteed"] is True
    assert audit["total_ticket_pairs"] == 75 * 74 // 2
    assert audit["overlap_histogram"]["2"] == 0
    assert audit["overlap_histogram"]["3"] == 0
    assert audit["overlap_histogram"]["4"] == 0
    assert audit["overlap_histogram"]["5"] == 0
    assert audit["overlap_histogram"]["6"] == 0
    assert all(c["passed"] for c in audit["checks"])


def test_auditor_detects_overlap_violation():
    tickets = [
        [1, 2, 3, 4, 5, 6],
        [1, 2, 7, 8, 9, 10],  # shares {1, 2} -> overlap 2
    ]
    audit = audit_packing(tickets)
    assert audit["valid"] is False
    assert audit["exclusivity_guaranteed"] is False
    assert audit["max_overlap_found"] == 2
    assert audit["violation_count"] == 1
    assert audit["violations_sample"][0]["shared"] == [1, 2]


def test_auditor_detects_duplicates():
    tickets = [
        [1, 2, 3, 4, 5, 6],
        [6, 5, 4, 3, 2, 1],
    ]
    audit = audit_packing(tickets)
    assert audit["valid"] is False
    assert len(audit["duplicate_pairs"]) == 1


def test_auditor_detects_invalid_domain_and_size():
    tickets = [
        [0, 2, 3, 4, 5, 6],      # 0 out of range
        [1, 2, 3, 4, 5],         # wrong size
        [1, 2, 3, 4, 5, 61],     # 61 out of range
        [1, 1, 2, 3, 4, 5],      # duplicate inside ticket
    ]
    audit = audit_packing(tickets)
    assert audit["valid"] is False
    assert len(audit["invalid_tickets"]) == 4


def test_auditor_empty_portfolio():
    audit = audit_packing([])
    assert audit["valid"] is False
    assert audit["n"] == 0
