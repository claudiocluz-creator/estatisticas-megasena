"""FastAPI local server exposing MegaPack 60 API and static web interface."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .auditor import audit_packing
from .backtest import parse_historical_draws, run_historical_backtest
from .constants import DEFAULT_N, JOHNSON_BOUND
from .diadesorte import (
    DS_EXACT_MAX_OV1,
    DS_MAX_UI_N,
    audit_diadesorte,
    backtest_diadesorte,
    compute_diadesorte_theory,
    generate_diadesorte_packing,
    simulate_diadesorte,
)
from .export import build_json_export, tickets_to_csv, tickets_to_txt
from .generator import SingletonGroup, generate_packing, generate_random_portfolio
from .math_core import compute_theoretical_metrics
from .simulator import run_monte_carlo_comparison

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(
    title="MegaPack 60",
    description=(
        "Gerador e laboratório local de empacotamento combinatório P(60, 6, 2) "
        "para a Mega-Sena (|A_i ∩ A_j| <= 1)."
    ),
    version="1.0.0",
)


class SingletonGroupRequest(BaseModel):
    name: str = Field(default="", max_length=60, description="Nome da pessoa/grupo do bolão.")
    numbers: list[int] = Field(..., min_length=1, description="Dezenas (1-60) sugeridas por esta pessoa.")
    mode: Literal["concentrado", "distribuido"] = Field(
        default="distribuido",
        description=(
            "concentrado: todas as dezenas da pessoa compartilham um bilhete-âncora. "
            "distribuido: dezenas da mesma pessoa nunca dividem o mesmo bilhete."
        ),
    )


class GenerateRequest(BaseModel):
    n: int = Field(default=DEFAULT_N, ge=1, le=JOHNSON_BOUND, description="Número de apostas.")
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1, description="Semente opcional.")
    strategy: Literal["balanced", "random_greedy"] = Field(
        default="balanced",
        description="Estratégia construtiva (grau balanceado ou gulosa aleatória).",
    )
    time_budget_s: float = Field(default=12.0, ge=0.5, le=30.0)
    singletons: list[int] | None = Field(
        default=None,
        description="Formato legado: dezenas (1-60) priorizadas no grau máximo.",
    )
    singletons_mode: Literal["concentrado", "distribuido"] = Field(
        default="distribuido",
        description=(
            "concentrado: todas as dezenas compartilham um único bilhete-âncora. "
            "distribuido: as dezenas nunca dividem o mesmo bilhete entre si."
        ),
    )
    singleton_groups: list[SingletonGroupRequest] | None = Field(
        default=None,
        description="Lista de grupos de prioridade (um por pessoa do bolão).",
    )
    soft_priority: bool = Field(
        default=False,
        description=(
            "Modo flexível (soft): quando há mais dezenas sugeridas do que vagas de grau máximo, "
            "mantém todos os jogos concentrados intactos e prioriza as mais votadas em rodízio."
        ),
    )


class AuditRequest(BaseModel):
    tickets: list[list[int]] = Field(..., description="Lista de apostas (cada uma com 6 dezenas 1..60).")


class SimulateRequest(BaseModel):
    tickets: list[list[int]] = Field(..., min_length=1, max_length=JOHNSON_BOUND)
    n_draws: int = Field(default=50_000, ge=100, le=500_000)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    include_clustered: bool = Field(default=True)
    clustered_pool_size: int = Field(default=12, ge=6, le=60)


class ExportRequest(BaseModel):
    tickets: list[list[int]] = Field(..., min_length=1)
    format: Literal["csv", "txt", "json"] = Field(default="csv")
    meta: dict[str, Any] | None = Field(default=None)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "megapack60"}


@app.get("/api/theory")
def get_theory(n: int = DEFAULT_N) -> dict[str, Any]:
    if n < 1 or n > JOHNSON_BOUND:
        raise HTTPException(
            status_code=422,
            detail=f"N deve estar entre 1 e {JOHNSON_BOUND} (cota de Johnson para P(60, 6, 2)).",
        )
    return compute_theoretical_metrics(n)


@app.post("/api/generate")
def api_generate(req: GenerateRequest) -> dict[str, Any]:
    groups = (
        [SingletonGroup(name=g.name.strip(), numbers=g.numbers, mode=g.mode) for g in req.singleton_groups]
        if req.singleton_groups
        else None
    )
    try:
        result = generate_packing(
            n=req.n,
            seed=req.seed,
            strategy=req.strategy,
            time_budget_s=req.time_budget_s,
            singletons=req.singletons,
            singletons_mode=req.singletons_mode,
            singleton_groups=groups,
            soft_priority=req.soft_priority,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    audit = audit_packing(result.tickets)
    return {
        "tickets": result.tickets,
        "meta": {
            "target_n": result.target_n,
            "achieved_n": result.achieved_n,
            "seed": result.seed,
            "strategy": result.strategy,
            "elapsed_ms": result.elapsed_ms,
            "restarts": result.restarts,
            "swaps_accepted": result.swaps_accepted,
            "success": result.success,
            "singletons_placed": result.singletons_placed,
            "singletons_mode": result.singletons_mode,
            "singleton_groups_placed": result.singleton_groups_placed,
            "priority_target_degree": result.priority_target_degree,
            "singleton_owners": result.singleton_owners,
            "priority_demoted": result.priority_demoted,
        },
        "audit": audit,
    }


@app.post("/api/generate-random")
def api_generate_random(n: int = DEFAULT_N, seed: int | None = None) -> dict[str, Any]:
    if n < 1 or n > JOHNSON_BOUND:
        raise HTTPException(status_code=422, detail=f"N deve estar entre 1 e {JOHNSON_BOUND}.")
    tickets = generate_random_portfolio(n=n, seed=seed)
    return {"tickets": tickets, "audit": audit_packing(tickets)}


@app.post("/api/audit")
def api_audit(req: AuditRequest) -> dict[str, Any]:
    return audit_packing(req.tickets)


@app.post("/api/simulate")
def api_simulate(req: SimulateRequest) -> dict[str, Any]:
    audit = audit_packing(req.tickets)
    if not all(c["passed"] for c in audit["checks"] if c["id"] == "valid_tickets"):
        raise HTTPException(
            status_code=422,
            detail="Carteira contém bilhetes inválidos. Corrija-os antes de simular.",
        )
    try:
        return run_monte_carlo_comparison(
            packing_tickets=req.tickets,
            n_draws=req.n_draws,
            seed=req.seed,
            include_clustered=req.include_clustered,
            clustered_pool_size=req.clustered_pool_size,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/backtest")
async def api_backtest(
    file: UploadFile = File(...),
    tickets_json: str = Form(...),
) -> dict[str, Any]:
    import json

    try:
        tickets = json.loads(tickets_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="Lista de bilhetes inválida (JSON).") from exc

    if not isinstance(tickets, list) or not tickets:
        raise HTTPException(status_code=422, detail="Carteira vazia.")

    audit = audit_packing(tickets)
    if not all(c["passed"] for c in audit["checks"] if c["id"] == "valid_tickets"):
        raise HTTPException(status_code=422, detail="Carteira contém bilhetes inválidos.")

    content = await file.read()
    try:
        draws = parse_historical_draws(content, file.filename or "resultados.csv")
        result = run_historical_backtest(tickets, draws)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return result


@app.post("/api/export")
def api_export(req: ExportRequest):
    meta = req.meta or {}
    singletons = meta.get("singletons_placed")
    singletons_mode = meta.get("singletons_mode")
    owners = meta.get("singleton_owners")

    if req.format == "csv":
        content = tickets_to_csv(req.tickets, singletons=singletons, owners=owners)
        return PlainTextResponse(
            content=content,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="megapack60_apostas.csv"'},
        )
    if req.format == "txt":
        content = tickets_to_txt(
            req.tickets,
            singletons=singletons,
            singletons_mode=singletons_mode,
            owners=owners,
        )
        return PlainTextResponse(
            content=content,
            media_type="text/plain; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="megapack60_apostas.txt"'},
        )
    audit = audit_packing(req.tickets)
    payload = build_json_export(req.tickets, audit, meta=req.meta)
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": 'attachment; filename="megapack60_apostas.json"'},
    )


class DSGenerateRequest(BaseModel):
    n: int = Field(default=9, ge=1, le=DS_MAX_UI_N)
    max_overlap: int | None = Field(default=None, ge=0, le=6)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    time_budget_s: float = Field(default=8.0, ge=0.5, le=20.0)


class DSBacktestRequest(BaseModel):
    tickets: list[list[int]] = Field(..., min_length=1, max_length=DS_MAX_UI_N)
    months: list[str] = Field(..., min_length=1, max_length=DS_MAX_UI_N)


class DSSimulateRequest(BaseModel):
    tickets: list[list[int]] = Field(..., min_length=1, max_length=DS_MAX_UI_N)
    n_draws: int = Field(default=50_000, ge=100, le=500_000)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)


@app.get("/api/diadesorte/theory")
def api_ds_theory(n: int = 9) -> dict[str, Any]:
    if n < 1 or n > DS_MAX_UI_N:
        raise HTTPException(status_code=422, detail=f"N deve estar entre 1 e {DS_MAX_UI_N}.")
    return compute_diadesorte_theory(n)


@app.post("/api/diadesorte/generate")
def api_ds_generate(req: DSGenerateRequest) -> dict[str, Any]:
    try:
        res = generate_diadesorte_packing(
            n=req.n,
            max_overlap=req.max_overlap,
            seed=req.seed,
            time_budget_s=req.time_budget_s,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "tickets": res.tickets,
        "months": res.months,
        "meta": {
            "target_n": res.target_n,
            "achieved_n": res.achieved_n,
            "max_overlap_target": res.max_overlap_target,
            "exact_max_ov1": DS_EXACT_MAX_OV1,
            "seed": res.seed,
            "elapsed_ms": res.elapsed_ms,
            "restarts": res.restarts,
            "success": res.success,
        },
        "audit": audit_diadesorte(res.tickets, res.months, max_overlap_allowed=res.max_overlap_target),
    }


@app.post("/api/diadesorte/backtest")
def api_ds_backtest(req: DSBacktestRequest) -> dict[str, Any]:
    try:
        return backtest_diadesorte(req.tickets, req.months)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Arquivo data/diadesorte_historico.csv não encontrado.") from exc


@app.post("/api/diadesorte/simulate")
def api_ds_simulate(req: DSSimulateRequest) -> dict[str, Any]:
    try:
        return simulate_diadesorte(req.tickets, n_draws=req.n_draws, seed=req.seed)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_path = STATIC_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend não encontrado.")
    return FileResponse(str(index_path))
