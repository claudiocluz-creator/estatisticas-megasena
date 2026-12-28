# MegaPack 60

Aplicação local de estudo estatístico e geração de apostas da Mega-Sena baseada exclusivamente em **empacotamento combinatório $P(60, 6, 2)$** (dispersão máxima), sem heurísticas preditivas ou filtros anti-rateio.

## Premissa Matemática

- Universo: $V = \{1, \dots, 60\}$, bilhetes de tamanho $k = 6$, total de $\binom{60}{6} = 50.063.860$ combinações.
- Restrição de empacotamento: $|A_i \cap A_j| \le 1$ para todo $i \neq j$.
- **Exclusividade garantida:** para qualquer sorteio $S$, $|S \cap A_i| + |S \cap A_j| \le 6 + 1 = 7 < 8$, portanto é impossível dois bilhetes serem premiados ($\ge 4$ acertos) no mesmo concurso.
- **Teto teórico ($N = 75$):** $P(\ge 1\text{ prêmio}) = 75 \times \frac{21.790}{50.063.860} \approx 3{,}2643\%$ (1 em 30,63).
- **Cota superior de Johnson:** $r_{\max} = \lfloor 59/5 \rfloor = 11$ aparições por dezena, logo $D(2, 6, 60) \le 110$.

## Estrutura do Projeto

```text
├── pyproject.toml
├── requirements.txt
├── src/megapack/
│   ├── constants.py     # Constantes combinatórias exatas e cotas de Johnson
│   ├── math_core.py     # Probabilidades exatas e garantias teóricas
│   ├── generator.py     # Resolvedor P(60,6,2) com bitmasks + busca local de trocas
│   ├── auditor.py       # Auditoria formal matricial (G = M · Mᵀ), duplas/triplas/quadras e grau
│   ├── simulator.py     # Laboratório Monte Carlo vetorizado em NumPy (lei de conservação + pool 12/15/18)
│   ├── backtest.py      # Backtest histórico CSV/XLSX (Loterias Caixa) + qui-quadrado corrigido (59/54)
│   ├── export.py        # Exportadores CSV, TXT (Jogo 01: ...) e JSON
│   ├── api.py           # API FastAPI e servidor de arquivos estáticos
│   └── static/          # Interface web HTML5/CSS3/Vanilla JS (tema escuro/claro)
└── tests/               # Suíte pytest cobrindo todas as invariantes matemáticas
```

## Como Executar

```powershell
# Ative o ambiente virtual (ou crie com: python -m venv .venv)
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# Iniciar o servidor local
.\.venv\Scripts\python.exe -m uvicorn megapack.api:app --app-dir src --reload
```

Abra [http://127.0.0.1:8000](http://127.0.0.1:8000) no navegador.

## Testes

```powershell
.\.venv\Scripts\pytest.exe
```

## Endpoints da API

- `GET /api/health` — status do serviço.
- `GET /api/theory?n=75` — métricas teóricas exatas para $N$ apostas.
- `POST /api/generate` — gera uma carteira $P(60,6,2)$ e retorna a auditoria completa.
- `POST /api/generate-random?n=75` — gera carteira aleatória de contraste para auditoria.
- `POST /api/audit` — audita formalmente qualquer carteira enviada.
- `POST /api/simulate` — executa simulação Monte Carlo comparativa vetorizada (`clustered_pool_size`: 12, 15, 18).
- `POST /api/backtest` — upload multipart de `.csv`/`.xlsx` oficial para conferência histórica e χ²₅₉ descritivo.
- `POST /api/export` — exporta apostas em CSV, TXT ou JSON.
