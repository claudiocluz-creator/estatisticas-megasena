(() => {
  "use strict";

  if (document.getElementById("mp-helper-root")) {
    return;
  }

  const STORAGE_KEY = "megapack_caixa_helper_v1";
  const MONTH_ABBR = {
    janeiro: "jan",
    fevereiro: "fev",
    marco: "mar",
    abril: "abr",
    maio: "mai",
    junho: "jun",
    julho: "jul",
    agosto: "ago",
    setembro: "set",
    outubro: "out",
    novembro: "nov",
    dezembro: "dez",
  };

  const state = {
    bets: [],
    fileName: "",
    fileSig: "",
    running: false,
    paused: false,
    stopRequested: false,
    nextIndex: 0,
    calibrating: false,
    calibStep: 0,
    selectors: {
      numberContainer: "",
      numberItemTag: "",
      monthContainer: "",
      addToCart: "",
      clearBtn: "",
    },
  };

  const pad2 = (n) => String(n).padStart(2, "0");
  const norm = (s) =>
    String(s || "")
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/\s+/g, " ")
      .trim();

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  function isVisible(el) {
    if (!el || !(el instanceof Element)) return false;
    const style = window.getComputedStyle(el);
    if (style.display === "none" || style.visibility === "hidden" || Number(style.opacity) === 0) {
      return false;
    }
    const rect = el.getBoundingClientRect();
    return rect.width > 0 && rect.height > 0;
  }

  function isInsideHelper(el) {
    return Boolean(el && el.closest && el.closest("#mp-helper-root"));
  }

  function detectGameKey(bets) {
    if (!bets || !bets.length) return "default";
    const k = bets[0].numbers.length;
    if (k === 15) return "lotofacil";
    if (bets.some((b) => b.month) || k === 7) return "diadesorte";
    if (k === 6) return "megasena";
    return `k${k}`;
  }

  function detectGameLabel(bets) {
    const key = detectGameKey(bets);
    if (key === "lotofacil") return "Lotofácil";
    if (key === "diadesorte") return "Dia de Sorte";
    if (key === "megasena") return "Mega-Sena";
    return `${bets[0]?.numbers?.length || "?"} dezenas`;
  }

  function getActiveSelectors() {
    const key = detectGameKey(state.bets);
    if (!state._selectorsByGame) state._selectorsByGame = {};
    return state._selectorsByGame[key] || state.selectors;
  }

  function setActiveSelector(prop, val) {
    const key = detectGameKey(state.bets);
    if (!state._selectorsByGame) state._selectorsByGame = {};
    if (!state._selectorsByGame[key]) {
      state._selectorsByGame[key] = {
        numberContainer: "",
        numberItemTag: "",
        monthContainer: "",
        addToCart: "",
        clearBtn: "",
      };
    }
    state._selectorsByGame[key][prop] = val;
    state.selectors = { ...state._selectorsByGame[key] };
  }

  // ---------- Storage ----------
  async function loadStorage() {
    try {
      const data = await chrome.storage.local.get(STORAGE_KEY);
      const saved = data[STORAGE_KEY];
      if (!saved) return;
      if (saved.selectorsByGame) {
        state._selectorsByGame = saved.selectorsByGame;
      }
      if (saved.selectors) {
        state.selectors = { ...state.selectors, ...saved.selectors };
      }
      if (saved.progress) {
        state._savedProgress = saved.progress;
      }
    } catch (_) {}
  }

  async function saveStorage() {
    try {
      const progress = { ...(state._savedProgress || {}) };
      if (state.fileSig) {
        progress[state.fileSig] = state.nextIndex;
      }
      state._savedProgress = progress;
      await chrome.storage.local.set({
        [STORAGE_KEY]: {
          selectors: state.selectors,
          selectorsByGame: state._selectorsByGame || {},
          progress,
        },
      });
    } catch (_) {}
  }

  // ---------- Parser (CSV & TXT from MegaPack 60 / DiaPack 31) ----------
  function extractMonth(text) {
    const n = norm(text);
    for (const full of Object.keys(MONTH_ABBR)) {
      if (n.includes(full)) return full;
    }
    return "";
  }

  function parseCsvLine(line, delimiter) {
    const out = [];
    let cur = "";
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === '"') {
        if (inQuotes && line[i + 1] === '"') {
          cur += '"';
          i++;
        } else {
          inQuotes = !inQuotes;
        }
      } else if (ch === delimiter && !inQuotes) {
        out.push(cur.trim());
        cur = "";
      } else {
        cur += ch;
      }
    }
    out.push(cur.trim());
    return out;
  }

  function parseBetsFile(text, fileName) {
    const clean = text.replace(/^\uFEFF/, "");
    const lines = clean
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l && !l.startsWith("#"));

    if (!lines.length) {
      throw new Error("Arquivo vazio.");
    }

    const lowerName = fileName.toLowerCase();
    const isTxt = lowerName.endsWith(".txt") || (/^jogo\s+\d+\s*:/i.test(lines[0]));
    const bets = [];

    if (isTxt) {
      for (const line of lines) {
        if (!/^jogo\s+\d+/i.test(line)) continue;
        // Split before comments / markers
        const beforeMarker = line.split("<-")[0];
        const parts = beforeMarker.split("|");
        const numsPart = (parts[0].split(":")[1] || parts[0]);
        const numbers = (numsPart.match(/\b\d{1,2}\b/g) || []).map((x) => parseInt(x, 10));
        const month = parts[1] ? extractMonth(parts[1]) : "";
        if (numbers.length >= 6 && numbers.length <= 15) {
          bets.push({ numbers, month });
        }
      }
    } else {
      const headerLine = lines[0];
      const delimiter = headerLine.split(";").length > headerLine.split(",").length ? ";" : ",";
      const headers = parseCsvLine(headerLine, delimiter).map((h) => norm(h));

      const numerosIdx = headers.findIndex((h) => h === "numeros" || h === "dezenas" || h === "aposta");
      const monthIdx = headers.findIndex((h) => h === "mes" || h === "messorte" || h === "mesdasorte");

      // d1..d7 / bola1..bola7 columns
      const dCols = [];
      for (let k = 1; k <= 7; k++) {
        const idx = headers.findIndex((h) => h === `d${k}` || h === `bola${k}` || h === `dezena${k}`);
        if (idx !== -1) dCols.push(idx);
      }

      const startRow = numerosIdx !== -1 || dCols.length >= 6 ? 1 : 0;
      for (let i = startRow; i < lines.length; i++) {
        const cols = parseCsvLine(lines[i], delimiter);
        let numbers = [];
        let month = "";

        if (numerosIdx !== -1 && cols[numerosIdx]) {
          numbers = (cols[numerosIdx].match(/\d{1,2}/g) || []).map((x) => parseInt(x, 10));
        } else if (dCols.length >= 6) {
          numbers = dCols.map((idx) => parseInt(cols[idx], 10)).filter((n) => !Number.isNaN(n));
        } else {
          // Fallback: grab first 6-7 integers after index col
          const ints = (lines[i].match(/\b\d{1,2}\b/g) || []).map((x) => parseInt(x, 10));
          numbers = ints.slice(1);
        }

        if (monthIdx !== -1 && cols[monthIdx]) {
          month = extractMonth(cols[monthIdx]);
        } else if (startRow === 0) {
          month = extractMonth(lines[i]);
        }

        if (numbers.length >= 6 && numbers.length <= 15 && numbers.every((n) => n >= 1 && n <= 60)) {
          bets.push({ numbers, month });
        }
      }
    }

    if (!bets.length) {
      throw new Error("Nenhuma aposta válida encontrada no arquivo.");
    }
    return bets;
  }

  // ---------- Safe element finder ----------
  function buildContainerSelector(el) {
    if (!el || el === document.body) return "";
    if (el.id && /^[A-Za-z][A-Za-z0-9_-]*$/.test(el.id)) {
      return `#${CSS.escape(el.id)}`;
    }
    const parts = [];
    let cur = el;
    for (let depth = 0; cur && cur !== document.body && depth < 4; depth++) {
      let seg = cur.tagName.toLowerCase();
      if (cur.id && /^[A-Za-z][A-Za-z0-9_-]*$/.test(cur.id)) {
        parts.unshift(`#${CSS.escape(cur.id)}`);
        break;
      }
      const cls = Array.from(cur.classList || [])
        .filter((c) => !c.startsWith("ng-") && !c.includes("selected") && !c.includes("active") && !c.startsWith("mp-"))
        .slice(0, 2);
      if (cls.length) {
        seg += "." + cls.map((c) => CSS.escape(c)).join(".");
      }
      parts.unshift(seg);
      cur = cur.parentElement;
    }
    return parts.join(" > ");
  }

  function findNumberElement(num) {
    const p2 = pad2(num);
    const p1 = String(num);

    // 1. Classic Caixa silce-web ID: #n01..#n60
    const byId = document.getElementById(`n${p2}`);
    if (byId && !isInsideHelper(byId) && isVisible(byId)) return byId;

    // 2. Calibrated container
    const activeSel = getActiveSelectors();
    if (activeSel.numberContainer) {
      try {
        const container = document.querySelector(activeSel.numberContainer);
        if (container) {
          const tag = activeSel.numberItemTag || "a, button, li, div, span";
          const hit = Array.from(container.querySelectorAll(tag)).find((el) => {
            if (isInsideHelper(el) || !isVisible(el)) return false;
            const txt = (el.textContent || "").trim();
            return txt === p2 || txt === p1;
          });
          if (hit) return hit;
        }
      } catch (_) {}
    }

    // 3. Smart auto-detection: prefer clickable elements inside common betting board lists
    const boardSelectors = [
      "ul.escolhe-numero a",
      "ul.escolhe-numero button",
      ".numbers a",
      ".numbers button",
      "[class*='volante'] a",
      "[class*='volante'] button",
      "[class*='numero'] a",
      "[class*='numero'] button",
    ];
    for (const sel of boardSelectors) {
      const hit = Array.from(document.querySelectorAll(sel)).find((el) => {
        if (isInsideHelper(el) || !isVisible(el)) return false;
        const txt = (el.textContent || "").trim();
        return txt === p2 || txt === p1;
      });
      if (hit) return hit;
    }

    // 4. Last fallback: any visible a/button whose exact text is zero-padded "01".."60"
    return (
      Array.from(document.querySelectorAll("a, button")).find((el) => {
        if (isInsideHelper(el) || !isVisible(el)) return false;
        return (el.textContent || "").trim() === p2;
      }) || null
    );
  }

  function findAndSelectMonth(monthNorm) {
    if (!monthNorm) return { ok: true, skipped: true };
    const abbr = MONTH_ABBR[monthNorm] || monthNorm.slice(0, 3);

    const matchText = (raw) => {
      const t = norm(raw);
      return t === monthNorm || t === abbr || t.startsWith(`${monthNorm} `) || t.startsWith(`${abbr}/`);
    };

    // 1. Check calibrated container
    const activeSel = getActiveSelectors();
    if (activeSel.monthContainer) {
      try {
        const container = document.querySelector(activeSel.monthContainer);
        if (container) {
          if (container.tagName === "SELECT") {
            return selectOptionByMonth(container, matchText);
          }
          const btn = Array.from(container.querySelectorAll("a, button, li, div, option")).find(
            (el) => !isInsideHelper(el) && isVisible(el) && matchText(el.textContent),
          );
          if (btn) {
            if (btn.tagName === "OPTION" && btn.parentElement?.tagName === "SELECT") {
              return selectOptionByMonth(btn.parentElement, matchText);
            }
            btn.click();
            return { ok: true };
          }
        }
      } catch (_) {}
    }

    // 2. Check any visible <select> containing month options
    for (const sel of document.querySelectorAll("select")) {
      if (isInsideHelper(sel) || !isVisible(sel)) continue;
      const opt = Array.from(sel.options).find((o) => matchText(o.textContent));
      if (opt) {
        sel.value = opt.value;
        sel.dispatchEvent(new Event("change", { bubbles: true }));
        return { ok: true };
      }
    }

    // 3. Check clickable month elements (anchors / buttons / list items)
    const clickable = Array.from(
      document.querySelectorAll(
        "[class*='mes'] a, [class*='mes'] button, [class*='mes'] li, .mes-sorte a, .mes-sorte button, a, button",
      ),
    ).find((el) => {
      if (isInsideHelper(el) || !isVisible(el)) return false;
      // Avoid matching big wrapper containers
      if ((el.textContent || "").trim().length > 14) return false;
      return matchText(el.textContent);
    });
    if (clickable) {
      clickable.click();
      return { ok: true };
    }

    return { ok: false, error: `Mês "${monthNorm}" não encontrado na página.` };
  }

  function selectOptionByMonth(sel, matchFn) {
    const opt = Array.from(sel.options).find((o) => matchFn(o.textContent));
    if (!opt) return { ok: false, error: "Opção do mês não encontrada no <select>." };
    sel.value = opt.value;
    sel.dispatchEvent(new Event("change", { bubbles: true }));
    return { ok: true };
  }

  function findActionButton(calibratedSelector, idList, textMatchers) {
    if (calibratedSelector) {
      try {
        const el = document.querySelector(calibratedSelector);
        if (el && !isInsideHelper(el) && isVisible(el)) return el;
      } catch (_) {}
    }
    for (const id of idList) {
      const el = document.getElementById(id);
      if (el && !isInsideHelper(el) && isVisible(el)) return el;
    }
    return (
      Array.from(document.querySelectorAll("button, a, input[type='button'], input[type='submit']")).find(
        (el) => {
          if (isInsideHelper(el) || !isVisible(el)) return false;
          const label = norm(el.textContent || el.value || "");
          return textMatchers.some((m) => label.includes(m));
        },
      ) || null
    );
  }

  function findAddToCartBtn() {
    return findActionButton(
      getActiveSelectors().addToCart,
      ["colocarnocarrinho"],
      ["colocar no carrinho", "incluir no carrinho", "adicionar ao carrinho"],
    );
  }

  function findClearBtn() {
    return findActionButton(
      getActiveSelectors().clearBtn,
      ["limparvolante"],
      ["limpar volante", "limpar"],
    );
  }

  // ---------- Pause on human-action gates (NEVER bypass!) ----------
  function detectHumanGateOrError() {
    // Check visible CAPTCHA / Turnstile / verification iframes
    const iframes = Array.from(document.querySelectorAll("iframe"));
    for (const fr of iframes) {
      if (!isVisible(fr)) continue;
      const src = (fr.src || "").toLowerCase();
      const title = (fr.title || "").toLowerCase();
      if (
        src.includes("recaptcha") ||
        src.includes("hcaptcha") ||
        src.includes("turnstile") ||
        title.includes("recaptcha") ||
        title.includes("captcha")
      ) {
        return "Verificação anti-robô (CAPTCHA) visível na tela. Complete manualmente e clique em Retomar.";
      }
    }

    // Check visible error/session-expired dialogs
    const modals = Array.from(document.querySelectorAll(".modal.in, .modal.show, [role='dialog'], .alert-danger, .swal2-popup"));
    for (const m of modals) {
      if (!isVisible(m) || isInsideHelper(m)) continue;
      const txt = norm(m.textContent || "");
      if (
        txt.includes("sessao expir") ||
        txt.includes("faca login") ||
        txt.includes("limite diario") ||
        txt.includes("limite de aposta") ||
        txt.includes("nao foi possivel") ||
        txt.includes("erro")
      ) {
        return `Aviso detectado na página: "${(m.textContent || "").trim().slice(0, 120)}". Resolva e clique em Retomar.`;
      }
    }
    return null;
  }

  function isElementSelected(el) {
    const cls = (el.className || "").toString().toLowerCase();
    return (
      cls.includes("selected") ||
      cls.includes("selecionad") ||
      cls.includes("active") ||
      el.getAttribute("aria-pressed") === "true" ||
      el.getAttribute("aria-selected") === "true"
    );
  }

  // ---------- Core runner ----------
  async function fillSingleBet(bet, clickDelayMs, submit) {
    const gate = detectHumanGateOrError();
    if (gate) return { ok: false, pauseReason: gate };

    const clearBtn = findClearBtn();
    if (clearBtn) {
      clearBtn.click();
      await sleep(Math.max(120, Math.round(clickDelayMs * 0.7)));
    }

    for (const num of bet.numbers) {
      if (state.stopRequested) return { ok: false, stopped: true };
      const el = findNumberElement(num);
      if (!el) {
        return {
          ok: false,
          pauseReason: `Dezena ${pad2(num)} não encontrada. Abra o volante do jogo e clique em "Calibrar seletores".`,
        };
      }
      if (!isElementSelected(el)) {
        el.click();
      }
      await sleep(clickDelayMs);
    }

    if (bet.month) {
      const mRes = findAndSelectMonth(bet.month);
      if (!mRes.ok) {
        return {
          ok: false,
          pauseReason: `${mRes.error} Use "Calibrar seletores" se necessário.`,
        };
      }
      await sleep(clickDelayMs);
    }

    if (!submit) {
      return { ok: true, dryRun: true };
    }

    const addBtn = findAddToCartBtn();
    if (!addBtn) {
      return {
        ok: false,
        pauseReason: 'Botão "Colocar no carrinho" não encontrado. Use "Calibrar seletores".',
      };
    }
    if (addBtn.disabled || addBtn.classList.contains("disabled")) {
      return {
        ok: false,
        pauseReason: 'Botão "Colocar no carrinho" está desabilitado. Confira se o volante marcou todas as dezenas e o mês.',
      };
    }
    addBtn.click();
    return { ok: true };
  }

  async function runLoop() {
    if (state.running || !state.bets.length) return;
    state.running = true;
    state.paused = false;
    state.stopRequested = false;

    const clickDelay = Math.max(80, parseInt($("mp-click-delay").value, 10) || 220);
    const cartDelay = Math.max(400, parseInt($("mp-cart-delay").value, 10) || 1200);
    const startFromInput = Math.max(1, parseInt($("mp-start-index").value, 10) || 1);
    state.nextIndex = Math.min(state.bets.length, startFromInput - 1);

    updateButtons();
    setStatus(`Preenchendo a partir do jogo #${state.nextIndex + 1}…`, "warn");

    while (state.nextIndex < state.bets.length && !state.stopRequested) {
      if (state.paused) {
        await sleep(200);
        continue;
      }

      const idx = state.nextIndex;
      const bet = state.bets[idx];
      const label = bet.numbers.map(pad2).join("-") + (bet.month ? ` (${bet.month})` : "");
      setStatus(`Jogo ${idx + 1}/${state.bets.length}: ${label}`, "warn");

      const res = await fillSingleBet(bet, clickDelay, true);
      if (res.stopped) break;
      if (!res.ok) {
        state.paused = true;
        appendLog(`[PAUSADO #${idx + 1}] ${res.pauseReason}`);
        setStatus(res.pauseReason, "err");
        updateButtons();
        while (state.paused && !state.stopRequested) {
          await sleep(200);
        }
        continue;
      }

      state.nextIndex = idx + 1;
      $("mp-start-index").value = String(Math.min(state.bets.length, state.nextIndex + 1));
      updateProgress();
      appendLog(`[OK #${idx + 1}] ${label}`);
      await saveStorage();

      if (state.nextIndex < state.bets.length) {
        const jitter = Math.round(Math.random() * 250);
        await sleep(cartDelay + jitter);
        const postGate = detectHumanGateOrError();
        if (postGate) {
          state.paused = true;
          appendLog(`[PAUSADO após #${idx + 1}] ${postGate}`);
          setStatus(postGate, "err");
          updateButtons();
          while (state.paused && !state.stopRequested) {
            await sleep(200);
          }
        }
      }
    }

    state.running = false;
    state.paused = false;
    updateButtons();
    if (state.stopRequested) {
      setStatus(`Parado no jogo #${state.nextIndex + 1}. Progresso salvo.`, "warn");
    } else if (state.nextIndex >= state.bets.length) {
      setStatus(`Concluído! ${state.bets.length} jogos colocados no carrinho. Confira o total e finalize manualmente.`, "ok");
      appendLog("=== CONCLUÍDO — REVISE O CARRINHO E PAGUE MANUALMENTE ===");
    }
  }

  // ---------- 1-click Calibration (per game modality!) ----------
  function getCalibSteps() {
    const needsMonth = detectGameKey(state.bets) === "diadesorte";
    const steps = [
      { id: "numbers", prompt: "Passo 1: clique em QUALQUER DEZENA do volante (ex.: 01)." },
    ];
    if (needsMonth) {
      steps.push({ id: "month", prompt: "Passo 2: clique em QUALQUER MÊS DA SORTE (ex.: Janeiro)." });
    }
    steps.push({ id: "cart", prompt: `Passo ${steps.length + 1}: clique no botão 'Colocar no carrinho'.` });
    steps.push({ id: "clear", prompt: `Passo ${steps.length + 1}: clique no botão 'Limpar volante' (ou 'Pular').` });
    return steps;
  }

  function startCalibration() {
    if (state.running) return;
    state._calibSteps = getCalibSteps();
    state.calibrating = true;
    state.calibStep = 0;
    document.body.classList.add("mp-calib-active");
    setStatus(state._calibSteps[0].prompt, "warn");
    $("mp-btn-skip-calib").style.display = "inline-block";
    document.addEventListener("click", handleCalibrationClick, true);
  }

  function finishCalibration(msg) {
    state.calibrating = false;
    document.body.classList.remove("mp-calib-active");
    document.removeEventListener("click", handleCalibrationClick, true);
    $("mp-btn-skip-calib").style.display = "none";
    saveStorage();
    setStatus(msg || `Calibração salva (${detectGameLabel(state.bets)})! Use 'Testar jogo atual'.`, "ok");
  }

  function handleCalibrationClick(ev) {
    if (!state.calibrating) return;
    const target = ev.target;
    if (isInsideHelper(target)) return;
    ev.preventDefault();
    ev.stopPropagation();

    const stepDef = state._calibSteps[state.calibStep];
    if (stepDef.id === "numbers") {
      const clickable = target.closest("a, button, li") || target;
      const board = clickable.closest("ul, tbody, [class*='numero'], [class*='volante'], [class*='grid'], section") || clickable.parentElement;
      setActiveSelector("numberContainer", buildContainerSelector(board));
      setActiveSelector("numberItemTag", clickable.tagName.toLowerCase());
      appendLog(`[Calib/${detectGameKey(state.bets)}] Dezenas: ${getActiveSelectors().numberContainer} (${getActiveSelectors().numberItemTag})`);
    } else if (stepDef.id === "month") {
      const container = target.tagName === "SELECT" ? target : target.closest("select, ul, [class*='mes'], div");
      setActiveSelector("monthContainer", buildContainerSelector(container));
      appendLog(`[Calib/${detectGameKey(state.bets)}] Mês: ${getActiveSelectors().monthContainer}`);
    } else if (stepDef.id === "cart") {
      const btn = target.closest("button, a, input") || target;
      setActiveSelector("addToCart", buildContainerSelector(btn));
      appendLog(`[Calib/${detectGameKey(state.bets)}] Carrinho: ${getActiveSelectors().addToCart}`);
    } else if (stepDef.id === "clear") {
      const btn = target.closest("button, a, input") || target;
      setActiveSelector("clearBtn", buildContainerSelector(btn));
      appendLog(`[Calib/${detectGameKey(state.bets)}] Limpar: ${getActiveSelectors().clearBtn}`);
    }

    state.calibStep++;
    if (state.calibStep >= state._calibSteps.length) {
      finishCalibration();
    } else {
      setStatus(state._calibSteps[state.calibStep].prompt, "warn");
    }
  }

  // ---------- UI Panel ----------
  const root = document.createElement("div");
  root.id = "mp-helper-root";
  root.innerHTML = `
    <div class="mp-header" id="mp-drag-handle">
      <span class="mp-title">DiaPack / MegaPack — Caixa</span>
      <button type="button" class="mp-header-btn" id="mp-btn-collapse" title="Minimizar/Expandir">–</button>
    </div>
    <div class="mp-body">
      <div class="mp-note">
        Faça login e resolva verificações manualmente. Esta extensão apenas preenche o volante e adiciona ao carrinho — pagamento sempre manual.
      </div>
      <div class="mp-field">
        <label for="mp-file">Arquivo de apostas (.csv ou .txt)</label>
        <input type="file" id="mp-file" class="mp-input" accept=".csv,.txt" />
      </div>
      <div class="mp-row">
        <div class="mp-field">
          <label for="mp-start-index">Começar no jogo #</label>
          <input type="number" id="mp-start-index" class="mp-input" min="1" value="1" />
        </div>
        <div class="mp-field">
          <label for="mp-click-delay">Delay clique (ms)</label>
          <input type="number" id="mp-click-delay" class="mp-input" min="80" value="220" />
        </div>
      </div>
      <div class="mp-field">
        <label for="mp-cart-delay">Espera após colocar no carrinho (ms)</label>
        <input type="number" id="mp-cart-delay" class="mp-input" min="400" value="1200" />
      </div>
      <div class="mp-btn-row">
        <button type="button" class="mp-btn" id="mp-btn-calib">Calibrar seletores</button>
        <button type="button" class="mp-btn" id="mp-btn-test" disabled>Testar jogo atual</button>
      </div>
      <button type="button" class="mp-btn warn" id="mp-btn-skip-calib" style="display:none;">Pular etapa de calibração</button>
      <div class="mp-btn-row">
        <button type="button" class="mp-btn primary" id="mp-btn-start" disabled>Iniciar / Retomar</button>
        <button type="button" class="mp-btn warn" id="mp-btn-pause" disabled>Pausar</button>
      </div>
      <button type="button" class="mp-btn danger" id="mp-btn-stop" disabled>Parar</button>
      <div class="mp-progress-wrap">
        <div class="mp-status" id="mp-status">Aguardando arquivo CSV/TXT…</div>
        <div class="mp-progress-bar"><div class="mp-progress-fill" id="mp-progress-fill"></div></div>
      </div>
      <div class="mp-log" id="mp-log"></div>
    </div>
  `;
  document.body.appendChild(root);

  const $ = (id) => document.getElementById(id);

  function setStatus(msg, cls = "") {
    const el = $("mp-status");
    el.textContent = msg;
    el.className = `mp-status ${cls}`.trim();
  }

  function appendLog(line) {
    const el = $("mp-log");
    el.textContent = (el.textContent ? el.textContent + "\n" : "") + line;
    el.scrollTop = el.scrollHeight;
  }

  function updateProgress() {
    const total = state.bets.length || 1;
    const pct = Math.min(100, (state.nextIndex / total) * 100);
    $("mp-progress-fill").style.width = `${pct.toFixed(1)}%`;
  }

  function updateButtons() {
    const hasBets = state.bets.length > 0;
    $("mp-btn-test").disabled = !hasBets || state.running;
    $("mp-btn-start").disabled = !hasBets || (state.running && !state.paused);
    $("mp-btn-pause").disabled = !state.running || state.paused;
    $("mp-btn-stop").disabled = !state.running;
    $("mp-btn-calib").disabled = state.running;
  }

  // Collapse toggle
  $("mp-btn-collapse").addEventListener("click", () => {
    const col = root.classList.toggle("mp-collapsed");
    $("mp-btn-collapse").textContent = col ? "+" : "–";
  });

  // Draggable header
  let dragging = false;
  let dragDX = 0;
  let dragDY = 0;
  $("mp-drag-handle").addEventListener("mousedown", (e) => {
    if (e.target.id === "mp-btn-collapse") return;
    dragging = true;
    const rect = root.getBoundingClientRect();
    dragDX = e.clientX - rect.left;
    dragDY = e.clientY - rect.top;
    root.style.right = "auto";
    root.style.bottom = "auto";
  });
  document.addEventListener("mousemove", (e) => {
    if (!dragging) return;
    root.style.left = `${Math.max(0, Math.min(window.innerWidth - 100, e.clientX - dragDX))}px`;
    root.style.top = `${Math.max(0, Math.min(window.innerHeight - 40, e.clientY - dragDY))}px`;
  });
  document.addEventListener("mouseup", () => {
    dragging = false;
  });

  // File load
  $("mp-file").addEventListener("change", async (e) => {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    try {
      const text = await file.text();
      const bets = parseBetsFile(text, file.name);
      state.bets = bets;
      state.fileName = file.name;
      state.fileSig = `${file.name}:${bets.length}:${bets[0].numbers.join("-")}`;
      const savedIdx = (state._savedProgress && state._savedProgress[state.fileSig]) || 0;
      state.nextIndex = savedIdx < bets.length ? savedIdx : 0;
      $("mp-start-index").value = String(state.nextIndex + 1);
      $("mp-start-index").max = String(bets.length);
      updateProgress();
      updateButtons();

      const gameLabel = detectGameLabel(bets);
      const clickDelay = parseInt($("mp-click-delay").value, 10) || 220;
      const cartDelay = parseInt($("mp-cart-delay").value, 10) || 1200;
      const remaining = bets.length - state.nextIndex;
      const estSec = Math.round((remaining * (bets[0].numbers.length * clickDelay + cartDelay + 125)) / 1000);
      const estMin = (estSec / 60).toFixed(1).replace(".", ",");
      setStatus(
        `${bets.length} apostas carregadas (${gameLabel}). Pronto no jogo #${state.nextIndex + 1} (~${estMin} min).`,
        "ok",
      );
      appendLog(`[Arquivo] ${file.name} -> ${bets.length} jogos ${gameLabel} (${bets[0].numbers.length} dezenas/jogo).`);
    } catch (err) {
      state.bets = [];
      updateButtons();
      setStatus(err.message, "err");
    }
  });

  $("mp-btn-calib").addEventListener("click", startCalibration);
  $("mp-btn-skip-calib").addEventListener("click", () => {
    state.calibStep++;
    if (!state._calibSteps || state.calibStep >= state._calibSteps.length) {
      finishCalibration();
    } else {
      setStatus(state._calibSteps[state.calibStep].prompt, "warn");
    }
  });

  $("mp-btn-test").addEventListener("click", async () => {
    if (!state.bets.length) return;
    const idx = Math.max(0, Math.min(state.bets.length - 1, (parseInt($("mp-start-index").value, 10) || 1) - 1));
    const bet = state.bets[idx];
    const clickDelay = Math.max(80, parseInt($("mp-click-delay").value, 10) || 220);
    setStatus(`Testando jogo #${idx + 1} (sem enviar ao carrinho)…`, "warn");
    const res = await fillSingleBet(bet, clickDelay, false);
    if (res.ok) {
      setStatus(`Teste OK! Confira visualmente o jogo #${idx + 1} marcado no volante.`, "ok");
      appendLog(`[Teste OK #${idx + 1}] ${bet.numbers.map(pad2).join("-")}${bet.month ? " | " + bet.month : ""}`);
    } else {
      setStatus(res.pauseReason, "err");
      appendLog(`[Teste FALHOU #${idx + 1}] ${res.pauseReason}`);
    }
  });

  $("mp-btn-start").addEventListener("click", () => {
    if (state.running && state.paused) {
      state.paused = false;
      updateButtons();
      setStatus(`Retomando no jogo #${state.nextIndex + 1}…`, "warn");
    } else {
      runLoop();
    }
  });

  $("mp-btn-pause").addEventListener("click", () => {
    state.paused = true;
    updateButtons();
    setStatus(`Pausado antes do jogo #${state.nextIndex + 1}.`, "warn");
  });

  $("mp-btn-stop").addEventListener("click", () => {
    state.stopRequested = true;
    state.paused = false;
    updateButtons();
  });

  loadStorage();
})();
