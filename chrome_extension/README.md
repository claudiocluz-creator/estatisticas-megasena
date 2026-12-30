# Extensão Chrome — Preenchedor Assistido Caixa (DiaPack / MegaPack)

Preenche automaticamente suas apostas de **Lotofácil**, **Dia de Sorte** e **Mega-Sena** na sua própria sessão autenticada do site **Loterias Online da Caixa**, colocando cada jogo no carrinho para você **conferir e pagar manualmente no final**.

> **Segurança e transparência:**
> - **Não** armazena nem pede login, senha ou dados de pagamento.
> - **Não** tenta contornar CAPTCHA, verificação anti-robô ou limites diários — se qualquer aviso/verificação aparecer, a extensão **pausa automaticamente** e aguarda você resolver.
> - O pagamento e a conferência final dos jogos no carrinho são sempre **100% manuais**.

## Como instalar (10 segundos, sem build)

1. Abra o Chrome e acesse `chrome://extensions/`.
2. Ative **Modo do desenvolvedor** (canto superior direito).
3. Clique em **Carregar sem compactação**.
4. Selecione a pasta `chrome_extension/` deste projeto.

## Como usar nos 160 jogos do Dia de Sorte

1. Acesse `https://loteriasonline.caixa.gov.br`, faça **login manualmente** e abra o volante do **Dia de Sorte** (certifique-se de estar em aposta simples de 7 dezenas).
2. O painel flutuante **DiaPack / MegaPack — Caixa** aparecerá no canto inferior direito.
3. Clique em **Escolher arquivo** e selecione um dos arquivos gerados:
   - **Lotofácil (100 jogos, R$ 350,00):** `jogos_gerados/2026-12-30_lotofacil_100_dispersos.csv` (ou `.txt`)
   - **Dia de Sorte (160 jogos, R$ 400,00):** `jogos_gerados/2026-12-29_diadesorte_160_enfase30.csv` (ou `data/diadesorte_160_ancora.csv`)
   - **Mega-Sena (75 jogos, R$ 450,00):** `jogos_gerados/2026-12-29_bolao_75_jogos_seed42.csv` (ou `.txt`)
4. Clique em **Testar jogo atual** *(não adiciona ao carrinho)*:
   - Confira visualmente se as dezenas (e o Mês da Sorte, quando houver) ficaram marcadas corretamente.
   - Se algum elemento não for localizado automaticamente, clique em **Calibrar seletores** (a calibração é **salva separadamente por modalidade**: Lotofácil usa 3 cliques sem mês; Dia de Sorte usa 4 cliques com mês).
5. Clique em **Iniciar / Retomar**.
   - Para Lotofácil (15 dezenas/jogo), com `delay clique = 150 ms` e `espera carrinho = 1200 ms`, os 100 jogos levam cerca de **~6 minutos**.
   - Você pode **Pausar** ou **Parar** a qualquer momento — o último jogo concluído fica salvo no `chrome.storage.local` para retomar depois.
6. Ao terminar, **confira no carrinho**:
   - Lotofácil: **100 apostas** · **`R$ 350,00`** (`100 × R$ 3,50`)
   - Dia de Sorte: **160 apostas** · **`R$ 400,00`** (`160 × R$ 2,50`)
   - Mega-Sena: **75 apostas** · **`R$ 450,00`** (`75 × R$ 6,00`)
   - Depois clique para pagar manualmente.

## Limites úteis da Caixa
- Valor mínimo por compra: **R$ 30,00**.
- Os 160 jogos somam **R$ 400,00** (normalmente dentro do limite diário web da Caixa de R$ 500,00). Se a sua conta tiver um teto diário menor, basta dividir em lotes usando o campo **Começar no jogo #**.
