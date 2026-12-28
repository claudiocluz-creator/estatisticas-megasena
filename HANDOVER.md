# Handover — MegaPack 60

Arquivo de passagem de bastão entre agentes trabalhando neste projeto. Cada sessão deve acrescentar uma entrada ao final (não sobrescrever as anteriores) resumindo o que fez, decisões tomadas e o que falta.

---

## Contexto geral do projeto (pesquisa e decisões anteriores à primeira entrada técnica)

Resumo do raciocínio que levou a este projeto existir, reconstruído a partir da conversa com o usuário (não está no código, mas explica o "porquê"):

1. **Pesquisa inicial**: o usuário estudou estatísticas de números sorteados na Mega-Sena e pediu análise de 3 sites (Exame, NumeroMania, MazuSoft) e 4 vídeos do YouTube sobre "IA para prever a Mega-Sena". Conclusão da pesquisa: nenhuma técnica preditiva (LSTM, GAN, redes neurais sobre histórico) tem qualquer embasamento estatístico real — sorteios são independentes e não carregam causa física que uma IA possa aprender. O único vídeo com conteúdo matematicamente válido foi o que descreve o método de **Stefan Mandel** (comprou a loteria inteira na Virgínia em 1992 e usou condensação combinatória na Romênia nos anos 1960).

2. **O método Mandel tem duas fases**: (a) condensação combinatória / fechamento — cobre um subconjunto pequeno de dezenas (ex: 15) com todas as combinações, garantindo quinas/quadras se o sorteio cair dentro do grupo; (b) cobertura total — comprar literalmente todas as combinações quando o prêmio compensa (inviável hoje na Mega-Sena: custaria R$ 300 milhões pelas 50.063.860 combinações, com travas regulatórias da Caixa e risco de rateio em prêmios grandes).

3. **Decisão central do usuário**: ao invés de um "fechamento" concentrado (poucas dezenas, prêmios multiplicados se acertar), o usuário quis o oposto — **dispersão máxima**: 75 apostas espalhadas pelas 60 dezenas, com a restrição de que **nenhum par de bilhetes compartilhe mais de 1 dezena** (`|Aᵢ ∩ Aⱼ| ≤ 1`). Isso é um **empacotamento combinatório 2-disjunto `P(60, 6, 2)`**. Consequência matemática: é **impossível** dois bilhetes serem premiados (≥4 acertos) no mesmo concurso — portanto nunca há divisão de prêmio entre bilhetes próprios. O teto teórico é 3,2643% de chance de pelo menos 1 prêmio em 75 apostas (1 em 30,63), igual ou levemente melhor que 75 apostas aleatórias, mas com a garantia extra de zero sobreposição de prêmios.

4. **Criação do projeto**: o usuário pediu um prompt estruturado para colar no Google Antigravity, especificando: solver do empacotamento (`core/packing.py`), auditor formal, laboratório Monte Carlo comparando estratégias, backtest histórico contra resultados reais da Caixa, exportação (CSV/TXT/JSON), interface web local (FastAPI + Vanilla JS), e suíte pytest cobrindo todas as invariantes matemáticas.

5. **Execução por outro agente (sessão anterior a este arquivo)**: outro agente, trabalhando na mesma pasta, implementou e travou no pytest: o solver (`generator.py`) atingindo N=75 com grau exato [7,8] por dezena em ~10ms; auditoria formal com cobertura de duplas/triplas/quadras; Monte Carlo vetorizado com fechamento concentrado configurável (12/15/18) e verificação da lei de conservação `P(ganhar) × E[bilhetes|ganhou] = E[prêmios]`; backtest histórico (CSV/XLSX da Caixa, com teste qui-quadrado corrigido); aba de Volantes 6×10 imprimíveis. Rodou também uma varredura de N=75 até N=100, confirmando que o solver fecha instantaneamente até N≈88 e entra na região computacionalmente difícil perto da cota de Johnson (110) a partir de N≈90. Esse trabalho resultou em 32/32 testes passando antes da entrada abaixo.

6. **Coordenação entre dois agentes**: o usuário tinha (e ainda tem) outro agente/extensão trabalhando no mesmo repositório em paralelo. Este arquivo HANDOVER.md nasceu de uma sugestão desse outro agente como forma de sincronizar contexto entre sessões/extensões diferentes que não conseguem ler o chat uma da outra — cada entrada abaixo deve ser lida como o relato de uma sessão para a próxima.

---

## 2026-12-28 — Singleton Constraints (dezenas únicas)

**Contexto:** usuário pediu a possibilidade de marcar certas dezenas (inicialmente 6, 23, 27) que devem aparecer **exatamente uma vez** em toda a carteira gerada, com dois modos configuráveis.

**O que foi implementado:**

1. **`src/megapack/generator.py`**
   - `generate_packing()` ganhou os parâmetros `singletons: list[int] | None` e `singletons_mode: "concentrado" | "distribuido"`.
   - **Modo `concentrado`**: todas as dezenas singleton compartilham um único bilhete.
   - **Modo `distribuido`**: cada dezena singleton recebe seu próprio bilhete dedicado (nunca coexistem no mesmo bilhete).
   - Novo mecanismo de `forced_vertices` e `blocked_mask` em `try_build_ticket`, `try_stinson_swap` e `rebalance_degrees`, para garantir que as dezenas singleton nunca sejam reutilizadas pelo resto do empacotamento e que os bilhetes-singleton nunca sejam removidos/trocados pelo rebalanceamento.
   - `PackingResult` ganhou os campos `singletons_placed` e `singletons_mode`.
   - Validações: número fora de 1–60, modo inválido, >6 singletons em modo concentrado, mais singletons que N.

2. **Bug corrigido (pré-existente, exposto pelos singletons):** em `rebalance_degrees` e na Fase 2 (Stinson hill-climbing) do `generate_packing`, o critério de convergência usava `min/max(state.degrees)` sobre **todos** os 60 números. Como uma dezena singleton tem grau 1 por definição, isso impedia a convergência correta (e, mais grave, a Fase 2 aceitava cegamente o resultado do rebalanceamento sem checar se o alvo de balanceamento [ideal_low, ideal_high] foi atingido, ao contrário da Fase 1). Corrigido para:
     - calcular min/max apenas sobre vértices não-bloqueados (`_free_degree_spread`);
     - `ideal_low`/`ideal_high` agora excluem as marcações dos singletons do cálculo;
     - a Fase 2 agora também faz `continue` (novo restart) se o balanceamento não convergiu, igual à Fase 1.
   - Esse fix beneficia qualquer geração que caia na Fase 2, com ou sem singletons.

3. **`src/megapack/api.py`**: `GenerateRequest` ganhou `singletons` e `singletons_mode`; `/api/generate` repassa para `generate_packing` e inclui `singletons_placed`/`singletons_mode` na resposta (`meta`).

4. **UI (`static/index.html`, `static/app.js`, `static/styles.css`)**: novo campo de texto "Dezenas únicas (singletons)" (ex: `6, 23, 27`) + radio buttons "Distribuído" / "Concentrado" na aba Gerador. Validação client-side (1–60, sem duplicatas, máx. 6 em concentrado). Feedback no resumo de geração mostrando quais singletons foram colocados e em que modo.

5. **Testes**: 13 novos em `tests/test_generator.py` (ambos os modos, múltiplas seeds, validações, preservação do balanceamento [7,8] para as dezenas não-singleton) + 3 em `tests/test_api.py`. Total: **48/48 passando**.

**Performance:** com 3 singletons em modo distribuído, N=75 converge com balanceamento perfeito em 20/20 seeds testadas, entre ~27ms e ~4.8s (orçamento padrão é 12s) — ocasionalmente mais lento que sem singletons porque o espaço de busca fica reduzido, mas sempre correto.

**O que falta / próximos passos possíveis:**
- Nenhum item pendente desta feature. Se quiser, considerar expor `singletons`/`singletons_mode` também no fluxo de exportação (JSON/CSV meta) para rastreabilidade — não foi pedido ainda.

---

## 2026-12-28 — Atualização do Backtest Histórico (3.099 concursos) e tentativa de verificação visual no navegador

**O que foi feito:**

1. **Base histórica atualizada (`data/megasena_historico.csv`):**
   - Baixado histórico completo de `https://loteriascaixa-api.herokuapp.com/api/megasena` (1 a 3.099) e conferido o último concurso diretamente contra a API oficial da Caixa (`https://servicebus2.caixa.gov.br/portaldeloterias/api/megasena`).
   - Último concurso confirmado: **3099 (15/12/2026)** — dezenas `28 - 30 - 33 - 43 - 51 - 57` (próximo sorteio: `01/01/2027`).
   - Zero lacunas internas em `1..3099` (`107.409` bytes, separador `;`, cabeçalhos `Concurso;Data;Bola1..Bola6`).
   - Backtest validado com `parse_historical_draws` + `run_historical_backtest`:
     - `N=75 (seed=42)`: 113 Quadras, 3 Quinas, 0 Senas (116 concursos premiados, `3,7431%`), `max_prizes_single_draw = 1`, `exclusivity_confirmed = True`.
     - Diagnóstico descritivo `chi2_59`: bruto `85,6902`, corrigido (`59/54`) `93,6245`, `p = 0,002754`, média esperada `309,9`, extremos dez. `26` (`250`) e dez. `10` (`365`) — consistente com a auditoria anterior do concurso 3098.
     - `N=75 (seed=42, singletons=[6, 23, 27], distribuido)` via API ao vivo: `200 OK`, `deg6=1, deg23=1, deg27=1`, 101 Quadras, 0 Quinas, 0 Senas, `max_sim=1`.

2. **Testes:** `pytest` rodado localmente — **56/56 passaram** em `5,36 s` (já incluindo `tests/test_export.py` e metadados de singletons adicionados pela outra sessão).

3. **Verificação visual no navegador:** **BLOQUEADA neste ambiente** — o subagente `browser` retornou que o servidor MCP `chrome_devtools` não está disponível/configurado neste ambiente (portanto os 7 itens visuais não foram inspecionados em um browser real). O servidor local `uvicorn` foi deixado rodando em `http://127.0.0.1:8000` para inspeção manual ou nova tentativa após conectar o plugin Chrome DevTools.

**Próximos passos possíveis:**
- Conectar o plugin **Chrome DevTools** e reexecutar a verificação visual automatizada de todas as abas em `http://127.0.0.1:8000`, ou abrir manualmente no navegador e subir `data/megasena_historico.csv` na aba **Backtest Histórico**.

---

## 2026-12-28 — Export com metadata de singletons, badge visual nos Volantes e primeiro commit git

**Contexto:** usuário pediu 3 itens específicos, mantendo visual/navegador para o outro agente: (1) primeiro commit git, (2) incluir singletons no export, (3) badge visual nos Volantes.

**O que foi implementado:**

1. **`src/megapack/export.py`**:
   - `tickets_to_csv(tickets, singletons=None)`: nova coluna opcional `singleton` listando a(s) dezena(s) única(s) presentes em cada bilhete (vazia se nenhuma).
   - `tickets_to_txt(tickets, singletons=None, singletons_mode=None)`: cabeçalho comentado (`# Dezenas únicas (singletons): ...`) quando há singletons, e sufixo `<- singleton NN` nas linhas correspondentes.
   - `build_json_export` já repassava `meta` genérico — sem mudança, mas confirmado que `singletons_placed`/`singletons_mode` passam corretamente quando a API os inclui no `meta`.
   - Sem singletons, os três formatos ficam **byte-a-byte idênticos** ao comportamento anterior (testado).

2. **`src/megapack/api.py`**: `/api/export` agora extrai `singletons_placed`/`singletons_mode` de `req.meta` (que a UI já envia como `state.meta`, vindo da resposta de `/api/generate`) e repassa aos exportadores CSV/TXT.

3. **UI (`static/app.js`, `static/styles.css`)**: aba Volantes agora recebe `meta` em `renderSlipsView(tickets, meta)`. Bilhetes com singleton ganham: badge `★ singleton NN` no cabeçalho do card, classe `.has-singleton` no card (borda destacada cor `--warn`/âmbar) e a célula do número marcado com classe extra `.singleton` (cor diferente das demais marcações). Regras `@media print` dedicadas garantem que o destaque sobreviva em impressão P&B (contorno tracejado em vez de cor).

4. **Testes**: novo `tests/test_export.py` (8 testes unitários do módulo de export) + 1 teste de integração em `tests/test_api.py` cobrindo o fluxo completo `/api/generate` → `/api/export` nos 3 formatos com singletons. Total: **56/56 passando**.

5. **Primeiro commit git**: o repositório não tinha nenhum commit ainda. Revisado `.gitignore` (adicionadas entradas comuns: `.vscode/`, `.idea/`, `*.log`, `.coverage`, `htmlcov/` — nenhuma mudança necessária além disso, nada sensível estava sendo rastreado). Commit único `f9137c5` com todo o estado do projeto nesse ponto (meu trabalho + o do outro agente, incluindo `data/megasena_historico.csv`).

**O que NÃO foi possível fazer (ambiente sem browser):**
- Validação visual real do badge/cores no navegador. Fiz: revisão manual da sintaxe JS, checagem automática de balanceamento de parênteses/chaves/backticks, e confirmação via HTTP (`curl`) de que os elementos HTML/CSS corretos estão presentes no servidor. Mas não vi o resultado renderizado de fato — isso cai para quem tiver acesso a um navegador real (outro agente ou o usuário).

**Próximos passos possíveis:**
- Confirmar visualmente o badge de singleton na aba Volantes (cor âmbar, posição, impressão).
- Considerar expor a coluna `singleton` do CSV também no modo concentrado com múltiplas dezenas por bilhete (já funciona — lista todas separadas por vírgula — mas vale conferir visualmente numa planilha).
