import {
  App,
  applyDocumentTheme,
  applyHostFonts,
  applyHostStyleVariables,
} from "./vendor/ext-apps-with-deps.mjs";

export function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function slugifyHeading(text) {
  return String(text ?? "")
    .toLowerCase()
    .replace(/[`*_~\[\]()]/g, "")
    .replace(/[^a-z0-9\s-]/g, "")
    .trim()
    .replace(/\s+/g, "-") || "section";
}

export function sanitizeHref(rawUrl) {
  const trimmed = String(rawUrl ?? "").trim();
  if (!trimmed) return "";
  if (trimmed.startsWith("#")) return trimmed;
  if (/^(https?:|mailto:)/i.test(trimmed)) return trimmed;
  return "";
}

export function parseWikilink(inner) {
  const raw = String(inner ?? "").trim();
  const pipeIdx = raw.indexOf("|");
  const targetExpr = (pipeIdx >= 0 ? raw.slice(0, pipeIdx) : raw).trim();
  const customLabel = pipeIdx >= 0 ? raw.slice(pipeIdx + 1).trim() : "";
  const hashIdx = targetExpr.indexOf("#");
  const path = (hashIdx >= 0 ? targetExpr.slice(0, hashIdx) : targetExpr).trim();
  const anchor = hashIdx >= 0 ? targetExpr.slice(hashIdx + 1).trim() : "";
  const fallbackLabel = customLabel || (anchor ? `${path || anchor}#${anchor}` : path) || raw;
  return {
    rawTarget: targetExpr || raw,
    path,
    anchor,
    label: fallbackLabel,
  };
}

function renderInline(rawLine) {
  const codeTokens = [];
  // Extract inline backtick code spans before HTML escaping / link parsing
  const withCodePlaceholders = String(rawLine ?? "").replace(/`([^`]+)`/g, (_m, codeBody) => {
    const idx = codeTokens.length;
    codeTokens.push(`<code>${escapeHtml(codeBody)}</code>`);
    return `\u0000CODE${idx}\u0000`;
  });

  let safe = escapeHtml(withCodePlaceholders);

  // Wikilinks: [[target]] or [[target#section|Label]]
  safe = safe.replace(/\[\[([^\[\]]+)\]\]/g, (_m, innerEscaped) => {
    const unescapedInner = innerEscaped
      .replace(/&amp;/g, "&")
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&quot;/g, '"')
      .replace(/&#39;/g, "'");
    const parsed = parseWikilink(unescapedInner);
    return `<button type="button" class="wk-wikilink" data-wk-target="${escapeHtml(parsed.rawTarget)}">${escapeHtml(parsed.label)}</button>`;
  });

  // Standard Markdown links: [label](url)
  safe = safe.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_m, label, rawHref) => {
    const decodedHref = rawHref.replace(/&amp;/g, "&");
    const cleanHref = sanitizeHref(decodedHref);
    if (!cleanHref) {
      return label;
    }
    if (cleanHref.startsWith("#")) {
      return `<a class="wk-ext-link" href="${escapeHtml(cleanHref)}" data-anchor="${escapeHtml(cleanHref.slice(1))}">${label}</a>`;
    }
    return `<a class="wk-ext-link" href="${escapeHtml(cleanHref)}" data-ext-url="${escapeHtml(cleanHref)}" rel="noopener noreferrer">${label} ↗</a>`;
  });

  // Bold, italic, strikethrough
  safe = safe.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  safe = safe.replace(/(^|[\s(])\*([^*]+)\*(?=[\s).,!?:;]|$)/g, "$1<em>$2</em>");
  safe = safe.replace(/~~([^~]+)~~/g, "<del>$1</del>");

  // Restore inline code spans
  safe = safe.replace(/\u0000CODE(\d+)\u0000/g, (_m, idxStr) => codeTokens[Number(idxStr)] || "");
  return safe;
}

function splitTableRow(line) {
  let trimmed = line.trim();
  if (trimmed.startsWith("|")) trimmed = trimmed.slice(1);
  if (trimmed.endsWith("|") && !trimmed.endsWith("\\|")) trimmed = trimmed.slice(0, -1);

  const cells = [];
  let cur = "";
  let inBacktick = false;
  let inWikilink = 0;

  for (let i = 0; i < trimmed.length; i += 1) {
    const ch = trimmed[i];
    if (ch === "\\" && i + 1 < trimmed.length && trimmed[i + 1] === "|") {
      cur += "|";
      i += 1;
      continue;
    }
    if (ch === "`") {
      inBacktick = !inBacktick;
      cur += ch;
      continue;
    }
    if (!inBacktick && ch === "[" && trimmed[i + 1] === "[") {
      inWikilink += 1;
      cur += "[[";
      i += 1;
      continue;
    }
    if (!inBacktick && inWikilink > 0 && ch === "]" && trimmed[i + 1] === "]") {
      inWikilink -= 1;
      cur += "]]";
      i += 1;
      continue;
    }
    if (ch === "|" && !inBacktick && inWikilink === 0) {
      cells.push(cur.trim());
      cur = "";
      continue;
    }
    cur += ch;
  }
  cells.push(cur.trim());
  return cells;
}

function isTableSeparator(line) {
  if (!line || !line.includes("|")) return false;
  const cells = splitTableRow(line);
  return cells.length > 0 && cells.every((c) => /^:?-{3,}:?$/.test(c));
}

export function renderMarkdown(markdown) {
  const lines = String(markdown ?? "").replace(/\r\n/g, "\n").split("\n");
  const blocks = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    // Blank line
    if (!line.trim()) {
      i += 1;
      continue;
    }

    // Fenced code block (``` or ````)
    const fenceMatch = line.match(/^(`{3,}|~{3,})\s*([\w.+-]*)\s*$/);
    if (fenceMatch) {
      const fence = fenceMatch[1];
      const lang = fenceMatch[2] || "text";
      const codeLines = [];
      i += 1;
      while (i < lines.length && !lines[i].startsWith(fence)) {
        codeLines.push(lines[i]);
        i += 1;
      }
      if (i < lines.length) i += 1;
      const rawCode = codeLines.join("\n");
      blocks.push(
        `<div class="wk-code-wrap"><div class="wk-code-head"><span>${escapeHtml(lang)}</span><button type="button" class="wk-code-copy" data-copy-code="${escapeHtml(rawCode)}">Copy</button></div><pre><code>${escapeHtml(rawCode)}</code></pre></div>`
      );
      continue;
    }

    // ATX Heading (# .. ######)
    const headingMatch = line.match(/^(#{1,6})\s+(.+?)\s*$/);
    if (headingMatch) {
      const level = headingMatch[1].length;
      const rawText = headingMatch[2];
      const slug = slugifyHeading(rawText);
      blocks.push(`<h${level} id="${escapeHtml(slug)}">${renderInline(rawText)}</h${level}>`);
      i += 1;
      continue;
    }

    // Horizontal rule
    if (/^(?:-{3,}|\*{3,}|_{3,})\s*$/.test(line.trim())) {
      blocks.push("<hr />");
      i += 1;
      continue;
    }

    // GFM Table
    if (line.includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1])) {
      const headers = splitTableRow(line);
      const aligns = splitTableRow(lines[i + 1]).map((c) => {
        if (c.startsWith(":") && c.endsWith(":")) return "center";
        if (c.endsWith(":")) return "right";
        return "left";
      });
      i += 2;
      const bodyRows = [];
      while (i < lines.length && lines[i].trim() && lines[i].includes("|")) {
        bodyRows.push(splitTableRow(lines[i]));
        i += 1;
      }
      const thHtml = headers
        .map((h, idx) => `<th style="text-align:${aligns[idx] || "left"}">${renderInline(h)}</th>`)
        .join("");
      const trsHtml = bodyRows
        .map(
          (row) =>
            `<tr>${headers
              .map((_, idx) => `<td style="text-align:${aligns[idx] || "left"}">${renderInline(row[idx] ?? "")}</td>`)
              .join("")}</tr>`
        )
        .join("");
      blocks.push(`<div class="wk-table-wrap"><table><thead><tr>${thHtml}</tr></thead><tbody>${trsHtml}</tbody></table></div>`);
      continue;
    }

    // Blockquote & GitHub Alerts (> [!NOTE] etc.)
    if (line.trimStart().startsWith(">")) {
      const quoteLines = [];
      while (i < lines.length && lines[i].trimStart().startsWith(">")) {
        quoteLines.push(lines[i].replace(/^\s*>\s?/, ""));
        i += 1;
      }
      const alertMatch = quoteLines[0]?.match(/^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*(.*)$/i);
      if (alertMatch) {
        const kind = alertMatch[1].toLowerCase();
        const firstRest = alertMatch[2];
        const restLines = firstRest ? [firstRest, ...quoteLines.slice(1)] : quoteLines.slice(1);
        blocks.push(
          `<div class="wk-alert is-${escapeHtml(kind)}"><div class="wk-alert-title">${escapeHtml(kind)}</div><div>${restLines.map(renderInline).join("<br />")}</div></div>`
        );
      } else {
        blocks.push(`<blockquote>${quoteLines.map(renderInline).join("<br />")}</blockquote>`);
      }
      continue;
    }

    // Unordered or Ordered List
    const ulMatch = line.match(/^\s*[-*+]\s+(.*)$/);
    const olMatch = line.match(/^\s*\d+\.\s+(.*)$/);
    if (ulMatch || olMatch) {
      const isOrdered = Boolean(olMatch);
      const tag = isOrdered ? "ol" : "ul";
      const items = [];
      while (i < lines.length) {
        const cur = lines[i];
        const m = isOrdered ? cur.match(/^\s*\d+\.\s+(.*)$/) : cur.match(/^\s*[-*+]\s+(.*)$/);
        if (!m) break;
        const itemText = m[1];
        const taskMatch = itemText.match(/^\[( |x|X)\]\s+(.*)$/);
        if (taskMatch) {
          const checked = taskMatch[1].toLowerCase() === "x" ? " checked" : "";
          items.push(`<li class="wk-task-item"><input type="checkbox" disabled${checked} /> ${renderInline(taskMatch[2])}</li>`);
        } else {
          items.push(`<li>${renderInline(itemText)}</li>`);
        }
        i += 1;
      }
      blocks.push(`<${tag}>${items.join("")}</${tag}>`);
      continue;
    }

    // Paragraph
    const paraLines = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].match(/^(`{3,}|~{3,})/) &&
      !lines[i].match(/^#{1,6}\s+/) &&
      !lines[i].trimStart().startsWith(">") &&
      !lines[i].match(/^\s*(?:[-*+]|\d+\.)\s+/) &&
      !(lines[i].includes("|") && i + 1 < lines.length && isTableSeparator(lines[i + 1]))
    ) {
      paraLines.push(lines[i]);
      i += 1;
    }
    blocks.push(`<p>${paraLines.map(renderInline).join("<br />")}</p>`);
  }

  return blocks.join("\n");
}

// --- Application State & Controller ---
const state = {
  connected: false,
  loadingBoot: true,
  loadingNote: false,
  searching: false,
  tree: [],
  totalFiles: 0,
  activeNoteCount: 0,
  expanded: new Set(["01_inbox", "02_knowledge"]),
  query: "",
  includeArchive: false,
  hits: [],
  selectedNote: null,
  metadataOpen: false, // Strictly OFF by default per spec
  rawMetaOpen: false,
  canAttach: false,
  attachedFlash: false,
  errorBanner: "",
  sidebarCollapsed: false,
  history: [],
  historyIdx: -1,
};

let searchTimer = null;
let searchSeq = 0;

const app = new App({ name: "Knowledge Wiki", version: "1.0.0" }, {});

function syncHostContext(ctx) {
  if (!ctx) return;
  if (ctx.theme) {
    applyDocumentTheme(ctx.theme);
    document.documentElement.dataset.theme = ctx.theme;
  }
  if (ctx.styles?.variables) {
    applyHostStyleVariables(ctx.styles.variables);
  }
  if (ctx.styles?.css?.fonts) {
    applyHostFonts(ctx.styles.css.fonts);
  }
}

function pushHistory(path) {
  if (!path) return;
  if (state.history[state.historyIdx] === path) return;
  state.history = state.history.slice(0, state.historyIdx + 1);
  state.history.push(path);
  state.historyIdx = state.history.length - 1;
}

function expandAncestors(relPath) {
  if (!relPath) return;
  const parts = String(relPath).split("/");
  for (let idx = 1; idx < parts.length; idx += 1) {
    state.expanded.add(parts.slice(0, idx).join("/"));
  }
}

async function loadNote(pathOrStem, { recordHistory = true } = {}) {
  const target = String(pathOrStem ?? "").trim();
  if (!target || !state.connected) return;
  state.loadingNote = true;
  state.errorBanner = "";
  renderApp();
  try {
    const res = await app.callServerTool({
      name: "wiki_ui_fetch",
      arguments: { subaction: "read", path: target },
    });
    const sc = res?.structuredContent;
    if (!sc || !sc.ok) {
      state.errorBanner = sc?.error || `Note "${target}" could not be found.`;
      state.loadingNote = false;
      renderApp();
      return;
    }
    state.selectedNote = sc;
    state.rawMetaOpen = false;
    state.loadingNote = false;
    expandAncestors(sc.path);
    if (recordHistory) {
      pushHistory(sc.path + (sc.anchor ? `#${sc.anchor}` : ""));
    }
    if (window.innerWidth <= 560) {
      state.sidebarCollapsed = true;
    }
    renderApp();
    scrollReaderToAnchor(sc.anchor);
  } catch (err) {
    state.errorBanner = `Failed to load "${target}": ${err?.message || String(err)}`;
    state.loadingNote = false;
    renderApp();
  }
}

function scrollReaderToAnchor(anchor) {
  const readerEl = document.getElementById("wk-reader-scroll");
  if (!readerEl) return;
  if (!anchor) {
    readerEl.scrollTop = 0;
    return;
  }
  const slug = slugifyHeading(anchor);
  const targetEl = document.getElementById(anchor) || document.getElementById(slug);
  if (targetEl) {
    targetEl.scrollIntoView({ behavior: "smooth", block: "start" });
  } else {
    readerEl.scrollTop = 0;
  }
}

async function runSearchNow(queryStr) {
  const trimmed = String(queryStr ?? "").trim();
  if (!trimmed) {
    state.hits = [];
    state.searching = false;
    renderNavPane();
    return;
  }
  if (!state.connected) return;
  const seq = ++searchSeq;
  state.searching = true;
  renderNavPane();
  try {
    const res = await app.callServerTool({
      name: "wiki_ui_fetch",
      arguments: {
        subaction: "search",
        query: trimmed,
        include_archive: state.includeArchive,
        limit: 35,
      },
    });
    if (seq !== searchSeq) return;
    state.hits = res?.structuredContent?.hits || [];
    state.searching = false;
    renderNavPane();
  } catch (err) {
    if (seq !== searchSeq) return;
    state.searching = false;
    state.errorBanner = `Search error: ${err?.message || String(err)}`;
    renderApp();
  }
}

async function refreshTree() {
  if (!state.connected) return;
  try {
    const res = await app.callServerTool({
      name: "wiki_ui_fetch",
      arguments: { subaction: "tree", include_archive: true },
    });
    const sc = res?.structuredContent;
    if (sc?.ok) {
      state.tree = sc.tree || [];
      state.totalFiles = sc.total_files ?? 0;
      state.activeNoteCount = sc.active_note_count ?? 0;
      if (state.selectedNote?.path) {
        await loadNote(state.selectedNote.path, { recordHistory: false });
      } else {
        renderApp();
      }
    }
  } catch (err) {
    state.errorBanner = `Refresh failed: ${err?.message || String(err)}`;
    renderApp();
  }
}

async function attachCurrentNote() {
  const note = state.selectedNote;
  if (!note || note.is_asset || !state.canAttach) return;
  try {
    await app.updateModelContext({
      content: [
        {
          type: "text",
          text: `Knowledge Wiki Note: ${note.title} (${note.path})\n\n${note.body || ""}`,
        },
      ],
    });
    state.attachedFlash = true;
    renderTopbar();
    setTimeout(() => {
      state.attachedFlash = false;
      renderTopbar();
    }, 1800);
  } catch (err) {
    state.errorBanner = `Could not attach note to prompt: ${err?.message || String(err)}`;
    renderApp();
  }
}

function renderTreeNode(node) {
  if (node.kind === "folder") {
    const isOpen = state.expanded.has(node.rel_path);
    const chevron = isOpen ? "▾" : "▸";
    const childrenHtml = isOpen
      ? `<div class="wk-folder-children">${(node.children || []).map(renderTreeNode).join("")}</div>`
      : "";
    return `<div class="wk-tree-folder">
      <button type="button" class="wk-folder-btn" data-folder-path="${escapeHtml(node.rel_path)}">
        <span class="wk-chevron">${chevron}</span>
        <span class="wk-folder-name">${escapeHtml(node.name)}</span>
        <span class="wk-count-badge">${Number(node.file_count || 0)}</span>
      </button>
      ${childrenHtml}
    </div>`;
  }
  const isActive = state.selectedNote?.path === node.rel_path;
  const staleDot = node.stale ? `<span class="wk-stale-dot" title="Past review window"></span>` : "";
  const label = node.title || node.name;
  return `<button type="button" class="wk-file-btn${isActive ? " is-active" : ""}" data-file-path="${escapeHtml(node.rel_path)}" title="${escapeHtml(node.rel_path)}">
    <span class="wk-file-title">${escapeHtml(label)}</span>
    ${staleDot}
  </button>`;
}

function renderNavPane() {
  const navScroll = document.getElementById("wk-nav-scroll");
  const subStatus = document.getElementById("wk-subbar-status");
  const clearBtn = document.getElementById("wk-search-clear");
  if (!navScroll) return;

  if (clearBtn) {
    clearBtn.style.display = state.query ? "inline-block" : "none";
  }

  const trimmedQuery = state.query.trim();
  if (trimmedQuery) {
    if (subStatus) {
      subStatus.textContent = state.searching ? "Searching…" : `${state.hits.length} match${state.hits.length === 1 ? "" : "es"}`;
    }
    if (state.searching && state.hits.length === 0) {
      navScroll.innerHTML = `<div class="wk-empty">Searching…</div>`;
      return;
    }
    if (state.hits.length === 0) {
      navScroll.innerHTML = `<div class="wk-empty">No notes matched <strong>${escapeHtml(trimmedQuery)}</strong>.</div>`;
      return;
    }
    navScroll.innerHTML = state.hits
      .map((hit) => {
        const isActive = state.selectedNote?.path === hit.rel_path;
        return `<button type="button" class="wk-hit-item${isActive ? " is-active" : ""}" data-file-path="${escapeHtml(hit.rel_path)}">
          <div class="wk-hit-title">${escapeHtml(hit.title || hit.stem || hit.rel_path)}</div>
          <div class="wk-hit-path">${escapeHtml(hit.rel_path)}</div>
          ${hit.excerpt ? `<div class="wk-hit-excerpt">${escapeHtml(hit.excerpt)}</div>` : ""}
        </button>`;
      })
      .join("");
    return;
  }

  if (subStatus) {
    subStatus.textContent = `${state.activeNoteCount} active · ${state.totalFiles} total`;
  }
  if (!state.tree || state.tree.length === 0) {
    navScroll.innerHTML = `<div class="wk-empty">${state.loadingBoot ? "Loading Knowledge Wiki…" : "No folders found."}</div>`;
    return;
  }
  navScroll.innerHTML = state.tree.map(renderTreeNode).join("");
}

function renderMetadataDrawer(note) {
  if (!state.metadataOpen || !note || note.is_asset) return "";
  const tags = Array.isArray(note.tags) ? note.tags : [];
  const ontology = Array.isArray(note.ontology) ? note.ontology : [];
  const backlinks = Array.isArray(note.backlinks) ? note.backlinks : [];
  const staleBadge = note.stale
    ? ` · <span style="color:var(--wk-warn);font-weight:600">Stale (${Number(note.days_since_verified || 0)}d)</span>`
    : "";

  const tagsRow = tags.length
    ? `<div class="wk-meta-row"><div class="wk-meta-label">Tags (click to search)</div><div class="wk-chip-list">${tags
        .map((t) => `<button type="button" class="wk-chip" data-tag-search="${escapeHtml(t)}">#${escapeHtml(t)}</button>`)
        .join("")}</div></div>`
    : "";

  const ontRow = ontology.length
    ? `<div class="wk-meta-row"><div class="wk-meta-label">Ontology Bridges</div><div class="wk-chip-list">${ontology
        .map((o) => `<span class="wk-chip is-static">${escapeHtml(o)}</span>`)
        .join("")}</div></div>`
    : "";

  const backlinksRow = `<div class="wk-meta-row"><div class="wk-meta-label">Backlinks (${backlinks.length})</div>${
    backlinks.length
      ? `<div class="wk-chip-list">${backlinks
          .map((b) => `<button type="button" class="wk-chip" data-wk-target="${escapeHtml(b)}">${escapeHtml(b)}</button>`)
          .join("")}</div>`
      : `<div class="wk-meta-val" style="color:var(--wk-text-muted)">None</div>`
  }</div>`;

  const rawJson = state.rawMetaOpen
    ? `<pre class="wk-raw-meta">${escapeHtml(JSON.stringify(note.frontmatter || {}, null, 2))}</pre>`
    : "";

  return `<section class="wk-meta-drawer" aria-label="Note Metadata">
    <div class="wk-meta-grid">
      <div class="wk-meta-cell"><span class="wk-meta-label">Domain</span><span class="wk-meta-val">${escapeHtml((note.domain || "—") + (note.topic ? ` / ${note.topic}` : ""))}</span></div>
      <div class="wk-meta-cell"><span class="wk-meta-label">Status & Author</span><span class="wk-meta-val">${escapeHtml(note.status || "active")} · ${escapeHtml(note.author || "companion")}</span></div>
      <div class="wk-meta-cell"><span class="wk-meta-label">Template</span><span class="wk-meta-val">${escapeHtml(note.template || "—")}</span></div>
      <div class="wk-meta-cell"><span class="wk-meta-label">Last Verified</span><span class="wk-meta-val">${escapeHtml(note.last_verified_at || "—")}${staleBadge}</span></div>
    </div>
    ${note.summary ? `<div class="wk-meta-row"><div class="wk-meta-label">Summary</div><div class="wk-meta-val">${escapeHtml(note.summary)}</div></div>` : ""}
    ${tagsRow}
    ${ontRow}
    ${backlinksRow}
    <div class="wk-meta-row">
      <div><button type="button" class="wk-chip" data-action="toggle-raw-meta">${state.rawMetaOpen ? "Hide raw frontmatter" : "Show raw frontmatter"}</button></div>
      ${rawJson}
    </div>
  </section>`;
}

function renderTopbar() {
  const bar = document.getElementById("wk-topbar");
  if (!bar) return;
  const note = state.selectedNote;
  const canBack = state.historyIdx > 0;
  const canForward = state.historyIdx >= 0 && state.historyIdx < state.history.length - 1;
  const crumb = note ? note.path : "Knowledge Wiki";
  const metaLabel = state.metadataOpen ? "Metadata: On" : "Metadata: Off";

  bar.innerHTML = `
    <div class="wk-topbar-left">
      <button type="button" class="wk-icon-btn" data-action="toggle-sidebar" title="Toggle folder sidebar">☰</button>
      <button type="button" class="wk-icon-btn" data-action="nav-back" ${canBack ? "" : "disabled"} title="Back">←</button>
      <button type="button" class="wk-icon-btn" data-action="nav-forward" ${canForward ? "" : "disabled"} title="Forward">→</button>
      <span class="wk-breadcrumb" title="${escapeHtml(crumb)}">${escapeHtml(crumb)}</span>
    </div>
    <div class="wk-topbar-actions">
      ${
        note && !note.is_asset
          ? `<button type="button" class="wk-pill-btn${state.metadataOpen ? " is-on" : ""}" data-action="toggle-metadata" aria-pressed="${state.metadataOpen}">${metaLabel}</button>`
          : ""
      }
      ${
        state.canAttach && note && !note.is_asset
          ? `<button type="button" class="wk-pill-btn${state.attachedFlash ? " is-attached" : ""}" data-action="attach-note" title="Attach note to your next chat message">${state.attachedFlash ? "Attached ✓" : "Attach"}</button>`
          : ""
      }
    </div>
  `;
}

function renderReaderPane() {
  renderTopbar();
  const bannerHost = document.getElementById("wk-banner-host");
  const readerInner = document.getElementById("wk-reader-inner");
  if (bannerHost) {
    bannerHost.innerHTML = state.errorBanner
      ? `<div class="wk-banner"><span>${escapeHtml(state.errorBanner)}</span><button type="button" class="wk-icon-btn" data-action="dismiss-banner">×</button></div>`
      : "";
  }
  if (!readerInner) return;

  if (state.loadingBoot && !state.selectedNote) {
    readerInner.innerHTML = `<div class="wk-empty">Loading Knowledge Wiki…</div>`;
    return;
  }
  const note = state.selectedNote;
  if (!note) {
    readerInner.innerHTML = `<div class="wk-empty">Select a note from the folder tree or search bar on the left.</div>`;
    return;
  }
  if (note.is_asset) {
    readerInner.innerHTML = `<div class="wk-meta-drawer">
      <div class="wk-meta-grid">
        <div class="wk-meta-cell"><span class="wk-meta-label">Binary Asset</span><span class="wk-meta-val">${escapeHtml(note.name)}</span></div>
        <div class="wk-meta-cell"><span class="wk-meta-label">Path</span><span class="wk-meta-val">${escapeHtml(note.path)}</span></div>
        <div class="wk-meta-cell"><span class="wk-meta-label">Size</span><span class="wk-meta-val">${Number(note.size_bytes || 0).toLocaleString()} bytes (${escapeHtml(note.suffix || "")})</span></div>
      </div>
    </div>`;
    return;
  }

  const truncNotice = note.body_truncated
    ? `<div class="wk-alert is-note"><div class="wk-alert-title">Large Note Preview</div><div>Initial preview truncated; click Refresh or re-select the note in the tree to load the full text.</div></div>`
    : "";

  readerInner.innerHTML = `${renderMetadataDrawer(note)}${truncNotice}<article class="wk-markdown">${renderMarkdown(note.body || "")}</article>`;
}

function renderApp() {
  const sidebar = document.getElementById("wk-sidebar");
  if (sidebar) {
    sidebar.classList.toggle("is-collapsed", state.sidebarCollapsed);
  }
  renderNavPane();
  renderReaderPane();
}

function mountShell() {
  const root = document.getElementById("app");
  if (!root) return;
  root.innerHTML = `
    <div class="wk-shell">
      <aside id="wk-sidebar" class="wk-sidebar" aria-label="Knowledge Wiki Navigation">
        <div class="wk-sidebar-top">
          <div class="wk-search-row">
            <div class="wk-search-wrap">
              <input id="wk-search-input" class="wk-search-input" type="search" placeholder="Search notes or tag:..." autocomplete="off" />
              <button id="wk-search-clear" type="button" class="wk-search-clear" style="display:none" title="Clear search">×</button>
            </div>
            <button type="button" class="wk-icon-btn" data-action="refresh-tree" title="Refresh folder tree">↻</button>
          </div>
          <div class="wk-sidebar-subbar">
            <span id="wk-subbar-status">Loading…</span>
            <label class="wk-archive-toggle" title="Include 04_archive/ in search">
              <input id="wk-archive-check" type="checkbox" /> Archive
            </label>
          </div>
        </div>
        <div id="wk-nav-scroll" class="wk-nav-scroll"></div>
      </aside>
      <main class="wk-main">
        <header id="wk-topbar" class="wk-topbar"></header>
        <div id="wk-banner-host"></div>
        <div id="wk-reader-scroll" class="wk-reader-scroll">
          <div id="wk-reader-inner" class="wk-reader-inner"></div>
        </div>
      </main>
    </div>
  `;

  const searchInput = document.getElementById("wk-search-input");
  const clearBtn = document.getElementById("wk-search-clear");
  const archiveCheck = document.getElementById("wk-archive-check");

  searchInput?.addEventListener("input", (ev) => {
    state.query = ev.target.value || "";
    if (searchTimer) clearTimeout(searchTimer);
    if (!state.query.trim()) {
      searchSeq += 1;
      state.hits = [];
      state.searching = false;
      renderNavPane();
      return;
    }
    searchTimer = setTimeout(() => runSearchNow(state.query), 200);
  });

  searchInput?.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && state.query) {
      ev.preventDefault();
      state.query = "";
      searchInput.value = "";
      state.hits = [];
      state.searching = false;
      renderNavPane();
    }
  });

  clearBtn?.addEventListener("click", () => {
    state.query = "";
    if (searchInput) searchInput.value = "";
    state.hits = [];
    state.searching = false;
    renderNavPane();
  });

  archiveCheck?.addEventListener("change", (ev) => {
    state.includeArchive = Boolean(ev.target.checked);
    if (state.query.trim()) {
      runSearchNow(state.query);
    }
  });

  root.addEventListener("click", async (ev) => {
    const btn = ev.target.closest("button, a");
    if (!btn) return;

    if (btn.dataset.folderPath) {
      const fp = btn.dataset.folderPath;
      if (state.expanded.has(fp)) state.expanded.delete(fp);
      else state.expanded.add(fp);
      renderNavPane();
      return;
    }

    if (btn.dataset.filePath) {
      await loadNote(btn.dataset.filePath, { recordHistory: true });
      return;
    }

    if (btn.dataset.wkTarget) {
      await loadNote(btn.dataset.wkTarget, { recordHistory: true });
      return;
    }

    if (btn.dataset.tagSearch) {
      const q = `tag:${btn.dataset.tagSearch}`;
      state.query = q;
      state.sidebarCollapsed = false;
      if (searchInput) searchInput.value = q;
      renderApp();
      await runSearchNow(q);
      return;
    }

    if (btn.dataset.extUrl) {
      ev.preventDefault();
      if (state.connected) {
        try {
          await app.openLink({ url: btn.dataset.extUrl });
        } catch {
          // Ignore if blocked by host
        }
      }
      return;
    }

    if (btn.dataset.anchor !== undefined) {
      ev.preventDefault();
      scrollReaderToAnchor(btn.dataset.anchor);
      return;
    }

    if (btn.dataset.copyCode !== undefined) {
      try {
        await navigator.clipboard.writeText(btn.dataset.copyCode);
        const prev = btn.textContent;
        btn.textContent = "Copied ✓";
        setTimeout(() => {
          btn.textContent = prev;
        }, 1200);
      } catch {
        // Clipboard unavailable in some sandboxed contexts
      }
      return;
    }

    const action = btn.dataset.action;
    if (action === "toggle-metadata") {
      state.metadataOpen = !state.metadataOpen;
      renderReaderPane();
    } else if (action === "toggle-raw-meta") {
      state.rawMetaOpen = !state.rawMetaOpen;
      renderReaderPane();
    } else if (action === "toggle-sidebar") {
      state.sidebarCollapsed = !state.sidebarCollapsed;
      renderApp();
    } else if (action === "refresh-tree") {
      await refreshTree();
    } else if (action === "attach-note") {
      await attachCurrentNote();
    } else if (action === "dismiss-banner") {
      state.errorBanner = "";
      renderReaderPane();
    } else if (action === "nav-back" && state.historyIdx > 0) {
      state.historyIdx -= 1;
      await loadNote(state.history[state.historyIdx], { recordHistory: false });
    } else if (action === "nav-forward" && state.historyIdx < state.history.length - 1) {
      state.historyIdx += 1;
      await loadNote(state.history[state.historyIdx], { recordHistory: false });
    }
  });
}

// Register MCP App lifecycle handlers before connecting the PostMessage bridge
app.ontoolinput = ({ arguments: args }) => {
  state.loadingBoot = true;
  if (args?.query) {
    state.query = String(args.query);
    const input = document.getElementById("wk-search-input");
    if (input) input.value = state.query;
  }
  renderApp();
};

app.ontoolresult = (result) => {
  state.loadingBoot = false;
  const sc = result?.structuredContent;
  if (!sc || !sc.ok) {
    state.errorBanner = sc?.error || "Could not load Knowledge Wiki.";
    renderApp();
    return;
  }
  state.tree = sc.tree || [];
  state.totalFiles = sc.total_files ?? 0;
  state.activeNoteCount = sc.active_note_count ?? 0;
  if (typeof sc.initial_query === "string") {
    state.query = sc.initial_query;
    const input = document.getElementById("wk-search-input");
    if (input) input.value = state.query;
  }
  state.hits = sc.hits || [];
  state.selectedNote = sc.selected_note || null;
  state.errorBanner = "";
  if (state.selectedNote?.path) {
    expandAncestors(state.selectedNote.path);
    pushHistory(state.selectedNote.path + (state.selectedNote.anchor ? `#${state.selectedNote.anchor}` : ""));
  }
  renderApp();
  if (state.selectedNote?.anchor) {
    scrollReaderToAnchor(state.selectedNote.anchor);
  }
};

app.onhostcontextchanged = (ctx) => {
  syncHostContext(ctx);
};

async function boot() {
  mountShell();
  renderApp();
  try {
    await app.connect();
    state.connected = true;
    const caps = app.getHostCapabilities();
    state.canAttach = Boolean(caps?.updateModelContext);
    syncHostContext(app.getHostContext());
    renderTopbar();
  } catch (err) {
    state.loadingBoot = false;
    state.errorBanner = `MCP App connection status: ${err?.message || String(err)}`;
    renderApp();
  }
}

if (typeof document !== "undefined") {
  boot();
}
