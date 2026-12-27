// BillHawk Frontend Controller (Vanilla ES Module, zero build step)
// Uses relative /api/* paths so local dev and Vercel prod work identically.

const MAX_UPLOAD_BYTES = 4 * 1024 * 1024; // 4 MB limit
const GAUGE_CIRCUMFERENCE = 2 * Math.PI * 26;

const state = {
  samples: [],
  selectedSampleId: null,
  selectedFile: null,
  inputMode: "upload", // "upload" | "paste"
  isRunning: false,
  report: null,
  activeFilter: "ALL",
  eventCount: 0,
  agentStartTimes: {},
};

const el = (id) => document.getElementById(id);

function escapeHtml(value) {
  const str = String(value ?? "");
  return str
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatINR(amount) {
  const num = Number(amount || 0);
  return `₹${Math.round(num).toLocaleString("en-IN")}`;
}

function showError(title, message) {
  el("errorTitle").textContent = title;
  el("errorMessage").textContent = message;
  el("errorBanner").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function hideError() {
  el("errorBanner").classList.add("hidden");
}

function refreshIcons() {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }
}

async function checkHealth() {
  const badge = el("healthBadge");
  try {
    const res = await fetch("/api/health");
    if (!res.ok) throw new Error("Health check failed");
    const data = await res.json();
    if (data.groq_configured) {
      badge.innerHTML = `<span class="w-2 h-2 rounded-full bg-emerald-500"></span>API Ready`;
      badge.className = "hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-emerald-50 text-emerald-700 border border-emerald-200";
    } else {
      badge.innerHTML = `<span class="w-2 h-2 rounded-full bg-amber-500"></span>GROQ_API_KEY missing`;
      badge.className = "hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-amber-50 text-amber-700 border border-amber-200";
    }
  } catch {
    badge.innerHTML = `<span class="w-2 h-2 rounded-full bg-rose-500"></span>API Offline`;
    badge.className = "hidden md:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium bg-rose-50 text-rose-700 border border-rose-200";
  }
}

function sampleIcon(billType) {
  if (billType === "utility") return "zap";
  if (billType === "lab") return "flask-conical";
  return "hospital";
}

function renderSamples() {
  const grid = el("samplesGrid");
  if (!state.samples.length) {
    grid.innerHTML = `<p class="text-xs text-slate-500">No demo samples loaded.</p>`;
    return;
  }

  grid.innerHTML = state.samples
    .map((s) => {
      const selectedClass = state.selectedSampleId === s.id ? "selected" : "";
      const tagsHtml = (s.tags || [])
        .slice(0, 3)
        .map(
          (tag) =>
            `<span class="px-1.5 py-0.5 rounded text-[10px] font-medium bg-slate-100 text-slate-600">${escapeHtml(tag)}</span>`
        )
        .join("");

      return `
        <button type="button" data-sample-id="${escapeHtml(s.id)}"
          class="sample-card ${selectedClass} w-full text-left p-3 rounded-xl border border-slate-200 bg-white hover:border-brand-300 hover:bg-brand-50/30 transition flex items-start gap-3">
          <div class="w-9 h-9 rounded-lg bg-brand-50 text-brand-600 flex items-center justify-center shrink-0 mt-0.5">
            <i data-lucide="${sampleIcon(s.bill_type)}" class="w-4 h-4"></i>
          </div>
          <div class="flex-1 min-w-0">
            <div class="flex items-center justify-between gap-2">
              <span class="text-xs font-bold text-slate-900 truncate">${escapeHtml(s.title)}</span>
              <span class="text-xs font-extrabold text-brand-700 shrink-0 tabular-nums">${escapeHtml(s.total_display)}</span>
            </div>
            <p class="text-[11px] text-slate-500 truncate">${escapeHtml(s.subtitle)}</p>
            <div class="flex flex-wrap gap-1 mt-1.5">${tagsHtml}</div>
          </div>
        </button>`;
    })
    .join("");

  grid.querySelectorAll(".sample-card").forEach((btn) => {
    btn.addEventListener("click", () => {
      const id = btn.getAttribute("data-sample-id");
      state.selectedSampleId = id;
      state.selectedFile = null;
      el("fileInput").value = "";
      el("selectedFileChip").classList.add("hidden");
      el("rawTextInput").value = "";
      renderSamples();
      hideError();
    });
  });

  refreshIcons();
}

async function loadSamples() {
  try {
    const res = await fetch("/api/samples");
    if (!res.ok) throw new Error("Failed to load sample bills");
    const data = await res.json();
    state.samples = data.samples || [];
    renderSamples();
  } catch (err) {
    el("samplesGrid").innerHTML = `<p class="text-xs text-rose-600">${escapeHtml(err.message)}</p>`;
  }
}

function switchTab(mode) {
  state.inputMode = mode;
  const uploadBtn = el("tabUpload");
  const pasteBtn = el("tabPaste");
  const uploadPanel = el("uploadPanel");
  const pastePanel = el("pastePanel");

  if (mode === "upload") {
    uploadBtn.className = "py-1.5 px-3 rounded-lg text-xs font-semibold transition bg-white text-slate-900 shadow-sm flex items-center justify-center gap-1.5";
    pasteBtn.className = "py-1.5 px-3 rounded-lg text-xs font-semibold transition text-slate-600 hover:text-slate-900 flex items-center justify-center gap-1.5";
    uploadPanel.classList.remove("hidden");
    pastePanel.classList.add("hidden");
  } else {
    pasteBtn.className = "py-1.5 px-3 rounded-lg text-xs font-semibold transition bg-white text-slate-900 shadow-sm flex items-center justify-center gap-1.5";
    uploadBtn.className = "py-1.5 px-3 rounded-lg text-xs font-semibold transition text-slate-600 hover:text-slate-900 flex items-center justify-center gap-1.5";
    pastePanel.classList.remove("hidden");
    uploadPanel.classList.add("hidden");
  }
}

function handleSelectedFile(file) {
  if (!file) return;
  if (file.size > MAX_UPLOAD_BYTES) {
    showError(
      "File Too Large (4 MB Limit)",
      `"${file.name}" is ${(file.size / (1024 * 1024)).toFixed(2)} MB. Please upload a file under 4 MB.`
    );
    el("fileInput").value = "";
    return;
  }
  hideError();
  state.selectedFile = file;
  state.selectedSampleId = null;
  renderSamples();
  el("selectedFileName").textContent = file.name;
  el("selectedFileSize").textContent = `(${(file.size / 1024).toFixed(0)} KB)`;
  el("selectedFileChip").classList.remove("hidden");
}

function resetPipelineUI() {
  const nodes = [
    "document_ocr",
    "extractor_agent",
    "math_auditor_agent",
    "benchmark_agent",
    "strategist_agent",
  ];
  nodes.forEach((id) => {
    const node = el(`node-${id}`);
    if (!node) return;
    node.classList.remove("running", "completed", "error");
    const badge = node.querySelector(".node-badge");
    if (badge) badge.textContent = "Waiting";
  });
  state.eventCount = 0;
  state.agentStartTimes = {};
  el("eventCountBadge").textContent = "0 events";
  el("eventFeed").innerHTML = "";
}

function setPipelineStatus(label, variant) {
  const badge = el("pipelineStatusBadge");
  if (variant === "running") {
    badge.className = "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-brand-50 text-brand-700 border border-brand-200";
    badge.innerHTML = `<span class="w-2 h-2 rounded-full bg-brand-600 animate-ping"></span>${escapeHtml(label)}`;
  } else if (variant === "completed") {
    badge.className = "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200";
    badge.innerHTML = `<span class="w-2 h-2 rounded-full bg-emerald-500"></span>${escapeHtml(label)}`;
  } else if (variant === "error") {
    badge.className = "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200";
    badge.innerHTML = `<span class="w-2 h-2 rounded-full bg-rose-500"></span>${escapeHtml(label)}`;
  } else {
    badge.className = "inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-600";
    badge.innerHTML = `<span class="w-2 h-2 rounded-full bg-slate-400"></span>${escapeHtml(label)}`;
  }
}

function appendFeedLine(event) {
  state.eventCount += 1;
  el("eventCountBadge").textContent = `${state.eventCount} events`;

  const feed = el("eventFeed");
  const iconMap = {
    agent_start: "▶",
    tool_call: "⚡",
    tool_result: "✓",
    agent_complete: "✅",
    final_result: "🏁",
    error: "✖",
  };
  const colorMap = {
    agent_start: "text-indigo-300",
    tool_call: "text-amber-300",
    tool_result: "text-emerald-300",
    agent_complete: "text-emerald-400",
    final_result: "text-cyan-300 font-semibold",
    error: "text-rose-400 font-semibold",
  };

  const row = document.createElement("div");
  row.className = "flex items-start gap-2 leading-snug";
  row.innerHTML = `
    <span class="${colorMap[event.type] || "text-slate-300"} shrink-0">${iconMap[event.type] || "•"}</span>
    <div class="min-w-0">
      <span class="text-slate-400">[${escapeHtml(event.agent)}]</span>
      <span class="${colorMap[event.type] || "text-slate-200"}"> ${escapeHtml(event.title)}</span>
      ${event.detail ? `<p class="text-[11px] text-slate-400 truncate max-w-xl">${escapeHtml(event.detail)}</p>` : ""}
    </div>`;
  feed.appendChild(row);
  feed.scrollTop = feed.scrollHeight;
}

function handleSSEEvent(event) {
  appendFeedLine(event);

  const node = el(`node-${event.agent}`);
  if (node) {
    const badge = node.querySelector(".node-badge");
    const detail = node.querySelector(".node-detail");

    if (event.type === "agent_start") {
      node.classList.remove("completed", "error");
      node.classList.add("running");
      state.agentStartTimes[event.agent] = performance.now();
      if (badge) badge.textContent = "Running…";
      if (detail && event.detail) detail.textContent = event.detail;
    } else if (event.type === "tool_call" || event.type === "tool_result") {
      if (detail && event.title) detail.textContent = event.title;
    } else if (event.type === "agent_complete") {
      node.classList.remove("running", "error");
      node.classList.add("completed");
      const started = state.agentStartTimes[event.agent];
      const elapsed = started ? `${((performance.now() - started) / 1000).toFixed(1)}s` : "Done";
      if (badge) badge.textContent = elapsed;
      if (detail && event.detail) detail.textContent = event.detail;
    } else if (event.type === "error") {
      node.classList.remove("running", "completed");
      node.classList.add("error");
      if (badge) badge.textContent = "Error";
    }
  }

  if (event.type === "error") {
    setPipelineStatus("Error", "error");
    showError(event.title || "Audit Failed", event.detail || "Unexpected pipeline error.");
  }

  if (event.type === "final_result" && event.payload) {
    setPipelineStatus("Complete", "completed");
    state.report = event.payload;
    renderResults(event.payload);
  }
}

function animateNumber(element, target, formatter = formatINR, duration = 850) {
  const start = performance.now();
  const tick = (now) => {
    const progress = Math.min((now - start) / duration, 1);
    const eased = 1 - Math.pow(1 - progress, 3);
    element.textContent = formatter(target * eased);
    if (progress < 1) requestAnimationFrame(tick);
    else element.textContent = formatter(target);
  };
  requestAnimationFrame(tick);
}

function statusPillHtml(status) {
  if (status === "OVERCHARGED") {
    return `<span class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-rose-50 text-rose-700 border border-rose-200">Overcharged</span>`;
  }
  if (status === "WARNING") {
    return `<span class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-amber-50 text-amber-700 border border-amber-200">Warning</span>`;
  }
  return `<span class="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">Fair</span>`;
}

function renderLedgerRows() {
  const tbody = el("ledgerBody");
  const items = (state.report?.audited_items || []).filter(
    (item) => state.activeFilter === "ALL" || item.status === state.activeFilter
  );

  if (!items.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="px-5 py-8 text-center text-xs text-slate-400">No items match this filter.</td></tr>`;
    return;
  }

  tbody.innerHTML = items
    .map((item, idx) => {
      const diff = Number(item.overcharge_amount || 0);
      const diffClass = diff > 0 ? "text-rose-600 font-bold" : "text-slate-400";
      const diffText = diff > 0 ? `+${formatINR(diff)}` : "—";
      const rowBg = item.status === "OVERCHARGED" ? "hover:bg-rose-50/40" : item.status === "WARNING" ? "hover:bg-amber-50/40" : "hover:bg-slate-50";

      return `
        <tr class="ledger-row cursor-pointer transition ${rowBg}" data-row-idx="${idx}">
          <td class="px-5 py-3.5">
            <p class="font-semibold text-slate-900 text-xs sm:text-sm">${escapeHtml(item.description)}</p>
            <p class="text-[11px] text-slate-500 mt-0.5 line-clamp-1">${escapeHtml(item.flag_reason || "")}</p>
          </td>
          <td class="px-4 py-3.5 text-right text-xs text-slate-600 tabular-nums whitespace-nowrap">
            ${escapeHtml(item.quantity)} × ${formatINR(item.unit_price)}
          </td>
          <td class="px-4 py-3.5 text-right font-semibold text-slate-900 text-xs sm:text-sm tabular-nums whitespace-nowrap">
            ${formatINR(item.billed_amount)}
          </td>
          <td class="px-4 py-3.5 text-right text-slate-600 text-xs sm:text-sm tabular-nums whitespace-nowrap">
            ${formatINR(item.fair_estimate)}
          </td>
          <td class="px-4 py-3.5 text-right text-xs sm:text-sm tabular-nums whitespace-nowrap ${diffClass}">
            ${diffText}
          </td>
          <td class="px-5 py-3.5 text-center whitespace-nowrap">
            ${statusPillHtml(item.status)}
          </td>
        </tr>
        <tr class="hidden bg-slate-50/80" id="ledger-detail-${idx}">
          <td colspan="6" class="px-5 py-3 text-xs text-slate-700">
            <div class="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <p><strong class="text-slate-900">Audit Reason:</strong> ${escapeHtml(item.flag_reason || "Matches expected norms.")}</p>
              ${item.evidence_source ? `<span class="text-[11px] px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-600 shrink-0">${escapeHtml(item.evidence_source)}</span>` : ""}
            </div>
          </td>
        </tr>`;
    })
    .join("");

  tbody.querySelectorAll(".ledger-row").forEach((row) => {
    row.addEventListener("click", () => {
      const idx = row.getAttribute("data-row-idx");
      const detailRow = el(`ledger-detail-${idx}`);
      if (detailRow) detailRow.classList.toggle("hidden");
    });
  });
}

function renderResults(report) {
  const s = report.summary || {};
  el("resultsSection").classList.remove("hidden");
  el("resetBtn").classList.remove("hidden");

  el("resultBillTypePill").textContent = report.bill_type || "Bill";
  el("resultVendorName").textContent = report.vendor_name || "Audited Bill";
  el("resultBillMeta").textContent = report.bill_date ? `Invoice Date: ${report.bill_date} · Currency: ${report.currency || "INR"}` : `Currency: ${report.currency || "INR"}`;

  const riskPill = el("resultRiskPill");
  const risk = s.risk_level || "LOW";
  if (risk === "HIGH") {
    riskPill.className = "px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wider bg-rose-100 text-rose-800";
    riskPill.textContent = "HIGH OVERCHARGE RISK";
  } else if (risk === "MEDIUM") {
    riskPill.className = "px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wider bg-amber-100 text-amber-800";
    riskPill.textContent = "MEDIUM RISK";
  } else {
    riskPill.className = "px-2.5 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wider bg-emerald-100 text-emerald-800";
    riskPill.textContent = "LOW RISK";
  }

  const totalBilled = Number(s.total_billed || 0);
  const fairTotal = Number(s.estimated_fair_total || 0);
  const savings = Number(s.potential_savings || 0);
  const savingsPct = totalBilled > 0 ? ((savings / totalBilled) * 100).toFixed(1) : "0.0";
  const score = Math.max(0, Math.min(100, Number(s.fairness_score || 0)));

  animateNumber(el("kpiTotalBilled"), totalBilled);
  animateNumber(el("kpiFairTotal"), fairTotal);
  animateNumber(el("kpiSavings"), savings);
  el("kpiSavingsPct").textContent = `${savingsPct}% of total bill`;

  // Fairness Score SVG gauge
  const circle = el("fairnessGaugeCircle");
  const offset = GAUGE_CIRCUMFERENCE * (1 - score / 100);
  circle.style.strokeDashoffset = String(offset);
  circle.style.stroke = score >= 75 ? "#059669" : score >= 50 ? "#d97706" : "#e11d48";
  animateNumber(el("kpiFairnessScore"), score, (v) => String(Math.round(v)), 750);
  el("kpiFairnessLabel").textContent =
    score >= 75 ? "Fairly Billed" : score >= 50 ? "Needs Review" : "Heavily Overcharged";

  el("resultVerdict").textContent = s.executive_verdict || "";

  state.activeFilter = "ALL";
  document.querySelectorAll(".filter-pill").forEach((pill) => {
    pill.classList.toggle("active", pill.getAttribute("data-filter") === "ALL");
  });
  renderLedgerRows();

  const letter = report.dispute_letter || "";
  el("disputeLetterText").textContent = letter;
  const subject = encodeURIComponent(`Billing Audit & Refund Request — ${report.vendor_name || "Invoice"}`);
  const body = encodeURIComponent(letter.slice(0, 1800));
  el("mailtoLetterBtn").href = `mailto:?subject=${subject}&body=${body}`;

  refreshIcons();
  el("resultsSection").scrollIntoView({ behavior: "smooth", block: "start" });
}

async function runAudit() {
  if (state.isRunning) return;
  hideError();

  const rawText = el("rawTextInput").value.trim();
  const formData = new FormData();

  if (state.selectedSampleId) {
    formData.append("sample_id", state.selectedSampleId);
  } else if (state.selectedFile) {
    formData.append("file", state.selectedFile);
  } else if (rawText) {
    formData.append("raw_text", rawText);
  } else {
    showError("No Bill Selected", "Please select a demo bill, upload a PDF/image, or paste bill text.");
    return;
  }

  state.isRunning = true;
  el("runAuditBtn").disabled = true;
  el("runAuditBtnText").textContent = "Auditing in real time…";
  el("resultsSection").classList.add("hidden");
  resetPipelineUI();
  setPipelineStatus("Auditing…", "running");

  try {
    const response = await fetch("/api/audit/stream", {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      let detail = `Server returned HTTP ${response.status}`;
      try {
        const errJson = await response.json();
        detail = errJson.detail || detail;
      } catch {}
      throw new Error(detail);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const chunks = buffer.split("\n\n");
      buffer = chunks.pop() || "";

      for (const chunk of chunks) {
        const line = chunk
          .split("\n")
          .find((l) => l.startsWith("data: "));
        if (!line) continue;
        try {
          const event = JSON.parse(line.slice(6));
          handleSSEEvent(event);
        } catch (parseErr) {
          console.warn("Skipped malformed SSE frame", parseErr);
        }
      }
    }
  } catch (err) {
    setPipelineStatus("Error", "error");
    showError("Audit Request Failed", err.message || "Unable to connect to BillHawk API.");
  } finally {
    state.isRunning = false;
    el("runAuditBtn").disabled = false;
    el("runAuditBtnText").textContent = "Run BillHawk Audit";
  }
}

function resetAll() {
  state.selectedSampleId = null;
  state.selectedFile = null;
  state.report = null;
  el("fileInput").value = "";
  el("rawTextInput").value = "";
  el("selectedFileChip").classList.add("hidden");
  el("resultsSection").classList.add("hidden");
  el("resetBtn").classList.add("hidden");
  hideError();
  renderSamples();
  resetPipelineUI();
  setPipelineStatus("Idle", "idle");
  el("eventFeed").innerHTML = `<p class="text-slate-500 italic">Select a sample bill or upload a file to watch live ADK tool calls stream here...</p>`;
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function bindEvents() {
  el("tabUpload").addEventListener("click", () => switchTab("upload"));
  el("tabPaste").addEventListener("click", () => switchTab("paste"));

  el("fileInput").addEventListener("change", (e) => handleSelectedFile(e.target.files?.[0]));
  el("clearFileBtn").addEventListener("click", () => {
    state.selectedFile = null;
    el("fileInput").value = "";
    el("selectedFileChip").classList.add("hidden");
  });

  const dropZone = el("dropZone");
  ["dragenter", "dragover"].forEach((evt) =>
    dropZone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropZone.classList.add("border-brand-500", "bg-brand-50/50");
    })
  );
  ["dragleave", "drop"].forEach((evt) =>
    dropZone.addEventListener(evt, (e) => {
      e.preventDefault();
      dropZone.classList.remove("border-brand-500", "bg-brand-50/50");
    })
  );
  dropZone.addEventListener("drop", (e) => {
    const file = e.dataTransfer?.files?.[0];
    if (file) handleSelectedFile(file);
  });

  el("rawTextInput").addEventListener("input", () => {
    if (el("rawTextInput").value.trim()) {
      state.selectedSampleId = null;
      renderSamples();
    }
  });

  el("runAuditBtn").addEventListener("click", runAudit);
  el("resetBtn").addEventListener("click", resetAll);
  el("auditAnotherBtn").addEventListener("click", resetAll);
  el("dismissErrorBtn").addEventListener("click", hideError);

  document.querySelectorAll(".filter-pill").forEach((pill) => {
    pill.addEventListener("click", () => {
      state.activeFilter = pill.getAttribute("data-filter") || "ALL";
      document.querySelectorAll(".filter-pill").forEach((p) => p.classList.remove("active"));
      pill.classList.add("active");
      renderLedgerRows();
    });
  });

  el("copyLetterBtn").addEventListener("click", async () => {
    const text = el("disputeLetterText").textContent || "";
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      const btn = el("copyLetterBtn").querySelector("span");
      const orig = btn.textContent;
      btn.textContent = "Copied!";
      setTimeout(() => (btn.textContent = orig), 1600);
    } catch {
      showError("Copy Failed", "Please select the letter text and copy manually.");
    }
  });

  el("downloadLetterBtn").addEventListener("click", () => {
    const text = el("disputeLetterText").textContent || "";
    if (!text) return;
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `billhawk-dispute-letter.txt`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  });

  el("openArchModalBtn").addEventListener("click", () => el("archModal").classList.remove("hidden"));
  el("closeArchModalBtn").addEventListener("click", () => el("archModal").classList.add("hidden"));
  el("archModal").addEventListener("click", (e) => {
    if (e.target === el("archModal")) el("archModal").classList.add("hidden");
  });
}

document.addEventListener("DOMContentLoaded", () => {
  refreshIcons();
  bindEvents();
  checkHealth();
  loadSamples();
});
