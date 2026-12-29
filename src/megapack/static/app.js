(() => {
  "use strict";

  const state = {
    tickets: [],
    meta: null,
    audit: null,
    filterNumber: null,
    searchQuery: "",
    theory: null,
    priorityGroups: [],
  };

  // ---------- Helpers ----------
  const $ = (id) => document.getElementById(id);
  const pad2 = (n) => String(n).padStart(2, "0");
  const fmtInt = (v) => Number(v).toLocaleString("pt-BR");
  const fmtPct = (v, d = 4) => `${Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
  const fmtNum = (v, d = 2) => Number(v).toLocaleString("pt-BR", { minimumFractionDigits: d, maximumFractionDigits: d });

  let toastTimer = null;
  function showToast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), 2600);
  }

  function showAlert(elId, msg, kind = "err") {
    const el = $(elId);
    if (!msg) {
      el.classList.add("hidden");
      el.textContent = "";
      return;
    }
    el.className = `alert ${kind}`;
    el.textContent = msg;
  }

  async function apiJson(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    if (!res.ok) {
      let detail = `Erro HTTP ${res.status}`;
      try {
        const body = await res.json();
        detail = body.detail || detail;
      } catch (_) {}
      throw new Error(detail);
    }
    return res.json();
  }

  // ---------- Theme ----------
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    $("themeIcon").textContent = theme === "dark" ? "☀" : "☾";
    $("themeLabel").textContent = theme === "dark" ? "Claro" : "Escuro";
    localStorage.setItem("megapack60-theme", theme);
  }

  const savedTheme = localStorage.getItem("megapack60-theme") || "dark";
  applyTheme(savedTheme);
  $("themeToggle").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme");
    applyTheme(cur === "dark" ? "light" : "dark");
  });

  // ---------- Tabs ----------
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      document.querySelectorAll(".tab").forEach((b) => {
        b.classList.toggle("active", b === btn);
        b.setAttribute("aria-selected", b === btn ? "true" : "false");
      });
      document.querySelectorAll(".tab-panel").forEach((panel) => {
        panel.classList.toggle("active", panel.id === `tab-${target}`);
      });
    });
  });

  // ---------- Sync N slider & input ----------
  $("rangeN").addEventListener("input", (e) => {
    $("inputN").value = e.target.value;
  });
  $("inputN").addEventListener("input", (e) => {
    const v = Math.min(110, Math.max(1, parseInt(e.target.value || "75", 10)));
    $("rangeN").value = v;
  });

  // ---------- Generator ----------
  function parseSingletons(raw) {
    if (!raw || !raw.trim()) return [];
    return raw
      .split(/[,;\s]+/)
      .map((s) => s.trim())
      .filter((s) => s.length > 0)
      .map((s) => parseInt(s, 10));
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderPriorityGroups() {
    const list = $("priorityGroupsList");
    if (!list) return;
    if (!state.priorityGroups.length) {
      list.innerHTML = `<div class="priority-groups-empty">Nenhum grupo adicionado — carteira puramente balanceada.</div>`;
      return;
    }
    list.innerHTML = state.priorityGroups
      .map(
        (g, idx) => `
        <div class="priority-group-row" data-idx="${idx}">
          <input type="text" id="pg-name-${idx}" name="pg_name_${idx}" aria-label="Nome do grupo ${idx + 1}" class="pg-name" placeholder="Nome (ex: Alice)" value="${escapeHtml(g.name)}" maxlength="60" />
          <input type="text" id="pg-numbers-${idx}" name="pg_numbers_${idx}" aria-label="Dezenas do grupo ${idx + 1}" class="pg-numbers mono" placeholder="Dezenas (ex: 01, 09, 25, 42)" value="${escapeHtml(g.numbersRaw)}" />
          <select id="pg-mode-${idx}" name="pg_mode_${idx}" aria-label="Modo do grupo ${idx + 1}" class="pg-mode">
            <option value="distribuido"${g.mode === "distribuido" ? " selected" : ""}>Distribuído</option>
            <option value="concentrado"${g.mode === "concentrado" ? " selected" : ""}>Concentrado</option>
          </select>
          <button type="button" class="btn secondary small btn-remove-group" title="Remover grupo" aria-label="Remover grupo">×</button>
        </div>`,
      )
      .join("");

    list.querySelectorAll(".priority-group-row").forEach((row) => {
      const idx = parseInt(row.dataset.idx, 10);
      row.querySelector(".pg-name").addEventListener("input", (e) => {
        state.priorityGroups[idx].name = e.target.value;
      });
      row.querySelector(".pg-numbers").addEventListener("input", (e) => {
        state.priorityGroups[idx].numbersRaw = e.target.value;
      });
      row.querySelector(".pg-mode").addEventListener("change", (e) => {
        state.priorityGroups[idx].mode = e.target.value;
      });
      row.querySelector(".btn-remove-group").addEventListener("click", () => {
        state.priorityGroups.splice(idx, 1);
        renderPriorityGroups();
      });
    });
  }

  $("btnAddGroup")?.addEventListener("click", () => {
    state.priorityGroups.push({ name: "", numbersRaw: "", mode: "distribuido" });
    renderPriorityGroups();
    const inputs = $("priorityGroupsList").querySelectorAll(".pg-name");
    if (inputs.length) inputs[inputs.length - 1].focus();
  });

  renderPriorityGroups();

  async function generatePortfolio() {
    const n = parseInt($("inputN").value, 10);
    const strategy = $("selectStrategy").value;
    const rawSeed = $("inputSeed").value.trim();
    const seed = rawSeed === "" ? null : parseInt(rawSeed, 10);

    if (Number.isNaN(n) || n < 1 || n > 110) {
      showAlert("genAlert", "Informe N entre 1 e 110 (cota superior de Johnson para P(60, 6, 2)).");
      return;
    }

    const singletonGroups = [];
    for (let i = 0; i < state.priorityGroups.length; i += 1) {
      const g = state.priorityGroups[i];
      const numbers = parseSingletons(g.numbersRaw);
      if (!numbers.length) continue;
      const label = g.name.trim() || `Grupo #${i + 1}`;
      if (numbers.some((s) => Number.isNaN(s) || s < 1 || s > 60)) {
        showAlert("genAlert", `Dezenas inválidas em "${label}": use números entre 1 e 60 separados por vírgula.`);
        return;
      }
      if (new Set(numbers).size !== numbers.length) {
        showAlert("genAlert", `Há dezenas repetidas em "${label}".`);
        return;
      }
      if (g.mode === "concentrado" && numbers.length > 6) {
        showAlert("genAlert", `"${label}" em modo concentrado aceita no máximo 6 dezenas (um bilhete).`);
        return;
      }
      singletonGroups.push({
        name: g.name.trim(),
        numbers,
        mode: g.mode,
      });
    }

    showAlert("genAlert", null);
    const btn = $("btnGenerate");
    btn.disabled = true;
    btn.textContent = "Gerando…";

    try {
      const softPriority = $("chkSoftPriority") ? $("chkSoftPriority").checked : false;
      const data = await apiJson("/api/generate", {
        method: "POST",
        body: JSON.stringify({
          n,
          seed,
          strategy,
          time_budget_s: 15.0,
          singleton_groups: singletonGroups.length > 0 ? singletonGroups : null,
          soft_priority: softPriority,
        }),
      });
      state.tickets = data.tickets;
      state.meta = data.meta;
      state.audit = data.audit;
      state.filterNumber = null;
      state.searchQuery = "";
      $("ticketSearch").value = "";

      if (!data.meta.success) {
        showAlert(
          "genAlert",
          `O resolvedor atingiu ${data.meta.achieved_n} de ${data.meta.target_n} bilhetes dentro do limite de tempo. Tente outra semente ou um valor menor de N.`,
          "warn",
        );
      }

      renderGeneratorView();
      renderAuditView(data.audit);
      renderSlipsView(data.tickets, data.meta);
      updateExportButtons(true);
      showToast(`${data.meta.achieved_n} apostas geradas em ${fmtNum(data.meta.elapsed_ms, 1)} ms.`);
    } catch (err) {
      showAlert("genAlert", err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Gerar Carteira";
    }
  }

  function updateExportButtons(enabled) {
    ["btnCopyTickets", "btnExportCsv", "btnExportTxt", "btnExportJson"].forEach((id) => {
      $(id).disabled = !enabled;
    });
  }

  function renderGeneratorView() {
    const { tickets, meta, audit } = state;
    if (!audit) return;

    const pill = $("globalStatusBadge");
    if (audit.valid) {
      pill.className = "status-pill ok";
      pill.textContent = `P(60,6,2) válido · ${audit.n} apostas`;
    } else {
      pill.className = "status-pill err";
      pill.textContent = `Violação · máx. |Aᵢ∩Aⱼ| = ${audit.max_overlap_found}`;
    }

    const stratLabel = meta?.strategy === "balanced" ? "Grau balanceado" : "Gulosa aleatória";
    let groupsInfo = "";
    if (meta?.singleton_groups_placed?.length) {
      const totalNums = meta.singletons_placed?.length || 0;
      const targetDeg = meta.priority_target_degree ? ` (grau alvo ${meta.priority_target_degree})` : "";
      const demotedInfo = meta.priority_demoted?.length
        ? ` · soft: ${meta.priority_demoted.length} em grau ${meta.priority_target_degree - 1} [${meta.priority_demoted.map(pad2).join(", ")}]`
        : "";
      groupsInfo = ` · <strong>${meta.singleton_groups_placed.length}</strong> grupo(s) de prioridade / ${totalNums} dez.${targetDeg}${demotedInfo}`;
    } else if (meta?.singletons_placed) {
      groupsInfo = ` · dezenas priorizadas [${meta.singletons_placed.join(", ")}]`;
    }
    $("genMetaInfo").innerHTML = meta
      ? `<strong>${meta.achieved_n}</strong> bilhetes · ${stratLabel} · semente <span class="mono">${meta.seed}</span> · <span class="mono">${fmtNum(meta.elapsed_ms, 1)} ms</span> · ${meta.restarts} reinício(s) · ${meta.swaps_accepted} troca(s)${groupsInfo}`
      : `${audit.n} bilhetes carregados`;

    const kpiStatus = $("kpiPackingStatus");
    kpiStatus.textContent = audit.valid ? "VÁLIDO" : "VIOLAÇÃO";
    kpiStatus.className = `kpi-value mono ${audit.valid ? "ok" : "err"}`;
    $("kpiPackingDetail").textContent = `Máx. interseção: ${audit.max_overlap_found} (${audit.violation_count} violações)`;

    const portTheory = audit.theory?.portfolio;
    if (portTheory) {
      $("kpiProb").textContent = fmtPct(portTheory.p_any_prize_packing_pct, 4);
      $("kpiOdds").textContent = `1 em ${fmtNum(portTheory.odds_any_prize_packing, 2)} concursos`;
    }

    const kpiExcl = $("kpiExclusivity");
    kpiExcl.textContent = audit.exclusivity_guaranteed ? "GARANTIDA" : "QUEBRADA";
    kpiExcl.className = `kpi-value mono ${audit.exclusivity_guaranteed ? "ok" : "err"}`;
    $("kpiExclusivitySub").textContent = `Pior caso: 6 + ${audit.max_overlap_found} = ${audit.worst_case_hit_sum} ${audit.worst_case_hit_sum < 8 ? "< 8" : "≥ 8"}`;

    $("kpiPairs").textContent = fmtPct(audit.coverage.pair_coverage_pct, 2);
    $("kpiPairsSub").textContent = `${fmtInt(audit.coverage.pairs_covered)} / ${fmtInt(audit.coverage.total_pairs)} pares cobertos`;

    $("kpiDegreeRange").textContent = `${audit.degrees.min} – ${audit.degrees.max}`;
    $("kpiDegreeSub").textContent = `Média ${fmtNum(audit.degrees.mean, 2)} · CV ${fmtNum(audit.degrees.cv * 100, 1)}%`;

    renderHeatmap(audit.degrees.counts);
    renderTicketsList(tickets);
  }

  function renderHeatmap(counts) {
    const grid = $("heatmapGrid");
    grid.innerHTML = "";
    const min = Math.min(...counts);
    const max = Math.max(...counts);
    const span = Math.max(1, max - min);

    counts.forEach((deg, idx) => {
      const num = idx + 1;
      const cell = document.createElement("button");
      cell.type = "button";
      const level = max === 0 ? 0 : Math.min(5, Math.round(((deg - min) / span) * 5));
      cell.className = `heat-cell${state.filterNumber === num ? " selected" : ""}`;
      cell.style.background = `var(--heat-${level})`;
      if (level >= 4) {
        cell.style.color = document.documentElement.getAttribute("data-theme") === "dark" ? "#07131d" : "#ffffff";
      }
      cell.title = `Dezena ${pad2(num)}: ${deg} aparição(ões)`;
      cell.innerHTML = `<span class="num">${pad2(num)}</span><span class="deg">${deg}</span>`;
      cell.addEventListener("click", () => {
        state.filterNumber = state.filterNumber === num ? null : num;
        renderHeatmap(counts);
        renderTicketsList(state.tickets);
      });
      grid.appendChild(cell);
    });

    $("btnClearFilter").classList.toggle("hidden", state.filterNumber === null && !state.searchQuery);
  }

  function renderTicketsList(tickets) {
    const container = $("ticketsContainer");
    const activeNum = state.filterNumber;
    const queryNum = /^\d{1,2}$/.test(state.searchQuery.trim()) ? parseInt(state.searchQuery.trim(), 10) : null;
    const filterNum = activeNum ?? queryNum;

    const filtered = tickets
      .map((t, i) => ({ ticket: t, idx: i + 1 }))
      .filter(({ ticket }) => (filterNum === null ? true : ticket.includes(filterNum)));

    $("ticketsHeading").textContent =
      filterNum !== null
        ? `Bilhetes com ${pad2(filterNum)} (${filtered.length}/${tickets.length})`
        : `Bilhetes Gerados (${tickets.length})`;

    if (!filtered.length) {
      container.innerHTML = `<div class="empty-state">Nenhum bilhete corresponde ao filtro atual.</div>`;
      return;
    }

    container.innerHTML = filtered
      .map(({ ticket, idx }) => {
        const balls = ticket
          .map((d) => `<span class="ball${filterNum === d ? " highlight" : ""}">${pad2(d)}</span>`)
          .join("");
        return `<div class="ticket-row"><span class="ticket-idx">#${idx}</span><div class="ball-group">${balls}</div></div>`;
      })
      .join("");
  }

  $("btnClearFilter").addEventListener("click", () => {
    state.filterNumber = null;
    state.searchQuery = "";
    $("ticketSearch").value = "";
    if (state.audit) renderHeatmap(state.audit.degrees.counts);
    renderTicketsList(state.tickets);
  });

  $("ticketSearch").addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    state.filterNumber = null;
    $("btnClearFilter").classList.toggle("hidden", !state.searchQuery.trim());
    if (state.audit) renderHeatmap(state.audit.degrees.counts);
    renderTicketsList(state.tickets);
  });

  // ---------- Exports ----------
  async function downloadExport(format) {
    if (!state.tickets.length) return;
    try {
      const res = await fetch("/api/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tickets: state.tickets, format, meta: state.meta }),
      });
      if (!res.ok) throw new Error(`Falha ao exportar ${format.toUpperCase()}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `megapack60_apostas.${format}`;
      a.click();
      URL.revokeObjectURL(url);
      showToast(`Arquivo .${format} exportado.`);
    } catch (err) {
      showAlert("genAlert", err.message);
    }
  }

  $("btnExportCsv").addEventListener("click", () => downloadExport("csv"));
  $("btnExportTxt").addEventListener("click", () => downloadExport("txt"));
  $("btnExportJson").addEventListener("click", () => downloadExport("json"));
  $("btnCopyTickets").addEventListener("click", async () => {
    const txt = state.tickets.map((t) => t.map(pad2).join(" ")).join("\n");
    try {
      await navigator.clipboard.writeText(txt);
      showToast("Apostas copiadas para a área de transferência.");
    } catch (_) {
      showToast("Não foi possível acessar a área de transferência.");
    }
  });

  $("btnGenerate").addEventListener("click", generatePortfolio);

  // ---------- Audit View ----------
  function renderAuditView(audit) {
    $("auditPairCount").textContent = fmtInt(audit.total_ticket_pairs);

    $("auditChecksList").innerHTML = audit.checks
      .map(
        (c) => `
        <div class="check-item ${c.passed ? "pass" : "fail"}">
          <span class="check-badge">${c.passed ? "OK" : "FALHA"}</span>
          <div>
            <div class="check-title">${c.label}</div>
            <div class="check-desc">${c.description}</div>
            <div class="check-detail">${c.detail}</div>
          </div>
        </div>`,
      )
      .join("");

    const cov = audit.coverage;
    $("coverageSummaryRow").innerHTML = `
      <div class="coverage-card">
        <span class="lbl">Duplas cobertas</span>
        <span class="val">${fmtInt(cov.pairs_covered)} / ${fmtInt(cov.total_pairs)}</span>
        <span class="sub">${fmtPct(cov.pair_coverage_pct, 2)} · redundância: ${fmtInt(cov.pair_redundancy)}</span>
      </div>
      <div class="coverage-card">
        <span class="lbl">Triplas cobertas</span>
        <span class="val">${fmtInt(cov.triples_covered)} / ${fmtInt(cov.total_triples)}</span>
        <span class="sub">${fmtPct(cov.triple_coverage_pct, 2)} · redundância: ${fmtInt(cov.triple_redundancy)}</span>
      </div>
      <div class="coverage-card">
        <span class="lbl">Quadras cobertas</span>
        <span class="val">${fmtInt(cov.quads_covered ?? 0)} / ${fmtInt(cov.total_quads ?? 487635)}</span>
        <span class="sub">${fmtPct(cov.quad_coverage_pct ?? 0, 4)} · redundância: ${fmtInt(cov.quad_redundancy ?? 0)}</span>
      </div>`;

    // Overlap histogram
    const hist = audit.overlap_histogram;
    const totalPairs = Math.max(1, audit.total_ticket_pairs);
    const maxCnt = Math.max(1, ...Object.values(hist));
    $("overlapChart").innerHTML = [0, 1, 2, 3, 4, 5, 6]
      .map((k) => {
        const cnt = hist[String(k)] || 0;
        const width = (cnt / maxCnt) * 100;
        const pct = (cnt / totalPairs) * 100;
        const cls = k <= 1 ? "ok" : "err";
        return `
          <div class="bar-row compact">
            <span class="bar-label mono">|∩| = ${k}</span>
            <div class="bar-track">
              <div class="bar-fill ${cls}" style="width:${width.toFixed(2)}%"></div>
            </div>
            <span class="bar-val">${fmtInt(cnt)} (${fmtNum(pct, 1)}%)</span>
          </div>`;
      })
      .join("");

    // Degree SVG chart
    const degs = audit.degrees.counts;
    const maxDeg = Math.max(11, ...degs);
    const svgW = 600;
    const svgH = 210;
    const padL = 28;
    const padB = 24;
    const padT = 16;
    const plotW = svgW - padL - 8;
    const plotH = svgH - padT - padB;
    const barW = plotW / 60;
    const yScale = (v) => padT + plotH - (v / maxDeg) * plotH;
    const capY = yScale(11);
    const meanY = yScale(audit.degrees.mean);

    const bars = degs
      .map((d, i) => {
        const x = padL + i * barW + 1;
        const y = yScale(d);
        const h = padT + plotH - y;
        const fill = d > 11 ? "var(--err)" : "var(--accent)";
        return `<rect x="${x.toFixed(2)}" y="${y.toFixed(2)}" width="${Math.max(1, barW - 2).toFixed(2)}" height="${h.toFixed(2)}" fill="${fill}" rx="1.5"><title>Dezena ${pad2(i + 1)}: ${d}</title></rect>`;
      })
      .join("");

    const xTicks = [1, 10, 20, 30, 40, 50, 60]
      .map((n) => `<text x="${(padL + (n - 0.5) * barW).toFixed(1)}" y="${svgH - 6}" text-anchor="middle" fill="var(--text-soft)" font-size="10" font-family="var(--font-mono)">${pad2(n)}</text>`)
      .join("");

    $("degreeStatsLine").textContent =
      `Mín: ${audit.degrees.min} · Máx: ${audit.degrees.max} · Média: ${fmtNum(audit.degrees.mean, 2)} · Desvio padrão: ${fmtNum(audit.degrees.std, 3)} · CV: ${fmtNum(audit.degrees.cv * 100, 2)}%`;

    $("degreeChart").innerHTML = `
      <svg class="degree-svg" viewBox="0 0 ${svgW} ${svgH}" role="img" aria-label="Gráfico de grau por dezena">
        <line x1="${padL}" y1="${capY.toFixed(1)}" x2="${svgW - 8}" y2="${capY.toFixed(1)}" stroke="var(--err)" stroke-dasharray="4 3" stroke-width="1" />
        <text x="${padL + 4}" y="${capY - 4}" fill="var(--err)" font-size="9.5" font-family="var(--font-mono)">teto Johnson = 11</text>
        <line x1="${padL}" y1="${meanY.toFixed(1)}" x2="${svgW - 8}" y2="${meanY.toFixed(1)}" stroke="var(--ok)" stroke-dasharray="3 3" stroke-width="1" />
        <line x1="${padL}" y1="${padT + plotH}" x2="${svgW - 8}" y2="${padT + plotH}" stroke="var(--border)" />
        <text x="${padL - 5}" y="${yScale(0) + 3}" text-anchor="end" fill="var(--text-soft)" font-size="9.5" font-family="var(--font-mono)">0</text>
        <text x="${padL - 5}" y="${yScale(maxDeg) + 4}" text-anchor="end" fill="var(--text-soft)" font-size="9.5" font-family="var(--font-mono)">${maxDeg}</text>
        ${bars}
        ${xTicks}
      </svg>`;

    // Violations table
    const vCard = $("violationsCard");
    if (audit.violations_sample && audit.violations_sample.length > 0) {
      vCard.classList.remove("hidden");
      $("violationsBody").innerHTML = audit.violations_sample
        .map(
          (v) => `
          <tr>
            <td class="mono">#${v.i + 1}</td>
            <td class="mono">#${v.j + 1}</td>
            <td class="mono tag-err">${v.overlap}</td>
            <td class="mono">${v.shared.map(pad2).join(", ")}</td>
          </tr>`,
        )
        .join("");
    } else {
      vCard.classList.add("hidden");
    }
  }

  $("btnAuditCurrent").addEventListener("click", () => {
    if (state.audit) {
      renderAuditView(state.audit);
      showToast("Exibindo auditoria da carteira atual.");
    }
  });

  $("btnAuditRandom").addEventListener("click", async () => {
    const n = state.tickets.length || parseInt($("inputN").value, 10) || 75;
    try {
      const data = await apiJson(`/api/generate-random?n=${n}`, { method: "POST" });
      renderAuditView(data.audit);
      showToast(`Carteira aleatória (${n} apostas) auditada: ${data.audit.violation_count} violações.`);
    } catch (err) {
      showToast(err.message);
    }
  });

  $("btnRunExternalAudit").addEventListener("click", async () => {
    const raw = $("externalTicketsInput").value.trim();
    if (!raw) {
      $("externalAuditMsg").textContent = "Cole ao menos uma aposta.";
      return;
    }
    const lines = raw.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
    const parsed = lines.map((line) =>
      line
        .split(/[\s,;]+/)
        .filter(Boolean)
        .map((tok) => Number(tok)),
    );
    try {
      const audit = await apiJson("/api/audit", {
        method: "POST",
        body: JSON.stringify({ tickets: parsed }),
      });
      renderAuditView(audit);
      $("externalAuditMsg").textContent = audit.valid
        ? `Carteira externa VÁLIDA (${audit.n} apostas, máx. |Aᵢ∩Aⱼ| = ${audit.max_overlap_found}).`
        : `VIOLAÇÃO detectada (${audit.violation_count} pares com |Aᵢ∩Aⱼ| ≥ 2).`;
      showToast("Auditoria externa concluída.");
    } catch (err) {
      $("externalAuditMsg").textContent = err.message;
    }
  });

  // ---------- Monte Carlo Simulation ----------
  async function runSimulation() {
    if (!state.tickets.length) {
      showAlert("simAlert", "Gere uma carteira na aba Gerador antes de simular.");
      return;
    }
    const n_draws = parseInt($("selectDraws").value, 10);
    const rawSeed = $("inputSimSeed").value.trim();
    const seed = rawSeed === "" ? null : parseInt(rawSeed, 10);
    const poolSel = parseInt($("selectClusterPool").value, 10);
    const include_clustered = poolSel > 0;
    const clustered_pool_size = poolSel > 0 ? poolSel : 12;

    showAlert("simAlert", null);
    const btn = $("btnSimulate");
    btn.disabled = true;
    btn.textContent = "Simulando…";

    try {
      const data = await apiJson("/api/simulate", {
        method: "POST",
        body: JSON.stringify({
          tickets: state.tickets,
          n_draws,
          seed,
          include_clustered,
          clustered_pool_size,
        }),
      });
      renderSimulationView(data);
      showToast(`Simulação concluída em ${fmtNum(data.elapsed_ms, 0)} ms.`);
    } catch (err) {
      showAlert("simAlert", err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Executar Simulação";
    }
  }

  function renderSimulationView(data) {
    $("simResultsArea").classList.remove("hidden");
    $("simMetaInfo").innerHTML =
      `<strong>${fmtInt(data.n_draws)}</strong> sorteios × <strong>${data.n_tickets}</strong> apostas · semente <span class="mono">${data.seed}</span> · <span class="mono">${fmtNum(data.elapsed_ms, 1)} ms</span> · teto teórico <span class="mono">${fmtPct(data.theoretical_p_any_prize_pct, 4)}</span>`;

    const order = ["packing", "random", "clustered"].filter((k) => data.portfolios[k]);
    const list = order.map((k) => ({ key: k, ...data.portfolios[k] }));

    const maxProb = Math.max(data.theoretical_p_any_prize_pct, ...list.map((p) => p.empirical_p_any_prize_pct)) * 1.15;
    const refLeft = Math.min(100, (data.theoretical_p_any_prize_pct / maxProb) * 100);

    $("simProbChart").innerHTML = list
      .map((p) => {
        const w = Math.min(100, (p.empirical_p_any_prize_pct / maxProb) * 100);
        const cls = p.key === "packing" ? "ok" : p.key === "random" ? "" : "warn";
        return `
          <div class="bar-row">
            <span class="bar-label" title="${p.label}">${p.label}</span>
            <div class="bar-track">
              <div class="bar-fill ${cls}" style="width:${w.toFixed(2)}%"></div>
              <div class="ref-line" style="left:${refLeft.toFixed(2)}%" title="Teto teórico ${fmtPct(data.theoretical_p_any_prize_pct, 4)}"></div>
            </div>
            <span class="bar-val">${fmtPct(p.empirical_p_any_prize_pct, 3)}</span>
          </div>`;
      })
      .join("") + `<div class="hint" style="margin-top:6px;">Linha vertical = teto teórico exato N × p_prêmio (${fmtPct(data.theoretical_p_any_prize_pct, 4)}).</div>`;

    const maxMulti = Math.max(1, ...list.map((p) => p.draws_multi_prize));
    $("simMultiChart").innerHTML = list
      .map((p) => {
        const w = (p.draws_multi_prize / maxMulti) * 100;
        const cls = p.draws_multi_prize === 0 ? "ok" : "err";
        return `
          <div class="bar-row">
            <span class="bar-label" title="${p.label}">${p.label}</span>
            <div class="bar-track">
              <div class="bar-fill ${cls}" style="width:${w.toFixed(2)}%"></div>
            </div>
            <span class="bar-val">${fmtInt(p.draws_multi_prize)} (${fmtPct(p.multi_prize_rate_pct, 3)})</span>
          </div>`;
      })
      .join("");

    $("simSummaryBody").innerHTML = list
      .map(
        (p) => `
        <tr>
          <td><strong>${p.label}</strong></td>
          <td class="mono ${p.max_overlap <= 1 ? "tag-ok" : "tag-err"}">${p.max_overlap}</td>
          <td class="mono">${fmtPct(p.empirical_p_any_prize_pct, 4)}</td>
          <td class="mono">±${fmtNum(p.ci95_pct, 3)} p.p.</td>
          <td class="mono">${p.empirical_odds ? fmtNum(p.empirical_odds, 2) : "—"}</td>
          <td class="mono">${fmtNum(p.mean_prizes_given_win, 4)}</td>
          <td class="mono">${fmtNum(p.conservation_product, 5)}</td>
          <td class="mono ${p.draws_multi_prize === 0 ? "tag-ok" : "tag-err"}">${fmtInt(p.draws_multi_prize)}</td>
          <td class="mono">${p.max_prizes_single_draw}</td>
          <td class="mono">${fmtInt(p.total_quadras)} / ${fmtInt(p.total_quinas)} / ${fmtInt(p.total_senas)}</td>
          <td class="mono">${fmtNum(p.mean_prizes_per_draw, 4)} / ${fmtNum(p.var_prizes_per_draw, 4)}</td>
        </tr>`,
      )
      .join("");

    $("simHitDistBody").innerHTML = data.portfolios.packing.hit_distribution
      .map((row) => {
        const diff = row.observed_pct - row.theoretical_pct;
        return `
          <tr>
            <td class="mono"><strong>${row.hits}</strong></td>
            <td class="mono">${fmtInt(row.observed_count)}</td>
            <td class="mono">${fmtPct(row.observed_pct, 5)}</td>
            <td class="mono">${fmtPct(row.theoretical_pct, 5)}</td>
            <td class="mono">${diff >= 0 ? "+" : ""}${fmtNum(diff, 5)}</td>
          </tr>`;
      })
      .join("");
  }

  $("btnSimulate").addEventListener("click", runSimulation);

  // ---------- Historical Backtest ----------
  async function runBacktest() {
    if (!state.tickets.length) {
      showAlert("backtestAlert", "Gere uma carteira na aba Gerador antes de rodar o backtest.");
      return;
    }
    const fileInput = $("backtestFileInput");
    const file = fileInput.files && fileInput.files[0];
    if (!file) {
      showAlert("backtestAlert", "Selecione um arquivo .csv ou .xlsx com os sorteios históricos.");
      return;
    }

    showAlert("backtestAlert", null);
    const btn = $("btnRunBacktest");
    btn.disabled = true;
    btn.textContent = "Processando…";

    try {
      const form = new FormData();
      form.append("file", file);
      form.append("tickets_json", JSON.stringify(state.tickets));

      const res = await fetch("/api/backtest", { method: "POST", body: form });
      if (!res.ok) {
        let detail = `Erro HTTP ${res.status}`;
        try {
          const body = await res.json();
          detail = body.detail || detail;
        } catch (_) {}
        throw new Error(detail);
      }
      const data = await res.json();
      renderBacktestView(data, file.name);
      showToast(`Backtest concluído em ${fmtInt(data.n_draws)} concursos.`);
    } catch (err) {
      showAlert("backtestAlert", err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Executar Backtest";
    }
  }

  function renderBacktestView(data, filename) {
    $("backtestResultsArea").classList.remove("hidden");
    $("backtestMetaInfo").innerHTML =
      `Arquivo: <strong>${filename}</strong> · <strong>${fmtInt(data.n_draws)}</strong> concursos avaliados contra <strong>${data.n_tickets}</strong> apostas.`;

    $("btDraws").textContent = fmtInt(data.n_draws);
    $("btRange").textContent = `Conc. ${data.first_contest} → ${data.last_contest}`;
    $("btPrizes").textContent = `${data.total_quadras} / ${data.total_quinas} / ${data.total_senas}`;
    $("btTotalPrizes").textContent = `Total de prêmios: ${data.total_prizes}`;

    const btMax = $("btMaxSim");
    btMax.textContent = String(data.max_prizes_single_draw);
    btMax.className = `kpi-value mono ${data.exclusivity_confirmed ? "ok" : "err"}`;
    $("btExclSub").textContent = data.exclusivity_confirmed
      ? "0 concursos com >1 prêmio"
      : `${data.draws_multi_prize} concurso(s) multipremiado(s)`;

    $("btWinDraws").textContent = fmtInt(data.draws_with_any_prize);
    $("btWinRate").textContent = fmtPct(data.empirical_p_any_prize_pct, 4);

    const chi = data.chi_square;
    $("btChi2").textContent = fmtNum(chi.chi2_corrected, 2);
    $("btPValue").textContent = `p = ${fmtNum(chi.p_value, 4)} (df = ${chi.df})`;
    $("btChi2Note").textContent =
      `χ² bruto = ${fmtNum(chi.raw_chi2, 2)} · fator 59/54 = ${fmtNum(chi.correction_factor, 4)} · média esperada = ${fmtNum(chi.expected_per_number, 2)} (±2σ: ${fmtNum(chi.expected_per_number - 2 * chi.std_per_number, 1)} a ${fmtNum(chi.expected_per_number + 2 * chi.std_per_number, 1)}) · mín: dez. ${pad2(chi.min_number)} (${chi.min_count}) · máx: dez. ${pad2(chi.max_number)} (${chi.max_count}). ${chi.note}`;

    // Observed frequency chart vs expected & +-2 sigma band
    const obs = chi.observed_counts;
    const maxObs = Math.max(...obs, chi.expected_per_number + 2.5 * chi.std_per_number);
    const minObs = Math.max(0, Math.min(...obs, chi.expected_per_number - 2.5 * chi.std_per_number));
    const span = Math.max(1, maxObs - minObs);
    const svgW = 900;
    const svgH = 220;
    const padL = 36;
    const padB = 24;
    const padT = 16;
    const plotW = svgW - padL - 10;
    const plotH = svgH - padT - padB;
    const barW = plotW / 60;
    const yScale = (v) => padT + plotH - ((v - minObs) / span) * plotH;
    const yMean = yScale(chi.expected_per_number);
    const yLo = yScale(chi.expected_per_number - 2 * chi.std_per_number);
    const yHi = yScale(chi.expected_per_number + 2 * chi.std_per_number);

    const bars = obs
      .map((cnt, i) => {
        const x = padL + i * barW + 1;
        const y = yScale(cnt);
        const h = Math.max(1, padT + plotH - y);
        const outside = Math.abs(cnt - chi.expected_per_number) > 2 * chi.std_per_number;
        const fill = outside ? "var(--warn)" : "var(--accent)";
        return `<rect x="${x.toFixed(2)}" y="${y.toFixed(2)}" width="${Math.max(1, barW - 2).toFixed(2)}" height="${h.toFixed(2)}" fill="${fill}" rx="1.5"><title>Dezena ${pad2(i + 1)}: ${cnt}</title></rect>`;
      })
      .join("");

    const xTicks = [1, 10, 20, 30, 40, 50, 60]
      .map((n) => `<text x="${(padL + (n - 0.5) * barW).toFixed(1)}" y="${svgH - 6}" text-anchor="middle" fill="var(--text-soft)" font-size="10" font-family="var(--font-mono)">${pad2(n)}</text>`)
      .join("");

    $("btFreqChart").innerHTML = `
      <svg class="degree-svg" viewBox="0 0 ${svgW} ${svgH}" role="img" aria-label="Frequência histórica das 60 dezenas">
        <rect x="${padL}" y="${yHi.toFixed(1)}" width="${plotW}" height="${Math.max(1, yLo - yHi).toFixed(1)}" fill="var(--ok-bg)" />
        <line x1="${padL}" y1="${yMean.toFixed(1)}" x2="${svgW - 10}" y2="${yMean.toFixed(1)}" stroke="var(--ok)" stroke-dasharray="4 3" stroke-width="1.2" />
        <text x="${padL - 5}" y="${yMean.toFixed(1)}" text-anchor="end" fill="var(--ok)" font-size="9.5" font-family="var(--font-mono)">μ</text>
        <text x="${padL - 5}" y="${yScale(maxObs) + 6}" text-anchor="end" fill="var(--text-soft)" font-size="9.5" font-family="var(--font-mono)">${Math.round(maxObs)}</text>
        <text x="${padL - 5}" y="${yScale(minObs) + 3}" text-anchor="end" fill="var(--text-soft)" font-size="9.5" font-family="var(--font-mono)">${Math.round(minObs)}</text>
        ${bars}
        ${xTicks}
      </svg>`;

    const empty = $("btWinningEmpty");
    const wrap = $("btWinningTableWrap");
    if (!data.winning_draws.length) {
      empty.classList.remove("hidden");
      wrap.classList.add("hidden");
    } else {
      empty.classList.add("hidden");
      wrap.classList.remove("hidden");
      $("btWinningBody").innerHTML = data.winning_draws
        .map((w) => {
          const matchText = w.matches
            .map((m) => `Jogo #${m.ticket_index} (${m.hits} pts)`)
            .join(", ");
          return `
            <tr>
              <td class="mono"><strong>${w.contest}</strong></td>
              <td class="mono">${w.date || "—"}</td>
              <td class="mono">${w.numbers.map(pad2).join(" - ")}</td>
              <td class="mono ${w.prize_count > 1 ? "tag-err" : "tag-ok"}">${w.prize_count}</td>
              <td class="mono">${matchText}</td>
            </tr>`;
        })
        .join("");
    }
  }

  $("btnRunBacktest").addEventListener("click", runBacktest);

  // ---------- Printable 6x10 Slips ----------
  function renderSlipsView(tickets, meta) {
    const grid = $("slipsGrid");
    if (!tickets.length) {
      grid.innerHTML = `<div class="empty-state">Gere uma carteira na aba <strong>Gerador</strong> para visualizar os volantes.</div>`;
      return;
    }
    const singletons = new Set(meta?.singletons_placed || []);
    const owners = meta?.singleton_owners || {};
    const concGroups = (meta?.singleton_groups_placed || []).filter((g) => g.mode === "concentrado");
    const getOwners = (num) => owners[num] || owners[String(num)] || [];

    grid.innerHTML = tickets
      .map((t, idx) => {
        const set = new Set(t);
        const ticketSingletons = t.filter((n) => singletons.has(n));
        const hasSingleton = ticketSingletons.length > 0;
        const anchorNames = concGroups
          .filter((g) => g.numbers.length > 0 && g.numbers.every((num) => set.has(num)))
          .map((g) => g.name || "grupo");
        const isAnchor = anchorNames.length > 0;

        const cells = Array.from({ length: 60 }, (_, i) => {
          const num = i + 1;
          const isSingleton = set.has(num) && singletons.has(num);
          const ownerList = isSingleton ? getOwners(num) : [];
          const tip = isSingleton
            ? ownerList.length
              ? `Prioridade: ${ownerList.join(", ")}`
              : "Dezena priorizada"
            : "";
          const cls = isSingleton ? " marked singleton" : set.has(num) ? " marked" : "";
          return `<span class="slip-cell${cls}" title="${escapeHtml(tip)}">${pad2(num)}</span>`;
        }).join("");

        let badge = "";
        if (isAnchor) {
          badge = `<span class="singleton-badge" title="Bilhete-âncora concentrado de ${escapeHtml(anchorNames.join(", "))}">★ âncora ${escapeHtml(anchorNames.join("+"))}</span>`;
        } else if (hasSingleton) {
          const summary = ticketSingletons
            .map((n) => {
              const o = getOwners(n);
              return o.length ? `${pad2(n)}(${o.join("+")})` : pad2(n);
            })
            .join(", ");
          const shortBadge =
            ticketSingletons.length <= 2
              ? `★ ${escapeHtml(summary)}`
              : `★ ${ticketSingletons.length} prior.`;
          badge = `<span class="singleton-badge" title="${escapeHtml(summary)}">${shortBadge}</span>`;
        }
        return `
          <div class="slip-card${hasSingleton ? " has-singleton" : ""}">
            <div class="slip-head">
              <strong>Jogo ${pad2(idx + 1)}</strong>
              <span>${t.map(pad2).join(" - ")}</span>
              ${badge}
            </div>
            <div class="slip-matrix">${cells}</div>
          </div>`;
      })
      .join("");
  }

  $("btnPrintSlips").addEventListener("click", () => window.print());
  $("btnSlipExportTxt").addEventListener("click", () => downloadExport("txt"));
  $("btnSlipExportCsv").addEventListener("click", () => downloadExport("csv"));
  $("btnSlipExportJson").addEventListener("click", () => downloadExport("json"));

  // ---------- Theory View ----------
  async function loadTheory() {
    const t = await apiJson("/api/theory?n=75");
    state.theory = t;

    const bounds = [
      ["Universo V", `1 .. ${t.universe_size}`],
      ["Tamanho do bilhete k", t.ticket_size],
      ["Força do empacotamento t", `${t.strength} (|Aᵢ ∩ Aⱼ| ≤ ${t.max_overlap})`],
      ["Total de combinações C(60,6)", fmtInt(t.total_combinations)],
      ["Total de pares C(60,2)", fmtInt(t.total_pairs)],
      ["Total de triplas C(60,3)", fmtInt(t.total_triples)],
      ["Grau máx. por dezena ⌊59/5⌋", t.max_element_degree],
      ["Cota simples de pares ⌊1770/15⌋", t.simple_pair_bound],
      ["Cota superior de Johnson D(2,6,60)", `≤ ${t.johnson_bound}`],
      ["Teto P(≥1 prêmio) para N=75", `${fmtPct(t.portfolio.p_any_prize_packing_pct, 4)} (1 em ${fmtNum(t.portfolio.odds_any_prize_packing, 2)})`],
    ];

    $("theoryBoundsTable").innerHTML = `<div class="kv-list">${bounds
      .map(([k, v]) => `<div class="kv-row"><span>${k}</span><span>${v}</span></div>`)
      .join("")}</div>`;

    const hitLabels = { 6: "6 (Sena)", 5: "5 (Quina)", 4: "4 (Quadra)", 3: "3", 2: "2", 1: "1", 0: "0" };
    $("theoryHitTableBody").innerHTML = [6, 5, 4, 3, 2, 1, 0]
      .map((h) => {
        const count = t.single_ticket.hit_counts[String(h)];
        const prob = count / t.total_combinations;
        return `
          <tr>
            <td class="mono"><strong>${hitLabels[h]}</strong></td>
            <td class="mono">${fmtInt(count)}</td>
            <td class="mono">${fmtPct(prob * 100, 6)}</td>
            <td class="mono">${fmtNum(t.total_combinations / count, 2)}</td>
          </tr>`;
      })
      .join("") + `
      <tr style="font-weight:700;background:var(--bg-subtle);">
        <td class="mono">≥ 4 (Total)</td>
        <td class="mono">${fmtInt(t.single_ticket.prize_combinations)}</td>
        <td class="mono">${fmtPct(t.single_ticket.p_prize * 100, 6)}</td>
        <td class="mono">${fmtNum(t.single_ticket.odds_prize, 2)}</td>
      </tr>`;
  }

  // ---------- Dia de Sorte (DiaPack 31) ----------
  const dsState = { tickets: [], months: [], meta: null };

  async function generateDiaDeSorte() {
    const n = parseInt($("dsInputN").value, 10);
    const ovRaw = $("dsSelectOv").value;
    const max_overlap = ovRaw === "auto" ? null : parseInt(ovRaw, 10);
    const seedRaw = $("dsInputSeed").value.trim();
    const seed = seedRaw === "" ? null : parseInt(seedRaw, 10);

    showAlert("dsAlert", null);
    const btn = $("btnDsGenerate");
    btn.disabled = true;
    btn.textContent = "Gerando…";

    try {
      const data = await apiJson("/api/diadesorte/generate", {
        method: "POST",
        body: JSON.stringify({ n, max_overlap, seed, time_budget_s: 10.0 }),
      });
      dsState.tickets = data.tickets;
      dsState.months = data.months;
      dsState.meta = data.meta;
      renderDiaDeSorte(data);
      $("btnDsBacktest").disabled = false;
      $("btnDsSimulate").disabled = false;
      showToast(`Dia de Sorte: ${data.meta.achieved_n} jogos gerados (${data.meta.elapsed_ms.toFixed(0)} ms).`);
    } catch (err) {
      showAlert("dsAlert", err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Gerar Dia de Sorte";
    }
  }

  function renderDiaDeSorte(data) {
    $("dsResultsArea").classList.remove("hidden");
    const a = data.audit;
    const m = data.meta;
    $("dsMetaInfo").innerHTML =
      `<strong>${m.achieved_n}</strong> jogos · |Aᵢ∩Aⱼ| ≤ <strong>${m.max_overlap_target}</strong> · semente <span class="mono">${m.seed}</span> · <span class="mono">${fmtNum(m.elapsed_ms, 1)} ms</span> · ${m.restarts} reinício(s)`;

    const st = $("dsKpiStatus");
    st.textContent = a.valid ? "VÁLIDO" : "VIOLAÇÃO";
    st.className = `kpi-value mono ${a.valid ? "ok" : "err"}`;
    $("dsKpiOv").textContent = `Máx. |Aᵢ∩Aⱼ|: ${a.max_overlap_found} (${a.violation_count} viol.)`;
    $("dsKpiCost").textContent = `R$ ${fmtNum(a.total_cost, 2)}`;
    $("dsKpiProb").textContent = `${fmtNum(a.collision_analysis.p_any_prize_lower_pct, 2)}%–${fmtNum(a.collision_analysis.p_any_prize_upper_pct, 2)}%`;
    $("dsKpiCollision").textContent = `Colisões par-a-par: ${fmtInt(a.collision_analysis.sum_pair_collision_draws)} sort.`;
    $("dsKpiPairs").textContent = fmtPct(a.coverage.pair_coverage_pct, 2);
    $("dsKpiPairsSub").textContent = `${a.coverage.pairs_covered} / ${a.coverage.total_pairs} pares`;
    $("dsKpiMonths").textContent = `${a.months.distinct_months} / 12`;
    $("dsKpiMonthsSub").textContent = a.months.guaranteed_month_hit
      ? "100% chance de 1 Mês/sorteio"
      : `${a.months.distinct_months}/12 chance de Mês/sorteio`;

    $("dsTicketsContainer").innerHTML = data.tickets
      .map((t, i) => {
        const balls = t.map((d) => `<span class="ball">${pad2(d)}</span>`).join("");
        const month = data.months[i] || "";
        return `<div class="ticket-row"><span class="ticket-idx">#${i + 1}</span><div class="ball-group">${balls}</div><span class="status-pill" style="margin-left:auto;">${month}</span></div>`;
      })
      .join("");
  }

  async function runDsBacktest() {
    if (!dsState.tickets.length) return;
    const btn = $("btnDsBacktest");
    btn.disabled = true;
    btn.textContent = "Conferindo…";
    try {
      const bt = await apiJson("/api/diadesorte/backtest", {
        method: "POST",
        body: JSON.stringify({ tickets: dsState.tickets, months: dsState.months }),
      });
      $("dsBacktestCard").classList.remove("hidden");
      $("dsBtSummary").textContent =
        `Concursos ${bt.first_contest}..${bt.last_contest} (${bt.first_date} → ${bt.last_date}) · ${bt.draws_with_number_prize} concursos com prêmio 4+ (${fmtNum(bt.empirical_p_number_prize_pct, 2)}%) · máx. simultâneo: ${bt.max_number_prizes_single_draw}.`;
      $("dsBtBody").innerHTML = `
        <tr>
          <td class="mono">${fmtInt(bt.hits_4)}</td>
          <td class="mono">${fmtInt(bt.hits_5)}</td>
          <td class="mono">${fmtInt(bt.hits_6)}</td>
          <td class="mono">${fmtInt(bt.hits_7)}</td>
          <td class="mono">${fmtInt(bt.month_hits)}</td>
          <td class="mono">${fmtInt(bt.draws_multi_number_prize)}</td>
          <td class="mono">R$ ${fmtNum(bt.total_cost_brl, 2)}</td>
          <td class="mono">R$ ${fmtNum(bt.fixed_return_brl, 2)} (${fmtNum(bt.fixed_recovery_pct, 1)}%)</td>
          <td class="mono">${fmtNum(bt.chi_square.chi2_corrected, 2)} (p=${fmtNum(bt.chi_square.p_value, 4)})</td>
        </tr>`;
      showToast("Backtest do Dia de Sorte concluído.");
    } catch (err) {
      showAlert("dsAlert", err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Backtest (1.383 conc.)";
    }
  }

  async function runDsSimulate() {
    if (!dsState.tickets.length) return;
    const btn = $("btnDsSimulate");
    btn.disabled = true;
    btn.textContent = "Simulando…";
    try {
      const mc = await apiJson("/api/diadesorte/simulate", {
        method: "POST",
        body: JSON.stringify({ tickets: dsState.tickets, n_draws: 50000 }),
      });
      $("dsSimCard").classList.remove("hidden");
      $("dsSimBody").innerHTML = ["packing", "random"]
        .map((k) => mc.portfolios[k])
        .map(
          (p) => `
          <tr>
            <td><strong>${p.label}</strong></td>
            <td class="mono">${fmtNum(p.empirical_p_any_prize_pct, 3)}%</td>
            <td class="mono">${p.empirical_odds ? fmtNum(p.empirical_odds, 2) : "—"}</td>
            <td class="mono">${fmtNum(p.mean_prizes_given_win, 4)}</td>
            <td class="mono">${fmtInt(p.draws_multi_prize)}</td>
            <td class="mono">${p.max_prizes_single_draw}</td>
            <td class="mono">${fmtInt(p.hits_4)} / ${fmtInt(p.hits_5)} / ${fmtInt(p.hits_6)} / ${fmtInt(p.hits_7)}</td>
          </tr>`,
        )
        .join("");
      showToast("Simulação Dia de Sorte concluída.");
    } catch (err) {
      showAlert("dsAlert", err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Monte Carlo (50k)";
    }
  }

  $("btnDsGenerate").addEventListener("click", generateDiaDeSorte);
  $("btnDsBacktest").addEventListener("click", runDsBacktest);
  $("btnDsSimulate").addEventListener("click", runDsSimulate);

  // ---------- Boot ----------
  loadTheory().catch(() => {});
  generatePortfolio();
})();
