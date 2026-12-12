import {
  App,
  applyDocumentTheme,
  applyHostStyleVariables,
} from "@modelcontextprotocol/ext-apps";

interface PricingConfig {
  preset: string;
  label: string;
  input_per_1m_usd: number;
  output_per_1m_usd: number;
  vision_tokens_per_image: number;
}

interface DashboardSummary {
  total_runs: number;
  ok_runs: number;
  error_runs: number;
  success_rate_pct: number;
  tokens_offloaded: number;
  local_prompt_tokens: number;
  local_completion_tokens: number;
  judge_tokens: number;
  total_local_tokens: number;
  images_inspected: number;
  repairs_used: number;
  probes_used: number;
  citations_verified: number;
  false_positives_caught: number;
  estimated_cost_saved_usd: number;
  input_savings_usd: number;
  output_savings_usd: number;
  avg_elapsed_ms: number;
}

interface TimeseriesPoint {
  bucket: string;
  runs: number;
  tokens_offloaded: number;
  local_completion_tokens: number;
  saved_usd: number;
}

interface HostRow {
  host: string;
  runs: number;
  judge_runs: number;
  tokens_offloaded: number;
  local_prompt_tokens: number;
  local_completion_tokens: number;
  avg_elapsed_ms: number;
}

interface ToolRow {
  tool: string;
  runs: number;
  ok_runs: number;
  tokens_offloaded: number;
  local_completion_tokens: number;
  saved_usd: number;
  avg_elapsed_ms: number;
}

interface RigorRow {
  rigor: string;
  runs: number;
  tokens_offloaded: number;
  repairs_used: number;
  false_positives_caught: number;
}

interface RunRow {
  ts: string;
  tool: string;
  ok: boolean;
  rigor: string;
  terminal_status: string;
  worker_model: string;
  judge_model: string;
  judge_verdict: string;
  tokens_offloaded: number;
  local_prompt_tokens: number;
  local_completion_tokens: number;
  judge_tokens: number;
  repairs_used: number;
  false_positives_caught: number;
  citations_verified: number;
  estimated_saved_usd: number;
  elapsed_ms: number;
}

interface FleetNode {
  node_id: string;
  display_label?: string;
  provider: string;
  base_url: string;
  healthy: boolean;
  state: string;
  concurrency_limit: number;
  active_loaded_models: string[];
  model_count: number;
  error?: string;
}

interface DashboardPayload {
  ok?: boolean;
  error?: string;
  window: string;
  state_dir?: string;
  host_labels?: Record<string, string>;
  setup_required?: boolean;
  pricing: PricingConfig;
  presets: Record<string, { label: string; input_per_1m_usd: number; output_per_1m_usd: number }>;
  summary: DashboardSummary;
  timeseries: TimeseriesPoint[];
  by_host: HostRow[];
  by_tool: ToolRow[];
  by_rigor: RigorRow[];
  recent_runs: RunRow[];
  fleet?: { timestamp_utc?: string; healthy_node_ids?: string[]; nodes?: FleetNode[] };
  jobs?: Array<{ job_id: string; status: string }>;
}

const app = new App({ name: "GPU Fleet", version: "2.1.0" }, {});

let currentWindow = "all";
let currentData: DashboardPayload | null = null;
let loading = false;

const el = (id: string) => document.getElementById(id) as HTMLElement;

function esc(value: unknown): string {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtNum(n: number): string {
  const v = Number(n || 0);
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`;
  if (v >= 10_000) return `${(v / 1_000).toFixed(1)}k`;
  return v.toLocaleString();
}

function fmtUsd(n: number): string {
  const v = Number(n || 0);
  if (v === 0) return "$0.00";
  if (v < 0.01) return `$${v.toFixed(4)}`;
  return `$${v.toFixed(2)}`;
}

function fmtMs(ms: number): string {
  const v = Number(ms || 0);
  if (v >= 1000) return `${(v / 1000).toFixed(1)}s`;
  return `${v}ms`;
}

function fmtTime(ts: string): string {
  if (!ts) return "—";
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return ts;
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function showError(msg: string | null): void {
  const box = el("banner-error");
  if (!msg) {
    box.classList.add("hidden");
    box.textContent = "";
    return;
  }
  box.textContent = msg;
  box.classList.remove("hidden");
}

function setLoading(isBusy: boolean): void {
  loading = isBusy;
  (el("btn-refresh") as HTMLButtonElement).disabled = isBusy;
  el("btn-refresh").textContent = isBusy ? "Loading..." : "Refresh";
}

function extractPayload(result: { structuredContent?: unknown; content?: Array<{ type: string; text?: string }> }): DashboardPayload | null {
  if (result.structuredContent && typeof result.structuredContent === "object") {
    return result.structuredContent as DashboardPayload;
  }
  const firstText = result.content?.find((c) => c.type === "text" && typeof c.text === "string")?.text;
  if (!firstText) return null;
  try {
    return JSON.parse(firstText) as DashboardPayload;
  } catch {
    return null;
  }
}

function syncPricingForm(data: DashboardPayload): void {
  const p = data.pricing;
  if (!p) return;
  (el("in-preset") as HTMLSelectElement).value = p.preset || "frontier_pro";
  (el("in-input-rate") as HTMLInputElement).value = String(p.input_per_1m_usd ?? 3);
  (el("in-output-rate") as HTMLInputElement).value = String(p.output_per_1m_usd ?? 15);
  (el("in-vision-tok") as HTMLInputElement).value = String(p.vision_tokens_per_image ?? 1200);
  updateFormulaPreview(data.summary);
}

function updateFormulaPreview(summary?: DashboardSummary): void {
  const inRate = Number((el("in-input-rate") as HTMLInputElement).value || 0);
  const outRate = Number((el("in-output-rate") as HTMLInputElement).value || 0);
  const inTok = summary?.tokens_offloaded ?? 0;
  const outTok = summary?.local_completion_tokens ?? 0;
  const est = (inTok / 1_000_000) * inRate + (outTok / 1_000_000) * outRate;
  el("formula-preview").textContent =
    `Formula: (${fmtNum(inTok)} / 1M × $${inRate}/M) + (${fmtNum(outTok)} / 1M × $${outRate}/M) = ${fmtUsd(est)}`;
}

function renderSummary(data: DashboardPayload): void {
  const s = data.summary;
  el("kpi-offloaded").textContent = fmtNum(s.tokens_offloaded);
  el("kpi-offloaded-sub").textContent = `${s.images_inspected} vision img${s.images_inspected === 1 ? "" : "s"} accounted (~${data.pricing.vision_tokens_per_image} tok/img)`;

  el("kpi-saved").textContent = fmtUsd(s.estimated_cost_saved_usd);
  el("kpi-saved-sub").textContent = `In ${fmtUsd(s.input_savings_usd)} + Out ${fmtUsd(s.output_savings_usd)} (${data.pricing.label})`;

  el("kpi-output").textContent = fmtNum(s.local_completion_tokens);
  el("kpi-output-sub").textContent = `Local prompt: ${fmtNum(s.local_prompt_tokens)} | Judge: ${fmtNum(s.judge_tokens)}`;

  el("kpi-quality").textContent = `${s.total_runs} runs`;
  el("kpi-quality-sub").textContent = `${s.success_rate_pct}% ok | ${s.repairs_used} repairs | ${s.false_positives_caught} FP caught`;

  if (data.state_dir) {
    const tail = data.state_dir.split(/[\\/]/).slice(-2).join("/");
    el("state-dir-pill").textContent = tail || "telemetry";
    el("state-dir-pill").title = `Data directory: ${data.state_dir}`;
  }
}

function renderFleet(data: DashboardPayload): void {
  const host = el("fleet-cards");
  const fleet = data.fleet;
  const nodes = fleet?.nodes || [];
  if (!nodes.length) {
    el("fleet-updated").textContent = "No endpoints configured";
    host.innerHTML = `<div class="muted-text">No endpoints configured. Run <code>install_plugin.py --setup</code> or configure <code>fleet.json</code>, then click Refresh.</div>`;
    return;
  }
  const activeJobs = (data.jobs || []).filter((j) => j.status === "queued" || j.status === "running").length;
  el("fleet-updated").textContent = `Probed ${fmtTime(fleet?.timestamp_utc || "")} · ${activeJobs} active async job${activeJobs === 1 ? "" : "s"}`;
  const setupBanner = data.setup_required
    ? `<div class="muted-text" style="grid-column:1/-1;">No endpoints responded. Run <code>python plugin/scripts/install_plugin.py --setup</code>, edit <code>fleet.json</code>, or set <code>GPU_WORKER_VLLM_URL</code> / <code>GPU_WORKER_OLLAMA_URL</code>.</div>`
    : "";
  host.innerHTML = setupBanner + nodes
    .map((n) => {
      const cls = n.healthy && n.state === "ready" ? "ok" : n.state === "swapping" ? "warn" : "err";
      const loaded = n.active_loaded_models.length ? n.active_loaded_models.join(", ") : n.error || "no active weights";
      const label = n.display_label || n.node_id;
      return `
        <div class="fleet-node">
          <div class="fleet-node-top">
            <span class="node-name">${esc(label)} <span class="muted-text">(${esc(n.provider)})</span></span>
            <span class="pill ${cls}">${esc(n.state.toUpperCase())}</span>
          </div>
          <div class="fleet-meta">
            <span><strong>Resident:</strong> ${esc(loaded)}</span>
          </div>
          <div class="fleet-meta">
            <span><strong>Catalog:</strong> ${n.model_count} models</span>
            <span><strong>Slots:</strong> ${n.concurrency_limit}</span>
            <span class="mono">${esc(n.base_url)}</span>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderTimeseries(data: DashboardPayload): void {
  const container = el("timeseries-chart");
  const pts = data.timeseries || [];
  el("chart-ts-meta").textContent = `${pts.length} bucket${pts.length === 1 ? "" : "s"} (${data.window})`;

  if (!pts.length) {
    container.innerHTML = `<div class="empty-cell">No telemetry runs in this time window yet.</div>`;
    return;
  }

  const W = 760;
  const H = 195;
  const padL = 48;
  const padR = 16;
  const padT = 18;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const maxVal = Math.max(1, ...pts.map((p) => p.tokens_offloaded + p.local_completion_tokens));
  const slotW = plotW / pts.length;
  const barW = Math.max(8, Math.min(44, slotW * 0.62));

  const gridLines = [0, 0.5, 1].map((frac) => {
    const y = padT + plotH * (1 - frac);
    const val = Math.round(maxVal * frac);
    return `
      <line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="var(--bd-2)" stroke-dasharray="3 3" />
      <text x="${padL - 6}" y="${(y + 3).toFixed(1)}" text-anchor="end" fill="var(--fg-3)" font-size="10">${esc(fmtNum(val))}</text>
    `;
  });

  const labelStep = Math.max(1, Math.ceil(pts.length / 8));
  const bars = pts
    .map((p, idx) => {
      const x = padL + idx * slotW + (slotW - barW) / 2;
      const tot = p.tokens_offloaded + p.local_completion_tokens;
      const totH = Math.max(2, (tot / maxVal) * plotH);
      const outH = tot > 0 ? (p.local_completion_tokens / tot) * totH : 0;
      const inH = Math.max(0, totH - outH);
      const yIn = padT + plotH - totH;
      const yOut = yIn + inH;
      const shortLbl = p.bucket.length > 10 ? p.bucket.slice(5) : p.bucket.slice(5);
      const xLbl = idx % labelStep === 0 || idx === pts.length - 1
        ? `<text x="${(x + barW / 2).toFixed(1)}" y="${H - 12}" text-anchor="middle" fill="var(--fg-3)" font-size="10">${esc(shortLbl || p.bucket)}</text>`
        : "";
      return `
        <g class="ts-bar" data-idx="${idx}">
          <rect x="${x.toFixed(1)}" y="${padT}" width="${barW.toFixed(1)}" height="${plotH}" fill="transparent" />
          <rect x="${x.toFixed(1)}" y="${yIn.toFixed(1)}" width="${barW.toFixed(1)}" height="${inH.toFixed(1)}" rx="3" fill="var(--accent-vllm)" opacity="0.88" />
          ${outH > 0 ? `<rect x="${x.toFixed(1)}" y="${yOut.toFixed(1)}" width="${barW.toFixed(1)}" height="${outH.toFixed(1)}" rx="2" fill="var(--ok-fg)" opacity="0.92" />` : ""}
          ${xLbl}
        </g>
      `;
    })
    .join("");

  container.innerHTML = `
    <svg class="svg-chart" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Tokens offloaded over time">
      ${gridLines.join("")}
      ${bars}
    </svg>
  `;

  const tip = el("tooltip");
  container.querySelectorAll<SVGGElement>(".ts-bar").forEach((g) => {
    g.addEventListener("mouseenter", (ev) => {
      const idx = Number(g.dataset.idx);
      const p = pts[idx];
      if (!p) return;
      tip.innerHTML = `
        <strong>${esc(p.bucket)}</strong><br/>
        Runs: ${p.runs}<br/>
        Offloaded In: ${fmtNum(p.tokens_offloaded)}<br/>
        Local Out: ${fmtNum(p.local_completion_tokens)}<br/>
        Est. Saved: ${fmtUsd(p.saved_usd)}
      `;
      tip.classList.remove("hidden");
      const me = ev as MouseEvent;
      tip.style.left = `${Math.min(window.innerWidth - 190, me.clientX + 12)}px`;
      tip.style.top = `${Math.max(8, me.clientY - 28)}px`;
    });
    g.addEventListener("mousemove", (ev) => {
      const me = ev as MouseEvent;
      tip.style.left = `${Math.min(window.innerWidth - 190, me.clientX + 12)}px`;
      tip.style.top = `${Math.max(8, me.clientY - 28)}px`;
    });
    g.addEventListener("mouseleave", () => tip.classList.add("hidden"));
  });
}

function renderHostChart(data: DashboardPayload): void {
  const host = el("host-chart");
  const rows = data.by_host || [];
  const labels = data.host_labels || {};
  const vllmLabel = labels.vllm || "vllm";
  const ollamaLabel = labels.ollama || "ollama";
  const sub = document.getElementById("host-share-sub");
  if (sub) sub.textContent = `${vllmLabel} vs ${ollamaLabel}`;
  const sel = document.getElementById("filter-host") as HTMLSelectElement | null;
  if (sel) {
    const vOpt = sel.querySelector('option[value="vllm"]');
    const oOpt = sel.querySelector('option[value="ollama"]');
    if (vOpt) vOpt.textContent = vllmLabel;
    if (oOpt) oOpt.textContent = ollamaLabel;
  }
  const maxTok = Math.max(1, ...rows.map((r) => r.tokens_offloaded + r.local_completion_tokens));
  if (!rows.length) {
    host.innerHTML = `<div class="empty-cell">No host metrics recorded yet.</div>`;
    return;
  }
  host.innerHTML = `<div class="bar-list">${rows
    .map((r) => {
      const total = r.tokens_offloaded + r.local_completion_tokens;
      const pct = total > 0 ? Math.max(4, Math.round((total / maxTok) * 100)) : 0;
      const cls = r.host === "vllm" ? "vllm" : r.host === "ollama" ? "ollama" : "other";
      const label = r.host === "vllm" ? vllmLabel : r.host === "ollama" ? ollamaLabel : "other / unattributed";
      return `
        <div class="bar-row">
          <div class="bar-row-head">
            <span><span class="pill ${cls}">${esc(label)}</span></span>
            <span class="mono">${r.runs}w / ${r.judge_runs}j · ${fmtNum(r.tokens_offloaded)} in · ${fmtNum(r.local_completion_tokens)} out · ${fmtMs(r.avg_elapsed_ms)} avg</span>
          </div>
          <div class="bar-track">
            <div class="bar-fill ${cls}" style="width: ${pct}%"></div>
          </div>
        </div>
      `;
    })
    .join("")}</div>`;
}

function renderToolChart(data: DashboardPayload): void {
  const rigorHost = el("rigor-pills");
  rigorHost.innerHTML = (data.by_rigor || [])
    .map((r) => `<span class="pill muted">${esc(r.rigor)}: ${r.runs}</span>`)
    .join("");

  const host = el("tool-chart");
  const rows = data.by_tool || [];
  if (!rows.length) {
    host.innerHTML = `<div class="empty-cell">No tool calls recorded yet.</div>`;
    return;
  }
  const maxRuns = Math.max(1, ...rows.map((r) => r.tokens_offloaded || r.runs));
  host.innerHTML = `<div class="bar-list">${rows
    .slice(0, 8)
    .map((r) => {
      const metric = r.tokens_offloaded || r.runs;
      const pct = Math.max(6, Math.round((metric / maxRuns) * 100));
      return `
        <div class="bar-row">
          <div class="bar-row-head">
            <span class="mono">${esc(r.tool)}</span>
            <span class="mono">${r.runs} runs · ${fmtNum(r.tokens_offloaded)} tok · ${fmtUsd(r.saved_usd)}</span>
          </div>
          <div class="bar-track">
            <div class="bar-fill vllm" style="width: ${pct}%"></div>
          </div>
        </div>
      `;
    })
    .join("")}</div>`;
}

function renderRunsTable(data: DashboardPayload): void {
  const search = ((el("filter-search") as HTMLInputElement).value || "").trim().toLowerCase();
  const hostFilter = (el("filter-host") as HTMLSelectElement).value;
  const statusFilter = (el("filter-status") as HTMLSelectElement).value;

  const filtered = (data.recent_runs || []).filter((r) => {
    if (statusFilter === "ok" && !r.ok) return false;
    if (statusFilter === "err" && r.ok) return false;
    if (hostFilter === "vllm" && !r.worker_model.toLowerCase().includes("vllm")) return false;
    if (hostFilter === "ollama" && !r.worker_model.toLowerCase().includes("ollama")) return false;
    if (hostFilter === "multi" && !r.worker_model.includes("+")) return false;
    if (search) {
      const hay = `${r.tool} ${r.worker_model} ${r.judge_model} ${r.rigor}`.toLowerCase();
      if (!hay.includes(search)) return false;
    }
    return true;
  });

  el("runs-count").textContent = `Showing ${filtered.length} of ${data.recent_runs.length} recent runs`;
  const tbody = el("runs-tbody");
  if (!filtered.length) {
    tbody.innerHTML = `<tr><td colspan="10" class="empty-cell">No runs match the current filter.</td></tr>`;
    return;
  }

  tbody.innerHTML = filtered
    .map((r) => {
      const modelChain = r.judge_model ? `${r.worker_model} → ${r.judge_model}` : r.worker_model || "—";
      const guard = [
        r.repairs_used ? `${r.repairs_used} rep` : "",
        r.false_positives_caught ? `${r.false_positives_caught} FP` : "",
        r.citations_verified ? `${r.citations_verified} cit` : "",
      ]
        .filter(Boolean)
        .join(", ") || "—";
      const stCls = r.ok ? "ok" : "err";
      return `
        <tr>
          <td title="${esc(r.ts)}">${esc(fmtTime(r.ts))}</td>
          <td class="mono">${esc(r.tool)}</td>
          <td><span class="pill muted">${esc(r.rigor)}</span></td>
          <td class="mono">${esc(modelChain)}</td>
          <td class="num">${fmtNum(r.tokens_offloaded)}</td>
          <td class="num">${fmtNum(r.local_completion_tokens)}</td>
          <td class="num">${fmtUsd(r.estimated_saved_usd)}</td>
          <td class="num">${esc(guard)}</td>
          <td class="num">${fmtMs(r.elapsed_ms)}</td>
          <td><span class="pill ${stCls}">${esc(r.terminal_status)}</span></td>
        </tr>
      `;
    })
    .join("");
}

function renderAll(data: DashboardPayload): void {
  currentData = data;
  currentWindow = data.window || currentWindow;
  document.querySelectorAll<HTMLButtonElement>(".seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.window === currentWindow);
  });
  showError(data.ok === false ? data.error || "Dashboard query returned an error." : null);
  syncPricingForm(data);
  renderSummary(data);
  renderFleet(data);
  renderTimeseries(data);
  renderHostChart(data);
  renderToolChart(data);
  renderRunsTable(data);
}

async function fetchDashboard(refreshFleet = false): Promise<void> {
  if (loading) return;
  setLoading(true);
  try {
    const res = await app.callServerTool({
      name: "app_get_dashboard_data",
      arguments: { window: currentWindow, refresh_fleet: refreshFleet },
    });
    const payload = extractPayload(res as any);
    if (payload) renderAll(payload);
  } catch (err) {
    showError(`Failed to refresh dashboard: ${err instanceof Error ? err.message : String(err)}`);
  } finally {
    setLoading(false);
  }
}

function bindEvents(): void {
  document.querySelectorAll<HTMLButtonElement>(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      currentWindow = btn.dataset.window || "all";
      void fetchDashboard(false);
    });
  });

  el("btn-refresh").addEventListener("click", () => void fetchDashboard(true));

  const toggleDrawer = (force?: boolean) => {
    const drawer = el("pricing-drawer");
    const open = force !== undefined ? force : drawer.classList.contains("hidden");
    drawer.classList.toggle("hidden", !open);
  };
  el("btn-pricing").addEventListener("click", () => toggleDrawer());
  el("btn-close-pricing").addEventListener("click", () => toggleDrawer(false));

  el("in-preset").addEventListener("change", () => {
    const preset = (el("in-preset") as HTMLSelectElement).value;
    const p = currentData?.presets?.[preset];
    if (p && preset !== "custom") {
      (el("in-input-rate") as HTMLInputElement).value = String(p.input_per_1m_usd);
      (el("in-output-rate") as HTMLInputElement).value = String(p.output_per_1m_usd);
    }
    updateFormulaPreview(currentData?.summary);
  });

  el("in-input-rate").addEventListener("input", () => {
    (el("in-preset") as HTMLSelectElement).value = "custom";
    updateFormulaPreview(currentData?.summary);
  });
  el("in-output-rate").addEventListener("input", () => {
    (el("in-preset") as HTMLSelectElement).value = "custom";
    updateFormulaPreview(currentData?.summary);
  });

  el("pricing-form").addEventListener("submit", async (ev) => {
    ev.preventDefault();
    const note = el("pricing-status");
    note.textContent = "Saving...";
    try {
      const res = await app.callServerTool({
        name: "app_update_pricing_config",
        arguments: {
          preset: (el("in-preset") as HTMLSelectElement).value,
          input_per_1m_usd: Number((el("in-input-rate") as HTMLInputElement).value),
          output_per_1m_usd: Number((el("in-output-rate") as HTMLInputElement).value),
          vision_tokens_per_image: Number((el("in-vision-tok") as HTMLInputElement).value),
          window: currentWindow,
        },
      });
      const payload = extractPayload(res as any);
      if (payload && payload.ok !== false) {
        renderAll(payload);
        note.textContent = "Saved!";
        setTimeout(() => { note.textContent = ""; }, 2000);
      } else {
        note.textContent = payload?.error || "Update blocked (read_only mode?)";
      }
    } catch (err) {
      note.textContent = `Error: ${err instanceof Error ? err.message : String(err)}`;
    }
  });

  ["filter-search", "filter-host", "filter-status"].forEach((id) => {
    el(id).addEventListener("input", () => {
      if (currentData) renderRunsTable(currentData);
    });
    el(id).addEventListener("change", () => {
      if (currentData) renderRunsTable(currentData);
    });
  });
}

function applyTheme(ctx: { theme?: string; styles?: { variables?: Record<string, string | undefined> } } | undefined): void {
  if (!ctx) return;
  if (ctx.theme === "light" || ctx.theme === "dark") {
    applyDocumentTheme(ctx.theme);
  }
  if (ctx.styles?.variables) {
    applyHostStyleVariables(ctx.styles.variables);
  }
}

async function boot(): Promise<void> {
  bindEvents();

  app.ontoolinput = () => {
    if (!currentData) {
      el("fleet-updated").textContent = "Loading telemetry...";
    }
  };
  app.ontoolresult = (result) => {
    const payload = extractPayload(result as any);
    if (payload) renderAll(payload);
  };
  app.onhostcontextchanged = (ctx) => applyTheme(ctx as any);

  await app.connect();
  applyTheme(app.getHostContext() as any);

  if (!currentData) {
    await fetchDashboard(false);
  }
}

void boot();
