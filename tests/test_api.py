"""Integration tests for FastAPI endpoints and static frontend serving."""

from fastapi.testclient import TestClient

from megapack.api import app

client = TestClient(app)


def test_health_and_frontend():
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    home = client.get("/")
    assert home.status_code == 200
    assert "MegaPack 60" in home.text


def test_theory_endpoint():
    r = client.get("/api/theory?n=75")
    assert r.status_code == 200
    data = r.json()
    assert data["johnson_bound"] == 110
    assert data["total_combinations"] == 50_063_860

    bad = client.get("/api/theory?n=111")
    assert bad.status_code == 422


def test_generate_audit_simulate_export_flow():
    gen = client.post("/api/generate", json={"n": 75, "seed": 42, "strategy": "balanced"})
    assert gen.status_code == 200
    payload = gen.json()
    assert payload["meta"]["achieved_n"] == 75
    assert payload["audit"]["valid"] is True
    assert payload["audit"]["exclusivity_guaranteed"] is True
    tickets = payload["tickets"]

    aud = client.post("/api/audit", json={"tickets": tickets})
    assert aud.status_code == 200
    assert aud.json()["valid"] is True

    sim = client.post("/api/simulate", json={"tickets": tickets, "n_draws": 2000, "seed": 7})
    assert sim.status_code == 200
    sim_data = sim.json()
    assert sim_data["portfolios"]["packing"]["draws_multi_prize"] == 0

    csv_exp = client.post("/api/export", json={"tickets": tickets, "format": "csv"})
    assert csv_exp.status_code == 200
    assert csv_exp.text.startswith("bilhete,d1,d2,d3,d4,d5,d6\n")

    txt_exp = client.post("/api/export", json={"tickets": tickets, "format": "txt"})
    assert txt_exp.status_code == 200
    txt_lines = txt_exp.text.strip().splitlines()
    assert len(txt_lines) == 75
    assert txt_lines[0].startswith("Jogo 01: ")

    json_exp = client.post("/api/export", json={"tickets": tickets, "format": "json"})
    assert json_exp.status_code == 200
    assert json_exp.json()["schema"] == "megapack60.portfolio.v1"


def test_backtest_endpoint():
    import json

    gen = client.post("/api/generate", json={"n": 75, "seed": 42, "strategy": "balanced"})
    tickets = gen.json()["tickets"]
    csv_bytes = (
        "Concurso;Data;Bola1;Bola2;Bola3;Bola4;Bola5;Bola6\n"
        + f"1;01/01/2026;{';'.join(str(x) for x in tickets[0])}\n"
        + "2;04/01/2026;1;2;3;4;5;6\n"
    ).encode("utf-8")

    r = client.post(
        "/api/backtest",
        files={"file": ("mega.csv", csv_bytes, "text/csv")},
        data={"tickets_json": json.dumps(tickets)},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["n_draws"] == 2
    assert body["total_senas"] == 1
    assert body["exclusivity_confirmed"] is True


def test_generate_rejects_above_johnson_bound():
    r = client.post("/api/generate", json={"n": 111})
    assert r.status_code == 422


def test_generate_with_singletons_distribuido():
    r = client.post(
        "/api/generate",
        json={"n": 75, "seed": 42, "singletons": [6, 23, 27], "singletons_mode": "distribuido"},
    )
    assert r.status_code == 200
    payload = r.json()
    assert payload["meta"]["success"] is True
    assert payload["meta"]["singletons_placed"] == [6, 23, 27]
    assert payload["meta"]["singletons_mode"] == "distribuido"
    assert payload["meta"]["priority_target_degree"] == 8
    assert payload["audit"]["valid"] is True

    counts = {s: 0 for s in (6, 23, 27)}
    for t in payload["tickets"]:
        for s in counts:
            if s in t:
                counts[s] += 1
        assert sum(1 for s in counts if s in t) <= 1
    assert all(c == 8 for c in counts.values())


def test_generate_with_singletons_concentrado():
    r = client.post(
        "/api/generate",
        json={"n": 75, "seed": 42, "singletons": [6, 23, 27], "singletons_mode": "concentrado"},
    )
    assert r.status_code == 200
    payload = r.json()
    assert payload["meta"]["singletons_mode"] == "concentrado"
    assert payload["meta"]["priority_target_degree"] == 8
    assert any(all(s in t for s in (6, 23, 27)) for t in payload["tickets"])


def test_generate_rejects_invalid_singleton_number():
    r = client.post("/api/generate", json={"n": 75, "singletons": [0, 61]})
    assert r.status_code == 422


def test_export_includes_singleton_metadata():
    gen = client.post(
        "/api/generate",
        json={
            "n": 75,
            "seed": 42,
            "singleton_groups": [
                {"name": "Alice", "numbers": [1, 9, 25, 42], "mode": "concentrado"},
                {"name": "Esau", "numbers": [10, 35, 42], "mode": "distribuido"},
            ],
        },
    )
    assert gen.status_code == 200
    payload = gen.json()
    tickets = payload["tickets"]
    meta = payload["meta"]
    assert meta["singleton_owners"]["42"] == ["Alice", "Esau"]
    assert meta["priority_target_degree"] == 8

    csv_exp = client.post("/api/export", json={"tickets": tickets, "format": "csv", "meta": meta})
    assert csv_exp.status_code == 200
    assert csv_exp.text.splitlines()[0] == "bilhete,d1,d2,d3,d4,d5,d6,singleton"
    assert "42 (Alice+Esau)" in csv_exp.text

    txt_exp = client.post("/api/export", json={"tickets": tickets, "format": "txt", "meta": meta})
    assert txt_exp.status_code == 200
    assert "Dezenas priorizadas" in txt_exp.text
    assert "42 (Alice+Esau)" in txt_exp.text

    json_exp = client.post("/api/export", json={"tickets": tickets, "format": "json", "meta": meta})
    assert json_exp.status_code == 200
    assert json_exp.json()["metadata"]["singleton_owners"]["42"] == ["Alice", "Esau"]


def test_simulate_rejects_invalid_tickets():
    r = client.post("/api/simulate", json={"tickets": [[1, 2, 3, 4, 5, 99]], "n_draws": 500})
    assert r.status_code == 422
