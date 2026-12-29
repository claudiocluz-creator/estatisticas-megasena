"""Export helpers for MegaPack 60 portfolios (CSV, JSON, TXT)."""

from __future__ import annotations

import csv
import io
from typing import Any


def _normalize_owners(owners: dict[int | str, list[str]] | None) -> dict[int, list[str]] | None:
    """Normalize owner keys to int (JSON round-trips dict keys as strings)."""
    if not owners:
        return None
    normalized: dict[int, list[str]] = {}
    for k, names in owners.items():
        try:
            num = int(k)
        except (TypeError, ValueError):
            continue
        clean = [str(n).strip() for n in names if str(n).strip()]
        if clean:
            normalized[num] = clean
    return normalized or None


def _format_num_with_owners(num: int, owners: dict[int, list[str]] | None) -> str:
    if owners and num in owners:
        return f"{num:02d} ({'+'.join(owners[num])})"
    return f"{num:02d}"


def tickets_to_csv(
    tickets: list[list[int]],
    singletons: list[int] | None = None,
    owners: dict[int | str, list[str]] | None = None,
) -> str:
    """Export tickets as a clean semicolon-free standard CSV with zero-padded dozens.

    When `singletons` is given, an extra trailing column marks which ticket
    carries those prioritized numbers. When `owners` is also provided, each
    number is annotated with the name(s) of who suggested it.
    """
    owner_map = _normalize_owners(owners)
    singleton_set = set(singletons) if singletons else (set(owner_map.keys()) if owner_map else None)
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
            if hit:
                if owner_map:
                    row.append("; ".join(_format_num_with_owners(d, owner_map) for d in hit))
                else:
                    row.append(",".join(f"{d:02d}" for d in hit))
            else:
                row.append("")
        writer.writerow(row)
    return buf.getvalue()


def tickets_to_txt(
    tickets: list[list[int]],
    singletons: list[int] | None = None,
    singletons_mode: str | None = None,
    owners: dict[int | str, list[str]] | None = None,
) -> str:
    """Export tickets in readable betting sheet format ('Jogo 01: 02 - 14 - 27 - 35 - 48 - 59').

    When `singletons` (or `owners`) is given, a comment header documents them
    and each matching line is suffixed with the prioritized number(s) (and
    owner names when available).
    """
    owner_map = _normalize_owners(owners)
    singleton_set = set(singletons) if singletons else (set(owner_map.keys()) if owner_map else None)
    lines: list[str] = []
    if singleton_set:
        sorted_nums = sorted(singleton_set)
        if owner_map:
            items = ", ".join(_format_num_with_owners(d, owner_map) for d in sorted_nums)
            lines.append(f"# Dezenas priorizadas (bolão): {items}")
        else:
            mode_label = {"concentrado": "concentrado", "distribuido": "distribuído"}.get(
                singletons_mode or "", singletons_mode or ""
            )
            suffix = f" (modo: {mode_label})" if mode_label else ""
            lines.append(f"# Dezenas únicas (singletons): {', '.join(f'{d:02d}' for d in sorted_nums)}{suffix}")
        lines.append("#")
    for idx, ticket in enumerate(tickets, start=1):
        line = f"Jogo {idx:02d}: " + " - ".join(f"{d:02d}" for d in ticket)
        if singleton_set:
            hit = sorted(singleton_set & set(ticket))
            if hit:
                if owner_map:
                    line += "  <- " + ", ".join(_format_num_with_owners(d, owner_map) for d in hit)
                else:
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
