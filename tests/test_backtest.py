"""Tests for historical Mega-Sena CSV/XLSX backtest and corrected chi-square test."""

import io
import math

import openpyxl
import pytest

from megapack.backtest import parse_historical_draws, run_historical_backtest
from megapack.generator import generate_packing


def test_parse_csv_semicolon_flexible_headers():
    csv_text = (
        "Concurso;Data do Sorteio;Bola1;Bola2;Bola3;Bola4;Bola5;Bola6\n"
        "3097;10/12/2026;04;11;23;38;42;59\n"
        "3098;13/12/2026;14;16;25;33;34;35\n"
    )
    draws = parse_historical_draws(csv_text.encode("utf-8"), "resultados.csv")
    assert len(draws) == 2
    assert draws[0]["contest"] == 3097
    assert draws[1]["numbers"] == [14, 16, 25, 33, 34, 35]


def test_parse_xlsx_with_title_row():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Resultados Oficiais Mega-Sena"])
    ws.append(["Concurso", "Data", "D1", "D2", "D3", "D4", "D5", "D6"])
    ws.append([1, "11/03/1996", 4, 5, 30, 33, 41, 52])
    ws.append([2, "18/03/1996", 9, 37, 39, 41, 43, 49])
    buf = io.BytesIO()
    wb.save(buf)

    draws = parse_historical_draws(buf.getvalue(), "mega.xlsx")
    assert len(draws) == 2
    assert draws[0]["numbers"] == [4, 5, 30, 33, 41, 52]


def test_backtest_exact_counts_and_chi2_correction():
    packing = generate_packing(n=75, seed=42).tickets
    # Include exact match of ticket 0 (sena), ticket 1 minus 1 (quina), ticket 2 minus 2 (quadra)
    t0 = packing[0]
    t1 = packing[1]
    t2 = packing[2]
    quina_draw = sorted(t1[:5] + [next(x for x in range(1, 61) if x not in set(t1) and x not in set(t0))])
    quadra_draw = sorted(
        t2[:4] + [x for x in range(1, 61) if all(x not in set(t) for t in packing[:3])][:2]
    )
    draws = [
        {"contest": 100, "date": "01/01/2026", "numbers": t0},
        {"contest": 101, "date": "04/01/2026", "numbers": quina_draw},
        {"contest": 102, "date": "07/01/2026", "numbers": quadra_draw},
    ]

    res = run_historical_backtest(packing, draws)
    assert res["n_draws"] == 3
    assert res["total_senas"] == 1
    assert res["total_quinas"] == 1
    assert res["total_quadras"] >= 1
    assert res["exclusivity_confirmed"] is True
    assert res["max_prizes_single_draw"] <= 1

    chi = res["chi_square"]
    assert chi["df"] == 59
    assert math.isclose(chi["correction_factor"], 59.0 / 54.0, rel_tol=1e-6)
    assert math.isclose(chi["chi2_corrected"], chi["raw_chi2"] * (59.0 / 54.0), abs_tol=1e-3)
    assert 0.0 <= chi["p_value"] <= 1.0


def test_parse_invalid_file_raises():
    with pytest.raises(ValueError):
        parse_historical_draws(b"abc", "dados.pdf")
    with pytest.raises(ValueError):
        parse_historical_draws(b"colA;colB\n1;2\n", "vazio.csv")
