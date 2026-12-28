"""Formal combinatorial auditor for Mega-Sena ticket portfolios."""

from __future__ import annotations

import itertools
from typing import Any

import numpy as np

from .constants import (
    JOHNSON_BOUND,
    MAX_ELEMENT_DEGREE,
    MAX_OVERLAP,
    PRIZE_MIN_HITS,
    QUADS_PER_TICKET,
    TICKET_SIZE,
    TOTAL_PAIRS,
    TOTAL_QUADS,
    TOTAL_TRIPLES,
    UNIVERSE_SIZE,
)
from .math_core import compute_theoretical_metrics


def audit_packing(tickets: list[list[int]]) -> dict[str, Any]:
    """Audit all mathematical invariants of a Mega-Sena portfolio against P(60, 6, 2).

    Checks:
      1. Non-empty portfolio.
      2. Every ticket has exactly k=6 distinct integers in [1, 60].
      3. All tickets are unique (no duplicate bets).
      4. Pairwise intersection |A_i ∩ A_j| <= 1 for all i < j (packing invariant).
      5. Exact prize exclusivity check: max_{i < j} (6 + |A_i ∩ A_j|) < 8.
      6. Element degree balance across 01..60, pair coverage, and triple coverage.
    """
    n = len(tickets)
    errors: list[str] = []
    invalid_tickets: list[dict[str, Any]] = []
    duplicate_pairs: list[list[int]] = []

    seen_canonical: dict[tuple[int, ...], int] = {}
    canonical_tickets: list[tuple[int, ...]] = []
    all_tickets_valid = True

    if n == 0:
        errors.append("Carteira vazia: informe ao menos 1 aposta.")
        all_tickets_valid = False

    for idx, raw in enumerate(tickets):
        issues: list[str] = []
        if not isinstance(raw, (list, tuple)):
            issues.append("Formato inválido (esperada lista de inteiros).")
        else:
            if len(raw) != TICKET_SIZE:
                issues.append(f"Tamanho inválido: {len(raw)} (esperado {TICKET_SIZE}).")
            non_ints = [x for x in raw if not isinstance(x, int) or isinstance(x, bool)]
            if non_ints:
                issues.append(f"Valores não inteiros encontrados: {non_ints}.")
            else:
                out_of_range = [x for x in raw if x < 1 or x > UNIVERSE_SIZE]
                if out_of_range:
                    issues.append(f"Dezenas fora de 01..{UNIVERSE_SIZE}: {out_of_range}.")
                if len(set(raw)) != len(raw):
                    issues.append("Dezenas duplicadas dentro do mesmo bilhete.")

        if issues:
            all_tickets_valid = False
            invalid_tickets.append({"index": idx, "ticket": raw, "issues": issues})
        else:
            canon = tuple(sorted(raw))
            if canon in seen_canonical:
                duplicate_pairs.append([seen_canonical[canon], idx])
            else:
                seen_canonical[canon] = idx
            canonical_tickets.append(canon)

    if duplicate_pairs:
        errors.append(f"Foram encontrados {len(duplicate_pairs)} bilhetes duplicados.")

    # Compute exact pairwise overlaps using vectorized NumPy matrix multiplication
    overlap_hist = {str(h): 0 for h in range(TICKET_SIZE + 1)}
    violations: list[dict[str, Any]] = []
    max_overlap_found = 0
    total_ticket_pairs = n * (n - 1) // 2

    if n >= 2 and all_tickets_valid:
        mat = np.zeros((n, UNIVERSE_SIZE), dtype=np.int16)
        for i, t in enumerate(canonical_tickets):
            for v in t:
                mat[i, v - 1] = 1
        # Gram matrix: G[i, j] = |A_i ∩ A_j|
        gram = mat @ mat.T
        iu = np.triu_indices(n, k=1)
        overlaps = gram[iu]
        max_overlap_found = int(overlaps.max())

        unique_vals, counts = np.unique(overlaps, return_counts=True)
        for val, cnt in zip(unique_vals.tolist(), counts.tolist()):
            overlap_hist[str(val)] = int(cnt)

        # Collect violating pairs (capped at 100 entries for response size)
        bad_mask = overlaps > MAX_OVERLAP
        bad_count = int(bad_mask.sum())
        if bad_count > 0:
            errors.append(
                f"Violação de empacotamento: {bad_count} par(es) de bilhetes compartilham "
                f"mais de {MAX_OVERLAP} dezena (máximo encontrado: {max_overlap_found})."
            )
            bad_is = iu[0][bad_mask][:100]
            bad_js = iu[1][bad_mask][:100]
            bad_vals = overlaps[bad_mask][:100]
            for i_idx, j_idx, ov in zip(bad_is.tolist(), bad_js.tolist(), bad_vals.tolist()):
                shared = sorted(set(canonical_tickets[i_idx]) & set(canonical_tickets[j_idx]))
                violations.append(
                    {
                        "i": i_idx,
                        "j": j_idx,
                        "overlap": int(ov),
                        "shared": shared,
                    }
                )
    else:
        bad_count = 0

    # Degree distribution & exact pair/triple/quad coverage
    degrees = [0] * UNIVERSE_SIZE
    covered_pairs: set[tuple[int, int]] = set()
    covered_triples: set[tuple[int, int, int]] = set()
    covered_quads: set[tuple[int, int, int, int]] = set()

    for t in canonical_tickets:
        for v in t:
            degrees[v - 1] += 1
        for pair in itertools.combinations(t, 2):
            covered_pairs.add(pair)
        for triple in itertools.combinations(t, 3):
            covered_triples.add(triple)
        for quad in itertools.combinations(t, 4):
            covered_quads.add(quad)

    deg_arr = np.array(degrees, dtype=np.float64)
    mean_deg = float(deg_arr.mean()) if n > 0 else 0.0
    std_deg = float(deg_arr.std(ddof=0)) if n > 0 else 0.0
    cv_deg = (std_deg / mean_deg) if mean_deg > 0 else 0.0
    min_deg = int(deg_arr.min()) if n > 0 else 0
    max_deg = int(deg_arr.max()) if n > 0 else 0
    unused_numbers = [i + 1 for i, d in enumerate(degrees) if d == 0]

    # Formal checks summary
    no_duplicates = len(duplicate_pairs) == 0
    packing_satisfied = all_tickets_valid and no_duplicates and (bad_count == 0)
    worst_case_hit_sum = TICKET_SIZE + max_overlap_found
    exclusivity_guaranteed = packing_satisfied and (worst_case_hit_sum < 2 * PRIZE_MIN_HITS)

    checks = [
        {
            "id": "valid_tickets",
            "label": "Domínio e tamanho dos bilhetes",
            "description": f"Cada aposta contém exatamente {TICKET_SIZE} dezenas distintas entre 01 e {UNIVERSE_SIZE}.",
            "passed": all_tickets_valid,
            "detail": (
                f"{n}/{n} bilhetes válidos."
                if all_tickets_valid
                else f"{len(invalid_tickets)} bilhete(s) inválido(s)."
            ),
        },
        {
            "id": "unique_tickets",
            "label": "Unicidade das apostas",
            "description": "Nenhum bilhete repetido na carteira.",
            "passed": no_duplicates,
            "detail": (
                "Todas as apostas são únicas."
                if no_duplicates
                else f"{len(duplicate_pairs)} par(es) duplicado(s)."
            ),
        },
        {
            "id": "packing_p60_6_2",
            "label": "Invariante de empacotamento P(60, 6, 2)",
            "description": f"|A_i ∩ A_j| ≤ {MAX_OVERLAP} para todos os {total_ticket_pairs:,} pares de bilhetes.".replace(",", "."),
            "passed": packing_satisfied,
            "detail": (
                f"Máxima interseção observada: {max_overlap_found} (0 violações)."
                if packing_satisfied
                else f"Máxima interseção observada: {max_overlap_found} ({bad_count} violações)."
            ),
        },
        {
            "id": "prize_exclusivity",
            "label": "Exclusividade de prêmio",
            "description": "Para qualquer sorteio S, |S ∩ A_i| + |S ∩ A_j| ≤ 6 + max(|A_i ∩ A_j|) < 8.",
            "passed": exclusivity_guaranteed,
            "detail": (
                f"Pior caso = {TICKET_SIZE} + {max_overlap_found} = {worst_case_hit_sum} < 8 (impossível 2 prêmios no mesmo concurso)."
                if exclusivity_guaranteed
                else f"Pior caso = {TICKET_SIZE} + {max_overlap_found} = {worst_case_hit_sum} ≥ 8 (prêmios simultâneos possíveis)."
            ),
        },
        {
            "id": "degree_bound",
            "label": "Cota local de grau (Johnson)",
            "description": f"Em um empacotamento válido, cada dezena aparece no máximo {MAX_ELEMENT_DEGREE} vezes (N ≤ {JOHNSON_BOUND}).",
            "passed": max_deg <= MAX_ELEMENT_DEGREE,
            "detail": f"Grau observado: mín. {min_deg}, máx. {max_deg}, média {mean_deg:.2f}.",
        },
    ]

    theory = compute_theoretical_metrics(n) if n >= 1 else None

    return {
        "valid": packing_satisfied,
        "exclusivity_guaranteed": exclusivity_guaranteed,
        "n": n,
        "total_ticket_pairs": total_ticket_pairs,
        "max_overlap_allowed": MAX_OVERLAP,
        "max_overlap_found": max_overlap_found,
        "violation_count": bad_count,
        "violations_sample": violations,
        "duplicate_pairs": duplicate_pairs[:50],
        "invalid_tickets": invalid_tickets[:50],
        "overlap_histogram": overlap_hist,
        "degrees": {
            "counts": degrees,
            "min": min_deg,
            "max": max_deg,
            "mean": round(mean_deg, 4),
            "std": round(std_deg, 4),
            "cv": round(cv_deg, 4),
            "unused_numbers": unused_numbers,
            "max_allowed": MAX_ELEMENT_DEGREE,
        },
        "coverage": {
            "pairs_covered": len(covered_pairs),
            "total_pairs": TOTAL_PAIRS,
            "pair_coverage_pct": round((len(covered_pairs) / TOTAL_PAIRS) * 100.0, 4),
            "pair_redundancy": (n * 15) - len(covered_pairs),
            "triples_covered": len(covered_triples),
            "total_triples": TOTAL_TRIPLES,
            "triple_coverage_pct": round((len(covered_triples) / TOTAL_TRIPLES) * 100.0, 4),
            "triple_redundancy": (n * 20) - len(covered_triples),
            "quads_covered": len(covered_quads),
            "total_quads": TOTAL_QUADS,
            "quad_coverage_pct": round((len(covered_quads) / TOTAL_QUADS) * 100.0, 4),
            "quad_redundancy": (n * QUADS_PER_TICKET) - len(covered_quads),
        },
        "worst_case_hit_sum": worst_case_hit_sum,
        "checks": checks,
        "errors": errors,
        "theory": theory,
    }
