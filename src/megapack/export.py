"""Export helpers for MegaPack 60 portfolios (CSV, JSON, TXT)."""

from __future__ import annotations

import csv
import io
from typing import Any


def tickets_to_csv(tickets: list[list[int]], singletons: list[int] | None = None) -> str:
    """Export tickets as a clean semicolon-free standard CSV with zero-padded dozens.

    When `singletons` is given, an extra trailing column marks which ticket
    carries one of those dedicated single-appearance numbers.
    """
    singleton_set = set(singletons) if singletons else None
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    header = ["bilhete", "d1", "d2", "d3", "d4", "d5", "d6"]
    if singleton_set is not None:
        header.append("singleton")
    writer.writerow(header)
    for idx, ticket in enumerate(tickets, start=1):
        row = [idx] + [f"{d:02d}" for d in ticket]
        if singleton_set is not None:
            hit = sorted(singleton_set & set(ticket))
            row.append(",".join(f"{d:02d}" for d in hit) if hit else "")
        writer.writerow(row)
    return buf.getvalue()


def tickets_to_txt(
    tickets: list[list[int]],
    singletons: list[int] | None = None,
    singletons_mode: str | None = None,
) -> str:
    """Export tickets in readable betting sheet format ('Jogo 01: 02 - 14 - 27 - 35 - 48 - 59').

    When `singletons` is given, a comment header documents them and each
    matching line is suffixed with the singleton number(s) it carries.
    """
    singleton_set = set(singletons) if singletons else None
    lines: list[str] = []
    if singleton_set:
        mode_label = {"concentrado": "concentrado", "distribuido": "distribuído"}.get(
            singletons_mode or "", singletons_mode or ""
        )
        lines.append(f"# Dezenas únicas (singletons): {', '.join(f'{d:02d}' for d in sorted(singleton_set))} (modo: {mode_label})")
        lines.append("#")
    for idx, ticket in enumerate(tickets, start=1):
        line = f"Jogo {idx:02d}: " + " - ".join(f"{d:02d}" for d in ticket)
        if singleton_set:
            hit = sorted(singleton_set & set(ticket))
            if hit:
                line += "  <- singleton " + ",".join(f"{d:02d}" for d in hit)
        lines.append(line)
    return "\n".join(lines) + ("\n" if lines else "")


def build_json_export(
    tickets: list[list[int]],
    audit: dict[str, Any],
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build structured JSON export containing tickets, metadata, and formal audit."""
    return {
        "schema": "megapack60.portfolio.v1",
        "premise": "P(60, 6, 2) combinatorial packing — |A_i ∩ A_j| <= 1",
        "metadata": meta or {},
        "tickets": tickets,
        "audit": audit,
    }
