"""Historical backtest engine for Mega-Sena CSV/XLSX official draw files.

Performs purely descriptive auditing:
  - Total Quadras, Quinas, and Senas across all historical draws.
  - Empirical confirmation of <= 1 winning ticket per draw for P(60, 6, 2).
  - Descriptive chi-square uniformity test with sampling-without-replacement
    correction: chi2_59 = (59 / 54) * sum((O_i - E)^2 / E).
    (Never used for prediction — strictly a diagnostic sanity check.)
"""

from __future__ import annotations

import csv
import io
import math
import re
import unicodedata
from typing import Any

import numpy as np

from .constants import PRIZE_MIN_HITS, TICKET_SIZE, UNIVERSE_SIZE


def _normalize_header(name: Any) -> str:
    """Lowercase, strip accents and punctuation for flexible Caixa column matching."""
    text = str(name or "").strip().lower()
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", text)


def _reg_gamma_q(a: float, x: float) -> float:
    """Upper regularized incomplete gamma function Q(a, x) = P(chi2_{2a} >= 2x)."""
    if x <= 0.0:
        return 1.0
    if x < a + 1.0:
        # Series expansion for P(a, x), then Q = 1 - P
        ap = a
        term = 1.0 / a
        total = term
        for _ in range(300):
            ap += 1.0
            term *= x / ap
            total += term
            if abs(term) < abs(total) * 1e-13:
                break
        p = total * math.exp(-x + a * math.log(x) - math.lgamma(a))
        return max(0.0, min(1.0, 1.0 - p))

    # Lentz continued fraction for Q(a, x)
    tiny = 1e-300
    b = x + 1.0 - a
    c = 1.0 / tiny
    d = 1.0 / b if abs(b) > tiny else 1.0 / tiny
    h = d
    for i in range(1, 300):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-13:
            break
    q = math.exp(-x + a * math.log(x) - math.lgamma(a)) * h
    return max(0.0, min(1.0, q))


def _chi2_upper_pvalue(chi2_stat: float, df: int) -> float:
    """Exact upper-tail p-value for chi-square statistic with `df` degrees of freedom."""
    return _reg_gamma_q(df / 2.0, chi2_stat / 2.0)


def _detect_columns(headers: list[str]) -> tuple[int | None, int | None, list[int]]:
    """Detect (contest_col, date_col, [6 ball columns]) flexibly."""
    norm = [_normalize_header(h) for h in headers]

    contest_col: int | None = None
    date_col: int | None = None
    ball_cols: list[int] = []

    for idx, key in enumerate(norm):
        if contest_col is None and key in ("concurso", "conc", "contest", "numero", "id", "sorteio"):
            contest_col = idx
        elif date_col is None and any(tok in key for tok in ("data", "date")):
            date_col = idx

    # Priority 1: explicit ball/dezena columns 1..6 (e.g. bola1, dezena1, d1, b1, n1, 1adezena)
    ball_patterns = [
        r"^bola0?[1-6]$",
        r"^dezena0?[1-6]$",
        r"^d0?[1-6]$",
        r"^b0?[1-6]$",
        r"^n0?[1-6]$",
        r"^0?[1-6](?:a|o)?dezena$",
        r"^dez0?[1-6]$",
        r"^num0?[1-6]$",
        r"^s0?[1-6]$",
        r"^ball0?[1-6]$",
    ]
    matched: dict[int, int] = {}
    for idx, key in enumerate(norm):
        for pat in ball_patterns:
            if re.match(pat, key):
                m = re.search(r"[1-6]", key)
                if m:
                    pos = int(m.group(0))
                    if pos not in matched:
                        matched[pos] = idx
                break

    if len(matched) == TICKET_SIZE:
        ball_cols = [matched[p] for p in range(1, TICKET_SIZE + 1)]
        return contest_col, date_col, ball_cols

    # Priority 2: fallback — substring match like "1bola", "bolasorteada1", "coluna1"
    candidates = [
        idx
        for idx, key in enumerate(norm)
        if idx != contest_col
        and idx != date_col
        and any(tok in key for tok in ("bola", "dezena", "dez", "ball", "num"))
    ]
    if len(candidates) >= TICKET_SIZE:
        return contest_col, date_col, candidates[:TICKET_SIZE]

    raise ValueError(
        "Não foi possível detectar as 6 colunas de dezenas. "
        "Use cabeçalhos como Bola1..Bola6, D1..D6 ou Dezena1..Dezena6."
    )


def _to_valid_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() else None
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _rows_from_csv(data: bytes) -> list[list[Any]]:
    """Decode CSV with UTF-8/UTF-8-BOM/Latin-1 fallback and delimiter sniffing."""
    text: str | None = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise ValueError("Não foi possível decodificar o arquivo CSV.")

    sample = text[:4096]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        pass

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    return [row for row in reader if any(str(cell).strip() for cell in row)]


def _rows_from_xlsx(data: bytes) -> list[list[Any]]:
    """Read first non-empty worksheet of an official Caixa XLSX file."""
    try:
        import openpyxl
    except ImportError as exc:
        raise RuntimeError(
            "Dependência 'openpyxl' não instalada para leitura de planilhas .xlsx."
        ) from exc

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        ws = wb.active
        if ws is None:
            raise ValueError("Planilha XLSX vazia.")
        return [
            list(row)
            for row in ws.iter_rows(values_only=True)
            if any(cell is not None and str(cell).strip() != "" for cell in row)
        ]
    finally:
        wb.close()


def parse_historical_draws(file_bytes: bytes, filename: str) -> list[dict[str, Any]]:
    """Parse historical Mega-Sena draws from CSV or XLSX bytes."""
    lower = filename.lower()
    if lower.endswith(".xlsx"):
        rows = _rows_from_xlsx(file_bytes)
    elif lower.endswith(".csv") or lower.endswith(".txt"):
        rows = _rows_from_csv(file_bytes)
    else:
        raise ValueError("Formato não suportado. Envie um arquivo .csv ou .xlsx.")

    if len(rows) < 2:
        raise ValueError("Arquivo sem linhas de sorteios suficientes.")

    # Caixa official XLSX sometimes has title rows before the actual header row.
    contest_col: int | None = None
    date_col: int | None = None
    ball_cols: list[int] = []
    header_idx: int | None = None

    for idx in range(min(15, len(rows))):
        try:
            c_col, d_col, b_cols = _detect_columns([str(c or "") for c in rows[idx]])
            contest_col, date_col, ball_cols = c_col, d_col, b_cols
            header_idx = idx
            break
        except ValueError:
            continue

    if header_idx is None:
        raise ValueError(
            "Cabeçalho com 6 colunas de dezenas não encontrado nas primeiras 15 linhas "
            "(esperado: Bola1..Bola6, D1..D6 ou Dezena1..Dezena6)."
        )

    draws: list[dict[str, Any]] = []
    for row_num, row in enumerate(rows[header_idx + 1 :], start=header_idx + 2):
        if len(row) <= max(ball_cols):
            continue
        balls: list[int] = []
        valid_row = True
        for col in ball_cols:
            v = _to_valid_int(row[col])
            if v is None or v < 1 or v > UNIVERSE_SIZE:
                valid_row = False
                break
            balls.append(v)
        if not valid_row or len(set(balls)) != TICKET_SIZE:
            continue

        contest_val = (
            _to_valid_int(row[contest_col]) if contest_col is not None and contest_col < len(row) else None
        )
        date_raw = row[date_col] if date_col is not None and date_col < len(row) else None
        date_str = str(date_raw).split(" ")[0].strip() if date_raw is not None else ""

        draws.append(
            {
                "contest": contest_val if contest_val is not None else (len(draws) + 1),
                "date": date_str,
                "numbers": sorted(balls),
                "source_row": row_num,
            }
        )

    if not draws:
        raise ValueError("Nenhum sorteio válido (6 dezenas distintas de 01 a 60) encontrado no arquivo.")
    return draws


def run_historical_backtest(
    tickets: list[list[int]],
    draws: list[dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate a portfolio against all historical Mega-Sena draws."""
    if not tickets:
        raise ValueError("Carteira vazia.")
    if not draws:
        raise ValueError("Nenhum sorteio histórico informado.")

    n_tickets = len(tickets)
    n_draws = len(draws)

    port_mat = np.zeros((n_tickets, UNIVERSE_SIZE), dtype=np.float32)
    for i, t in enumerate(tickets):
        for v in t:
            port_mat[i, v - 1] = 1.0

    draws_mat = np.zeros((n_draws, UNIVERSE_SIZE), dtype=np.float32)
    for r, d in enumerate(draws):
        for v in d["numbers"]:
            draws_mat[r, v - 1] = 1.0

    # Exact hit matrix: (n_draws, n_tickets)
    hits = np.rint(draws_mat @ port_mat.T).astype(np.int8)

    quadras_per_draw = (hits == 4).sum(axis=1)
    quinas_per_draw = (hits == 5).sum(axis=1)
    senas_per_draw = (hits == 6).sum(axis=1)
    prizes_per_draw = (hits >= PRIZE_MIN_HITS).sum(axis=1)

    max_simultaneous = int(prizes_per_draw.max())
    draws_with_prize = int((prizes_per_draw >= 1).sum())
    draws_multi_prize = int((prizes_per_draw >= 2).sum())

    # Detailed list of winning draws (capped at 200 for UI readability)
    winning_draws: list[dict[str, Any]] = []
    win_indices = np.nonzero(prizes_per_draw >= 1)[0]
    for r_idx in win_indices.tolist()[:200]:
        draw_info = draws[r_idx]
        t_indices = np.nonzero(hits[r_idx] >= PRIZE_MIN_HITS)[0]
        matches = [
            {
                "ticket_index": int(ti) + 1,
                "hits": int(hits[r_idx, ti]),
                "ticket": tickets[int(ti)],
            }
            for ti in t_indices.tolist()
        ]
        winning_draws.append(
            {
                "contest": draw_info["contest"],
                "date": draw_info["date"],
                "numbers": draw_info["numbers"],
                "prize_count": int(prizes_per_draw[r_idx]),
                "matches": matches,
            }
        )

    # Descriptive chi-square uniformity test with sampling-without-replacement correction
    obs_counts = np.rint(draws_mat.sum(axis=0)).astype(np.int64)
    expected = (n_draws * TICKET_SIZE) / UNIVERSE_SIZE
    raw_chi2 = float(((obs_counts - expected) ** 2 / expected).sum())
    correction_factor = (UNIVERSE_SIZE - 1) / (UNIVERSE_SIZE - TICKET_SIZE)  # 59 / 54
    chi2_corrected = raw_chi2 * correction_factor
    df = UNIVERSE_SIZE - 1  # 59
    p_value = _chi2_upper_pvalue(chi2_corrected, df)
    std_single = math.sqrt(n_draws * (TICKET_SIZE / UNIVERSE_SIZE) * (1.0 - TICKET_SIZE / UNIVERSE_SIZE))

    min_idx = int(obs_counts.argmin())
    max_idx = int(obs_counts.argmax())

    return {
        "n_tickets": n_tickets,
        "n_draws": n_draws,
        "first_contest": draws[0]["contest"],
        "last_contest": draws[-1]["contest"],
        "first_date": draws[0]["date"],
        "last_date": draws[-1]["date"],
        "total_quadras": int(quadras_per_draw.sum()),
        "total_quinas": int(quinas_per_draw.sum()),
        "total_senas": int(senas_per_draw.sum()),
        "total_prizes": int(prizes_per_draw.sum()),
        "draws_with_any_prize": draws_with_prize,
        "draws_multi_prize": draws_multi_prize,
        "max_prizes_single_draw": max_simultaneous,
        "empirical_p_any_prize_pct": (draws_with_prize / n_draws) * 100.0,
        "exclusivity_confirmed": draws_multi_prize == 0,
        "winning_draws": winning_draws,
        "winning_draws_truncated": len(win_indices) > 200,
        "chi_square": {
            "df": df,
            "expected_per_number": round(expected, 4),
            "std_per_number": round(std_single, 4),
            "raw_chi2": round(raw_chi2, 4),
            "correction_factor": round(correction_factor, 6),
            "chi2_corrected": round(chi2_corrected, 4),
            "p_value": round(p_value, 6),
            "observed_counts": obs_counts.tolist(),
            "min_number": min_idx + 1,
            "min_count": int(obs_counts[min_idx]),
            "max_number": max_idx + 1,
            "max_count": int(obs_counts[max_idx]),
            "note": (
                "Diagnóstico estritamente descritivo de aderência uniforme "
                "(com correção 59/54 para sorteio sem reposição). Não possui poder preditivo."
            ),
        },
    }
