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

---

## 2026-12-28 (continuação) — Pivô para "grupos de prioridade" multi-pessoa (EM ANDAMENTO, com bug conhecido)

**Contexto:** o projeto virou um bolão de 15 pessoas. Em vez de "singleton = aparece 1x" (inviável para N=75 com muitas dezenas — provei matematicamente que o teto era ~11-18 dezenas), o usuário propôs uma ideia melhor: cada dezena sugerida por alguém é **garantida no grau máximo** (`ideal_high`, ex: 8 de 75 apostas) em vez de cair aleatoriamente no grupo de grau baixo (7). Isso escala até ~30 dezenas priorizadas em N=75 (qualquer uma das 30 "vagas" de grau 8), bem mais folgado que o modelo antigo.

Dois modos continuam disponíveis por pessoa/grupo (usuário disse gostar mais do concentrado, mas quer as duas opções):
- **distribuído**: dezenas da MESMA pessoa nunca dividem um bilhete entre si (mas podem dividir com dezena de outra pessoa).
- **concentrado**: todas as dezenas da pessoa forçadas em 1 bilhete único (compartilhado); as outras ~7 aparições de cada dezena ficam livres.

Dataset real usado para testar (`scripts/debug_priority_groups.py`):
- Alice (concentrado): 01, 09, 25, 42
- Soso (distribuído): 04, 08, 21, 23, 49, 53
- Isabelle (concentrado): 06, 19, 27, 56
- Esaú (distribuído): 37, 21, 54, 42, 35, 10
- Números compartilhados: **21** (Soso+Esaú, mesmo modo) e **42** (Alice concentrado + Esaú distribuído — modos cruzados). Usuário confirmou: "compartilhar o bilhete" — um único bilhete satisfaz as duas pessoas ao mesmo tempo, sem duplicar dados, só a exibição mostra os dois nomes.

**`src/megapack/generator.py` foi totalmente reescrito** (commit atual):
- Removida a lógica antiga de "bloquear" dezenas singleton do resto da geração (não existe mais `blocked_mask` para isso).
- `_seed_forbidden_pairs`: pré-popula `state.adj` com os pares proibidos (mesma pessoa, modo distribuído) ANTES de qualquer bilhete ser construído — sem criar bilhete nem incrementar grau. Isso reaproveita toda a infraestrutura de checagem de adjacência já existente (`try_build_ticket`, `try_stinson_swap`) sem precisar modificá-la.
- `_seed_concentrado_tickets`: força 1 bilhete por grupo concentrado (mesclado via Union-Find quando duas pessoas concentrado compartilham uma dezena).
- `_promote_priority_degrees`: depois da construção normal + rebalanceamento, troca bilhetes para empurrar toda dezena priorizada ao grau `ideal_high`.
- **Bug corrigido nesta sessão:** o bilhete "âncora" concentrado podia ser removido pelo Stinson hill-climbing ou pelo rebalanceador de grau (ambos não sabiam que aquele bilhete era protegido). Corrigido com um novo parâmetro `protected_masks` (conjunto de máscaras de bilhetes, não índices — já que índices mudam a cada remoção) passado para `try_stinson_swap` e `rebalance_degrees`, calculado logo após a semeadura e nunca mais tocado.
- Removida a antiga checagem de "não pode misturar modos na mesma dezena" (era desnecessária no modelo novo — uma dezena compartilhada entre um grupo concentrado e um distribuído funciona naturalmente, já que a adjacência pré-semeada do distribuído já impede os pares proibidos mesmo dentro do bilhete âncora concentrado).

**BUG AINDA NÃO RESOLVIDO (reproduzível, ver `scripts/debug_priority_groups.py`):**
Rodando com o dataset real acima em N=75 seed=42, o resultado final (`success=True`, todos os 75 bilhetes, zero violação de `|Aᵢ∩Aⱼ|≤1`) ainda mostra:
1. A dezena **42** (compartilhada Alice/Esaú) aparece em pelo menos 1 bilhete junto com outra dezena do Esaú (35 ou 10) — violação da regra "distribuído nunca coexiste com a mesma pessoa". O bilhete-âncora da Alice está correto; o problema é numa das OUTRAS ~7 aparições soltas do 42.
2. Algumas dezenas priorizadas (ex: 10, 19, 21, 54) ficam presas em grau 7 em vez de 8 — a promoção não converge 100% dentro do orçamento de tempo/restarts.
3. Performance ruim: ~20 segundos e ~23 reinícios para esse caso (vs. ~10ms sem grupos) — sintoma de que o solver está "brigando" bastante, provavelmente por causa do mesmo bug.

Hipóteses já **descartadas** (não é aqui o bug): direção dos bits em `_seed_forbidden_pairs`, propagação do `avail` na DFS de `try_build_ticket`, checagem de compatibilidade em `_promote_priority_degrees`, limpeza de bits em `remove_at` (só limpa bits do próprio bilhete removido, nunca toca bits pré-semeados fantasmas).

**Suspeita mais forte, ainda não confirmada:** o branch de "conflito único" do `try_stinson_swap` (a parte que localiza um `f` que conflita com exatamente 1 bilhete real via `pair_owner`) — pares pré-semeados (fantasmas, sem bilhete de verdade) ficam com `pair_owner == -1`, o mesmo valor-sentinela usado para "nenhum conflito ainda". Minha análise até agora sugere que esse caso é descartado corretamente (`conflict_ticket != -1` dá falso), mas pode haver uma combinação de 2+ conflitos (um fantasma + um real) em alguma ordem que escapa da checagem — **vale instrumentar com prints/asserts logo após cada fase (seed, phase 1, phase 2, rebalance, promoção) rodando `scripts/debug_priority_groups.py`** para achar exatamente em qual fase a violação aparece pela primeira vez.

**O que NÃO foi tocado ainda** (pendente, só depois do bug acima resolvido):
- `src/megapack/api.py`: ainda só aceita o modelo legado flat (`singletons`/`singletons_mode`); falta o campo `singleton_groups` (lista de `{name, numbers, mode}`) no `GenerateRequest` e repasse para `generate_packing`.
- `src/megapack/export.py`: falta parâmetro `owners` (nome das pessoas) no CSV/TXT — o usuário pediu explicitamente para mostrar o nome de quem sugeriu cada dezena.
- `src/megapack/static/{index.html,app.js,styles.css}`: UI ainda tem o campo único antigo (uma lista de números + 1 modo); precisa virar uma lista dinâmica de "pessoas" (nome + números + modo por pessoa), com os bilhetes-âncora concentrado destacados e os nomes aparecendo nos volantes.
- `tests/test_generator.py` e `tests/test_api.py`: os testes antigos de singleton (`test_singletons_distribuido`, etc.) vão falhar com a semântica nova (esperam grau 1, não grau 8) — precisam ser reescritos.
- Nenhum commit de teste novo foi feito ainda; os testes antigos no repo **ainda refletem o modelo velho** e vão quebrar contra o `generator.py` atual — rodar `pytest` vai mostrar isso.

**Para continuar nesta outra máquina:** puxar o repo, rodar `python scripts/debug_priority_groups.py` para reproduzir o bug imediatamente, instrumentar como sugerido acima, corrigir, só então seguir para api.py/export.py/UI/testes conforme a lista "não tocado ainda".

---

## 2026-12-28 (resolução) — Correção do bug de grupos de prioridade + API, export, UI e testes atualizados

**O que foi corrigido e implementado:**

1. **Causa raiz do bug no solver (`src/megapack/generator.py`):**
   - Em `try_stinson_swap`, o valor-sentinela `-1` era reutilizado tanto para "nenhum conflito ainda" quanto para "aresta pré-semeada fantasma (par proibido de `distribuido`, sem bilhete dono)". Se o primeiro conflito de `f` fosse um par proibido e o segundo fosse um bilhete real, `conflict_ticket == -1` continuava verdadeiro e a aresta fantasma era silenciosamente ignorada — gerando violações como `42` junto com `35`/`10` (Esaú). Corrigido usando `conflict_ticket: int | None = None` e abortando imediatamente (`ok = False; break`) quando `t_idx == -1`.
   - `_promote_priority_degrees` não respeitava `protected_masks` (podia remover um bilhete-âncora concentrado). Corrigido e reestruturado em duas fases (trocas diretas 1-para-1 determinísticas + reconstrução pontual de bilhete mantendo `[ideal_low, ideal_high]`).
   - `rebalance_degrees` passou a otimizar um custo alvo ponderado para `priority_set` (`ideal_high` para dezenas priorizadas, `[ideal_low, ideal_high]` para as demais) e a repassar `priority_mask`/`priority_target` para `try_build_ticket` (também na Fase 1).
   - `generate_packing` agora prioriza `(under_cnt, spread)` ao guardar `best_tickets` e recalcula `ok_balance` após a promoção.
   - Resultado no dataset real (`Alice/Soso/Isabelle/Esaú`, `N=75`, `seed=42`): caiu de **~21,5 s com violações** para **~386 ms / 2 reinícios**, `18/18` dezenas priorizadas em grau `8`, demais em `[7, 8]`, `0` violações de interseção, `0` violações de `distribuido`, ambos os bilhetes-âncora concentrado preservados.

2. **Export (`src/megapack/export.py`):**
   - `tickets_to_csv` e `tickets_to_txt` ganharam suporte a `owners` (normalizando chaves `str`/`int` após round-trip JSON). Quando `owners` está presente, anota cada dezena com os nomes dos donos (ex: `42 (Alice+Esau)`). Sem `owners`, mantém o formato legado idêntico.

3. **API (`src/megapack/api.py`):**
   - Adicionado `SingletonGroupRequest` e campo `singleton_groups` em `GenerateRequest` (mantendo `singletons`/`singletons_mode` legados).
   - `/api/generate` repassa `singleton_groups` e expõe `singleton_groups_placed`, `priority_target_degree` e `singleton_owners` em `meta`.
   - `/api/export` extrai `singleton_owners` de `meta` e repassa para os exportadores CSV/TXT.

4. **UI (`src/megapack/static/{index.html,app.js,styles.css}`):**
   - Aba Gerador: substituído o campo único legado pela seção dinâmica **Grupos de prioridade (bolão)** (`+ Adicionar pessoa`, nome, dezenas, modo `Distribuído`/`Concentrado`, remover).
   - Resumo de geração mostra quantidade de grupos/dezenas e grau alvo.
   - Aba Volantes 6×10: badges e tooltips exibem nomes dos donos e destacam bilhetes-âncora concentrado (`★ âncora Alice`).

5. **Testes (`tests/test_generator.py`, `tests/test_export.py`, `tests/test_api.py`):**
   - Atualizados para a semântica nova (grau `ideal_high` = 8 em `N=75`).
   - Adicionados testes para o dataset multi-pessoa com compartilhamento cruzado (`21` e `42`), limite de vagas de grau alto (>30 em `N=75`), export com `owners` (incluindo chaves string) e integração `/api/generate` → `/api/export`.

**Verificações executadas neste ambiente:**
- `py_compile` nos 6 arquivos Python alterados: OK.
- `node --check src/megapack/static/app.js`: OK.
- Script inline de verificação (legado distribuído/concentrado, multi-pessoa `seed=42`, export com `owners`): OK.
- **Não executados aqui (dependências ausentes):** `pytest` não está instalado no Python global desta máquina e não há `.venv` no workspace; verificação visual no navegador real depende de abrir `http://127.0.0.1:8000` (ou conectar o plugin Chrome DevTools).

**Atualização (`.venv`, `pytest` e verificação visual no Chrome):**
- Criado `.venv` local e instalado `requirements.txt`.
- **`pytest -v`: 60/60 passaram** em `2,74 s` (1 warning de deprecação do `starlette.testclient` com `httpx`).
- **Inspeção visual real no Chrome (`http://127.0.0.1:8000`):**
  - Carga inicial (`75` bilhetes, KPIs corretos, sem erros JS).
  - Adicionados grupos dinâmicos (`Alice`: `01, 09, 25, 42` concentrado; `Esau`: `37, 21, 54, 42, 35, 10` distribuído), `seed=42`: `77,9 ms`, `1` restart, `53` trocas, `2 grupo(s) de prioridade / 9 dez. (grau alvo 8)`.
  - Aba **Volantes 6×10**: âncora da Alice (`★ âncora Alice`) e dezena compartilhada (`★ 42(Alice+Esau)`) com borda e células âmbar corretas sem quebrar layout.
  - Demais abas (`Auditoria Formal`, `Laboratório Monte Carlo`, `Backtest Histórico`, `Base Matemática`) e alternância tema Claro/Escuro validadas visualmente.
  - Ajustes finos aplicados após a inspeção: adicionado favicon SVG inline (elimina 404 de `/favicon.ico`), espaçamento superior/divisor em `#simMetaInfo` na aba Monte Carlo, e `id`/`name`/`aria-label` nos campos dinâmicos dos grupos de prioridade.

---

## 2026-12-29 — DiaPack 31: Estudo completo e gerador do Dia de Sorte (`D(2, 7, 31) = 9`)

**O que foi implementado:**

1. **Base histórica oficial (`data/diadesorte_historico.csv`):**
   - **1.383 concursos completos** (`1` em `19/05/2018` → `1383` em `28/12/2026`), zero lacunas internas, conferido contra a API oficial da Caixa.
   - Diagnóstico descritivo: `chi2_30` das dezenas com correção `30/24 = 1,25` = **`34,11`** (`p = 0,2764`); `chi2_11` dos 12 Meses da Sorte = **`11,18`** (`p = 0,4285`). Totalmente compatível com sorteio uniforme.

2. **Prova matemática + solver (`src/megapack/diadesorte.py`):**
   - Cota de variância $\sum d_v(d_v - 1) \le N(N-1)$ prova que para `N = 10` o mínimo é `94 > 90` (**impossível** com `|Aᵢ ∩ Aⱼ| ≤ 1`). Logo **$D(2, 7, 31) \le 9$** (muito mais apertado que a cota ingênua de Johnson `22`).
   - Simulated Annealing encontrou **`N = 9` exato** (`|Aᵢ ∩ Aⱼ| ≤ 1`), provando o ótimo global **`D(2, 7, 31) = 9`**.
   - Para `N ≥ 10` (ex.: `N = 12` cobrindo os 12 Meses da Sorte), usa automaticamente `|Aᵢ ∩ Aⱼ| ≤ 2` (`P(31, 7, 3)`).
   - Cálculo exato de colisões de Quadras (`4+4 = 8`): `400 / 2.629.575` (`0,0152%`) por par com `|∩| = 1`, zero colisões `5+4`.
   - Resultados empíricos (50.000 sorteios MC + 1.383 concursos reais):
     - **`N = 9` (`|∩| ≤ 1`, R$ 22,50/conc.):** MC **`25,65%`** (`1 em 3,90`) vs **`22,48%`** aleatória (**+14,1% relativo**); colisões caem de `1.671` para `251`. Backtest: `342` quadras, `31` quinas, `1.055` meses.
     - **`N = 12` (`|∩| ≤ 2`, R$ 30,00/conc.):** MC **`32,14%`** (`1 em 3,11`) vs **`29,17%`** aleatória (**+10,2% relativo**); `1.383 / 1.383` meses acertados (`100%`). Backtest: `427` quadras, `35` quinas.

3. **API (`src/megapack/api.py`):** novos endpoints `/api/diadesorte/{theory,generate,backtest,simulate}`.
4. **UI (`src/megapack/static/{index.html,app.js}`):** nova aba **Dia de Sorte** integrada ao tema escuro/claro (gerador, KPIs com limites de Bonferroni e Meses da Sorte, backtest nos 1.383 concursos e Monte Carlo 50k).
5. **Testes (`tests/test_diadesorte.py`):** 5 novos testes cobrindo cota de variância, ótimo exato `N = 9`, cobertura de 12 meses em `N = 12`, rejeição de `N = 10` com `max_overlap = 1`, backtest e simulação.

**Verificação:**
- **`pytest`:** **68/68 passaram** em `17,19 s` (1 warning de deprecação do `starlette.testclient`).
- Smoke test `uvicorn`: `ds_exact_max=9`, `tab_present=True`.

---

## 2026-12-30 — Resumo do dia: Dia de Sorte (conc. 1384), Extensão Chrome, LotoPack 25 e comparativo Lotofácil vs Lotomania

**Commits já enviados antes desta entrada:**
- `7b8fa2d` — Extensão Chrome Manifest V3 (`chrome_extension/`), histórico oficial da Lotofácil (`data/lotofacil_historico.csv`, `1..3866`), `jogos_gerados/2026-12-30_lotofacil_100_dispersos.{csv,txt}` e atualização de `data/diadesorte_historico.csv` com o concurso `1384`.
- `042a27d` — Módulo permanente `src/megapack/lotofacil.py` e `tests/test_lotofacil.py` (`77/77` testes passando).

**Decisões e achados importantes (base oficial Caixa em 30/12/2026):**

1. **Dia de Sorte pausado:**
   - O concurso `1384` (`29/12/2026`: `08 - 09 - 11 - 25 - 27 - 29 - 30`, Mês: `Agosto`) **não acumulou** (`1` ganhador levou `R$ 2.807.926,57`).
   - Próximo concurso (`1385`, `30/12/2026`): estimativa caiu para **`R$ 100.000,00`** (`EV` principal `R$ 0,015/R$ 1`). Recomenda-se pausar até voltar a acumular (`R$ 1,5–2,5 mi+`).
   - Conferência do `enfase30` (`cb1bf0f`): usou `{06, 08, 11, 20, 24, 27, 29}` (posições `4º–10º` do ranking geral `1..1383`), pulando o top 3 real `{10(345), 07(339), 04(335)}`.

2. **Lotofácil — `100` jogos dispersos prontos (`R$ 350,00`):**
   - Arquivo `jogos_gerados/2026-12-30_lotofacil_100_dispersos.{csv,txt}` tem **grau exato `60/60`** em todas as 25 dezenas e `max_overlap = 11` (apenas `173` pares em `11`; mais apertado que a saída padrão de `lotofacil.py` com `seed=42`, que ficou em grau `53–67` e `495` pares em `11`).
   - Ambos os algoritmos convergiram independentemente para `max_overlap = 11`.

3. **Comparativo pendente de decisão (próxima máquina): Lotofácil `R$ 300` vs Lotomania `R$ 350`:**
   - **Lotofácil (`3867`, `R$ 2,0 mi` est., média real `2,8` ganhadores / `R$ 1.086.020`):** `85` jogos = `R$ 297,50`.
     - `P(algum prêmio)` ≈ **`99,99%`** | Retorno médio `11..13` fixos: `R$ 76,36` (`25,7%`) | `14` (`~R$ 1.802`): `1 em 255` | `15`: `1 em 38.456`.
     - EV total: **`45,5%`** (bruto s/ rateio no 15), **`37,5%`** (média real paga), **`34,3%`** (se `R$ 2M / 2,8`).
   - **Lotomania (`3017`, acumulada **`R$ 9,2 mi`**, em geral `1` ganhador):** `116` jogos = `R$ 348,00`.
     - `P(algum prêmio)` ≈ `73,61%` (`0` acertos adiciona só `+0,000009 p.p.`) | `15..18`: `R$ 45,16` (`13,0%`) | `18` (`~R$ 2.481`): `1 em 196` | `19` (`~R$ 95.828`): `1 em 3.039` | `0` (`~R$ 131.460`): `1 em 98.040` | `20`: `1 em 98.040`.
     - EV total (bruto s/ rateio no 20): **`49,4%`** (`R$ 171,87`). Break-even `EV=100%` exigiria prêmio de `~R$ 26,5 mi` sozinho.
     - Estratégia opcional caso escolha Lotomania: **`58` jogos + `58` espelhos exatos = `116` jogos** (garante que `20` e `0` andam sempre juntos).
   - **Mega da Virada (`3100`, `01/01/2027`, `R$ 1 bi`):** com `1` ganhador EV principal = `333%`; com `5` = `67%`; com `10` = `33%` (ainda a melhor aposta da semana quando não acumula).

**Próximos passos possíveis na outra máquina:**
- Decidir entre **Lotofácil** (já pronta com CSV + extensão Chrome) ou **Lotomania** (se escolher Lotomania: baixar histórico completo, criar `lotomania.py` com opção de dispersão ou `58` pares espelho, gerar os `116` jogos e adicionar suporte a 50 dezenas/100 no `chrome_extension/content.js`).
- Testar a extensão Chrome (`chrome_extension/`) ao vivo no site da Caixa (usando **Testar jogo atual** e **Calibrar seletores** se algum seletor diferir).
- Atualizar `data/lotofacil_historico.csv` / `data/diadesorte_historico.csv` após os sorteios de `30/12/2026`.
