/* global acquireVsCodeApi */
(function () {
  "use strict";

  const vscode = typeof acquireVsCodeApi === "function" ? acquireVsCodeApi() : { postMessage() {} };

  const state = {
    loading: true,
    workspaceName: "Repository",
    totalFiles: 0,
    groups: [],
    activeRelPath: "",
    doc: null,
    error: "",
    secIdx: 0,
    scope: "section", // "section" | "full"
    drawerOpen: false,
    drawerPinned: false,
    filterQuery: "",
    theme: "dark-slate",
    codeBlocks: [],
  };

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function slugify(str) {
    return String(str || "")
      .toLowerCase()
      .replace(/[`*_~]/g, "")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "");
  }

  function applyTheme(themeId) {
    const valid = ["dark-slate", "midnight-blue", "paper-on-dark"];
    const chosen = valid.includes(themeId) ? themeId : "dark-slate";
    state.theme = chosen;
    document.documentElement.setAttribute("data-portal-theme", chosen);
  }

  function renderThemeSelectHtml() {
    const opts = [
      { id: "dark-slate", label: "Dark Slate" },
      { id: "midnight-blue", label: "Midnight Blue" },
      { id: "paper-on-dark", label: "Paper on Dark" },
    ];
    return `
      <select class="sp-theme-pill" data-role="theme-picker" title="Switch Reader Theme" aria-label="Reader Theme">
        ${opts
          .map(
            (o) =>
              `<option value="${o.id}"${state.theme === o.id ? " selected" : ""}>${o.label}</option>`
          )
          .join("")}
      </select>`;
  }

  // ==========================================================================
  // ZERO-CDN MERMAID FLOWCHART -> LAYERED SVG RENDERER
  // ==========================================================================
  function wrapLabelLines(rawLabel, maxChars) {
    const chunks = String(rawLabel || "").split(/\\n|<br\s*\/?>/i);
    const result = [];
    chunks.forEach((chunk) => {
      const trimmed = chunk.trim();
      if (!trimmed) return;
      if (trimmed.length <= maxChars) {
        result.push(trimmed);
        return;
      }
      const words = trimmed.split(/\s+/);
      let cur = "";
      words.forEach((w) => {
        if (!cur) cur = w;
        else if ((cur + " " + w).length <= maxChars) cur += " " + w;
        else {
          result.push(cur);
          cur = w;
        }
      });
      if (cur) result.push(cur);
    });
    return result.length ? result : ["Node"];
  }

  function parseMermaidFlowchart(src) {
    const lines = String(src || "").replace(/\r\n/g, "\n").split("\n");
    let direction = "TD";
    const nodes = new Map();
    const edges = [];
    const subgraphs = [];
    let currentSg = null;

    function ensureNode(id, rawLabel) {
      const cleanId = id.trim();
      if (!cleanId) return null;
      if (!nodes.has(cleanId)) {
        nodes.set(cleanId, { id: cleanId, label: rawLabel ? rawLabel.trim() : cleanId, sgId: null });
      } else if (rawLabel && nodes.get(cleanId).label === cleanId) {
        nodes.get(cleanId).label = rawLabel.trim();
      }
      const node = nodes.get(cleanId);
      if (currentSg && !node.sgId) {
        node.sgId = currentSg.id;
        currentSg.nodeIds.push(cleanId);
      }
      return node;
    }

    function parseEndpoint(token) {
      const t = token.trim();
      const m =
        t.match(/^([A-Za-z0-9_.-]+)\s*\[\s*"?([^"\]]+)"?\s*\]$/) ||
        t.match(/^([A-Za-z0-9_.-]+)\s*\(\(\s*"?([^"\)]+)"?\s*\)\)$/) ||
        t.match(/^([A-Za-z0-9_.-]+)\s*\(\s*"?([^"\)]+)"?\s*\)$/) ||
        t.match(/^([A-Za-z0-9_.-]+)\s*\{\s*"?([^"\}]+)"?\s*\}$/);
      if (m) {
        ensureNode(m[1], m[2]);
        return m[1];
      }
      const idMatch = t.match(/^([A-Za-z0-9_.-]+)$/);
      if (idMatch) {
        ensureNode(idMatch[1], null);
        return idMatch[1];
      }
      return null;
    }

    for (const raw of lines) {
      const line = raw.trim();
      if (!line || line.startsWith("%%") || line.startsWith("classDef") || line.startsWith("class ") || line.startsWith("style ")) {
        continue;
      }
      const dirMatch = line.match(/^(?:flowchart|graph)\s+(TD|TB|LR|RL|BT)\b/i);
      if (dirMatch) {
        const d = dirMatch[1].toUpperCase();
        direction = d === "LR" || d === "RL" ? "LR" : "TD";
        continue;
      }
      const sgMatch =
        line.match(/^subgraph\s+([A-Za-z0-9_.-]+)\s*\[\s*"?([^"\]]+)"?\s*\]$/i) ||
        line.match(/^subgraph\s+"?([^"]+)"?$/i);
      if (sgMatch) {
        const id = sgMatch[2] ? sgMatch[1] : `sg_${subgraphs.length + 1}`;
        const title = (sgMatch[2] || sgMatch[1]).trim();
        currentSg = { id, title, nodeIds: [] };
        subgraphs.push(currentSg);
        continue;
      }
      if (/^end$/i.test(line)) {
        currentSg = null;
        continue;
      }

      const edgeMatch = line.match(
        /^(.+?)\s*(-\.->|==>|--\s*"?([^"|-]+)"?\s*-->|-\.\s*"?([^".-]+)"?\s*\.->|-->|---)\s*(?:\|\s*"?([^"|]+)"?\s*\|\s*)?(.+)$/
      );
      if (edgeMatch) {
        const fromId = parseEndpoint(edgeMatch[1]);
        const arrow = edgeMatch[2];
        const edgeLabel = (edgeMatch[3] || edgeMatch[4] || edgeMatch[5] || "").trim();
        const toId = parseEndpoint(edgeMatch[6]);
        if (fromId && toId) {
          edges.push({ from: fromId, to: toId, label: edgeLabel, dotted: arrow.includes(".") });
        }
        continue;
      }
      parseEndpoint(line);
    }

    return { direction, nodes, edges, subgraphs };
  }

  let diagramCounter = 0;
  function renderMermaidSvg(src) {
    const firstToken = String(src || "")
      .trim()
      .split(/\s+/)[0]
      .toLowerCase();
    if (firstToken !== "flowchart" && firstToken !== "graph") {
      return null;
    }
    const parsed = parseMermaidFlowchart(src);
    const { direction, nodes, edges, subgraphs } = parsed;
    if (nodes.size === 0) return null;

    diagramCounter += 1;
    const svgId = `sp-mm-${diagramCounter}`;
    const NODE_PAD_X = 16;
    const NODE_PAD_Y = 10;
    const LINE_H = 15;
    const SG_PAD = 18;
    const SG_HEAD = 30;
    const NODE_GAP = 16;
    const SG_GAP_X = 44;
    const SG_GAP_Y = 40;
    const CANVAS_PAD = 20;

    nodes.forEach((n) => {
      n.lines = wrapLabelLines(n.label, 30);
      const maxChars = Math.max(...n.lines.map((l) => l.length), 8);
      n.w = Math.min(Math.max(Math.ceil(maxChars * 6.9 + NODE_PAD_X * 2), 140), 270);
      n.h = Math.max(n.lines.length * LINE_H + NODE_PAD_Y * 2, 40);
      n.x = 0;
      n.y = 0;
    });

    let totalW = 600;
    let totalH = 260;
    const sgBoxes = [];

    if (subgraphs.length >= 2) {
      subgraphs.forEach((sg) => {
        const children = sg.nodeIds.map((id) => nodes.get(id)).filter(Boolean);
        const innerW = children.length ? Math.max(...children.map((c) => c.w), 185) : 185;
        const titleW = Math.ceil(sg.title.length * 6.8 + 30);
        sg.w = Math.max(innerW + SG_PAD * 2, titleW);
        const childrenH =
          children.reduce((acc, c) => acc + c.h, 0) + Math.max(0, children.length - 1) * NODE_GAP;
        sg.h = SG_HEAD + SG_PAD * 2 + Math.max(childrenH, 38);
      });

      const placeChildren = (sg) => {
        let cy = sg.y + SG_HEAD + SG_PAD;
        sg.nodeIds.forEach((id) => {
          const c = nodes.get(id);
          if (!c) return;
          c.x = sg.x + Math.round((sg.w - c.w) / 2);
          c.y = cy;
          cy += c.h + NODE_GAP;
        });
        sgBoxes.push(sg);
      };

      if (direction === "LR") {
        const maxH = Math.max(...subgraphs.map((s) => s.h));
        let curX = CANVAS_PAD;
        subgraphs.forEach((sg) => {
          sg.x = curX;
          sg.y = CANVAS_PAD + Math.round((maxH - sg.h) / 2);
          placeChildren(sg);
          curX += sg.w + SG_GAP_X;
        });
        totalW = curX - SG_GAP_X + CANVAS_PAD;
        totalH = maxH + CANVAS_PAD * 2;
      } else {
        let curY = CANVAS_PAD;
        const maxW = Math.max(...subgraphs.map((s) => s.w));
        subgraphs.forEach((sg) => {
          sg.x = CANVAS_PAD + Math.round((maxW - sg.w) / 2);
          sg.y = curY;
          placeChildren(sg);
          curY += sg.h + SG_GAP_Y;
        });
        totalW = maxW + CANVAS_PAD * 2;
        totalH = curY - SG_GAP_Y + CANVAS_PAD;
      }
    } else {
      const allNodes = [...nodes.values()];
      const indeg = new Map();
      const rank = new Map();
      allNodes.forEach((n) => {
        indeg.set(n.id, 0);
        rank.set(n.id, 0);
      });
      edges.forEach((e) => indeg.set(e.to, (indeg.get(e.to) || 0) + 1));
      const queue = allNodes.filter((n) => (indeg.get(n.id) || 0) === 0).map((n) => n.id);
      if (queue.length === 0 && allNodes.length > 0) queue.push(allNodes[0].id);
      const visited = new Set(queue);
      while (queue.length > 0) {
        const u = queue.shift();
        const r = rank.get(u) || 0;
        edges
          .filter((e) => e.from === u)
          .forEach((e) => {
            if ((rank.get(e.to) || 0) < r + 1) rank.set(e.to, r + 1);
            if (!visited.has(e.to)) {
              visited.add(e.to);
              queue.push(e.to);
            }
          });
      }

      const buckets = new Map();
      allNodes.forEach((n) => {
        const r = rank.get(n.id) || 0;
        if (!buckets.has(r)) buckets.set(r, []);
        buckets.get(r).push(n);
      });
      const sortedRanks = [...buckets.keys()].sort((a, b) => a - b);

      if (direction === "LR") {
        let curX = CANVAS_PAD;
        let maxColH = 0;
        const colMeta = sortedRanks.map((r) => {
          const list = buckets.get(r);
          const colW = Math.max(...list.map((n) => n.w));
          const colH = list.reduce((a, n) => a + n.h, 0) + (list.length - 1) * 18;
          if (colH > maxColH) maxColH = colH;
          return { list, colW, colH };
        });
        colMeta.forEach((cm) => {
          let cy = CANVAS_PAD + Math.round((maxColH - cm.colH) / 2);
          cm.list.forEach((n) => {
            n.x = curX + Math.round((cm.colW - n.w) / 2);
            n.y = cy;
            cy += n.h + 18;
          });
          curX += cm.colW + 52;
        });
        totalW = Math.max(curX - 52 + CANVAS_PAD, 320);
        totalH = Math.max(maxColH + CANVAS_PAD * 2, 110);
      } else {
        let curY = CANVAS_PAD;
        let maxRowW = 0;
        const rowMeta = sortedRanks.map((r) => {
          const list = buckets.get(r);
          const rowH = Math.max(...list.map((n) => n.h));
          const rowW = list.reduce((a, n) => a + n.w, 0) + (list.length - 1) * 24;
          if (rowW > maxRowW) maxRowW = rowW;
          return { list, rowW, rowH };
        });
        rowMeta.forEach((rm) => {
          let cx = CANVAS_PAD + Math.round((maxRowW - rm.rowW) / 2);
          rm.list.forEach((n) => {
            n.x = cx;
            n.y = curY + Math.round((rm.rowH - n.h) / 2);
            cx += n.w + 24;
          });
          curY += rm.rowH + 44;
        });
        totalW = Math.max(maxRowW + CANVAS_PAD * 2, 320);
        totalH = Math.max(curY - 44 + CANVAS_PAD, 110);
      }
    }

    const sgBgSvg = sgBoxes
      .map(
        (sg) =>
          `<rect x="${sg.x}" y="${sg.y}" width="${sg.w}" height="${sg.h}" rx="11" fill="var(--sp-well)" stroke="var(--sp-border)" stroke-width="1.2" />`
      )
      .join("");

    const sgHeadSvg = sgBoxes
      .map(
        (sg) => `
        <g>
          <rect x="${sg.x + 1}" y="${sg.y + 1}" width="${sg.w - 2}" height="${SG_HEAD - 1}" rx="10" fill="var(--sp-card)" />
          <text x="${sg.x + 13}" y="${sg.y + 19}" fill="var(--sp-text)" font-size="11" font-weight="600" font-family="monospace">${escapeHtml(sg.title)}</text>
        </g>`
      )
      .join("");

    const edgeLabels = [];
    const edgeSvg = edges
      .map((e) => {
        const a = nodes.get(e.from);
        const b = nodes.get(e.to);
        if (!a || !b) return "";
        const acx = a.x + a.w / 2;
        const acy = a.y + a.h / 2;
        const bcx = b.x + b.w / 2;
        const bcy = b.y + b.h / 2;
        const dx = bcx - acx;
        const dy = bcy - acy;
        let x1;
        let y1;
        let x2;
        let y2;
        let pathD;
        if (Math.abs(dy) >= Math.abs(dx) * 0.65 && dy > 10) {
          x1 = acx;
          y1 = a.y + a.h;
          x2 = bcx;
          y2 = b.y - 4;
          const my = y1 + (y2 - y1) * 0.45;
          pathD = `M ${x1} ${y1} C ${x1} ${my}, ${x2} ${my}, ${x2} ${y2}`;
        } else if (dx >= 0) {
          x1 = a.x + a.w;
          y1 = acy;
          x2 = b.x - 4;
          y2 = bcy;
          const mx = (x1 + x2) / 2;
          pathD = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
        } else {
          x1 = a.x;
          y1 = acy;
          x2 = b.x + b.w + 4;
          y2 = bcy;
          const mx = (x1 + x2) / 2;
          pathD = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;
        }
        if (e.label) {
          const midX = (x1 + x2) / 2;
          const midY = (y1 + y2) / 2;
          const lw = Math.ceil(e.label.length * 6.4 + 16);
          edgeLabels.push(`
            <g>
              <rect x="${midX - lw / 2}" y="${midY - 9}" width="${lw}" height="18" rx="6" fill="var(--sp-card)" stroke="var(--sp-border)" stroke-width="1" />
              <text x="${midX}" y="${midY + 3}" text-anchor="middle" fill="var(--sp-muted)" font-size="10.2" font-family="monospace">${escapeHtml(e.label)}</text>
            </g>`);
        }
        const dash = e.dotted ? 'stroke-dasharray="4,4"' : "";
        return `<path d="${pathD}" fill="none" stroke="var(--sp-muted)" stroke-width="1.45" ${dash} marker-end="url(#${svgId}-arr)" />`;
      })
      .join("");

    const nodeFill = sgBoxes.length >= 2 ? "var(--sp-card)" : "var(--sp-well)";
    const nodeSvg = [...nodes.values()]
      .map((n) => {
        const txt = n.lines
          .map((line, idx) => {
            const ty = n.y + NODE_PAD_Y + 11 + idx * LINE_H;
            return `<text x="${n.x + n.w / 2}" y="${ty}" text-anchor="middle" fill="${idx === 0 ? "var(--sp-text)" : "var(--sp-muted)"}" font-size="${idx === 0 ? "11.4" : "10.5"}" font-weight="${idx === 0 ? "600" : "400"}" font-family="${idx === 0 ? "monospace" : "sans-serif"}">${escapeHtml(line)}</text>`;
          })
          .join("");
        return `<g><rect x="${n.x}" y="${n.y}" width="${n.w}" height="${n.h}" rx="8" fill="${nodeFill}" stroke="var(--sp-border)" stroke-width="1.3" />${txt}</g>`;
      })
      .join("");

    return `
      <figure class="sp-diagram-fig">
        <svg viewBox="0 0 ${totalW} ${totalH}" width="${totalW}" height="${totalH}" style="max-width:100%;height:auto">
          <defs>
            <marker id="${svgId}-arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
              <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--sp-muted)" />
            </marker>
          </defs>
          ${sgBgSvg}${edgeSvg}${sgHeadSvg}${nodeSvg}${edgeLabels.join("")}
        </svg>
      </figure>`;
  }

  // ==========================================================================
  // ZERO-CDN GFM MARKDOWN -> SANITIZED HTML RENDERER
  // ==========================================================================
  function renderInline(escapedText) {
    const codeSpans = [];
    let text = escapedText.replace(/`([^`]+)`/g, (_, code) => {
      const idx = codeSpans.length;
      codeSpans.push(`<code class="sp-code-inline">${code}</code>`);
      return `\u0000CODE${idx}\u0000`;
    });

    text = text.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, href) => {
      return `<a href="#" data-action="open-link" data-href="${href}">${label}</a>`;
    });
    text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    text = text.replace(/(^|[\s(])\*([^*]+)\*(?=[\s).,!?:;]|$)/g, "$1<em>$2</em>");
    text = text.replace(/~~([^~]+)~~/g, "<del>$1</del>");

    return text.replace(/\u0000CODE(\d+)\u0000/g, (_, idx) => codeSpans[Number(idx)] || "");
  }

  function renderMarkdownToHtml(src) {
    const lines = String(src || "").replace(/\r\n/g, "\n").split("\n");
    const out = [];
    let i = 0;

    while (i < lines.length) {
      const raw = lines[i];
      const trimmed = raw.trim();

      if (!trimmed) {
        i++;
        continue;
      }

      // Fenced code blocks & Mermaid diagrams
      const fenceMatch = raw.match(/^\s{0,3}(`{3,}|~{3,})([^`~]*)$/);
      if (fenceMatch) {
        const fenceChar = fenceMatch[1][0];
        const fenceLen = fenceMatch[1].length;
        const lang = (fenceMatch[2] || "").trim().split(/\s+/)[0].toLowerCase();
        i++;
        const buf = [];
        while (
          i < lines.length &&
          !(
            lines[i].match(new RegExp(`^\\s{0,3}${fenceChar}{${fenceLen},}\\s*$`))
          )
        ) {
          buf.push(lines[i]);
          i++;
        }
        if (i < lines.length) i++;
        const blockSrc = buf.join("\n");

        if (lang === "mermaid") {
          const svg = renderMermaidSvg(blockSrc);
          if (svg) {
            out.push(svg);
            continue;
          }
        }

        const cIdx = state.codeBlocks.length;
        state.codeBlocks.push(blockSrc);
        out.push(`
          <div class="sp-code-block">
            <div class="sp-code-head">
              <span>${escapeHtml(lang || "code")}</span>
              <button type="button" class="sp-btn is-small is-muted" data-action="copy-code" data-code-idx="${cIdx}">Copy</button>
            </div>
            <pre class="sp-pre"><code>${escapeHtml(blockSrc)}</code></pre>
          </div>`);
        continue;
      }

      // Horizontal rule
      if (/^(?:-{3,}|\*{3,}|_{3,})$/.test(trimmed)) {
        out.push("<hr />");
        i++;
        continue;
      }

      // ATX Headings
      const hMatch = trimmed.match(/^(#{1,6})\s+(.+?)(?:\s+#+\s*)?$/);
      if (hMatch) {
        const lvl = hMatch[1].length;
        const titleText = hMatch[2].trim();
        const idAttr = `sec-anchor-${slugify(titleText)}`;
        out.push(`<h${lvl} id="${escapeHtml(idAttr)}">${renderInline(escapeHtml(titleText))}</h${lvl}>`);
        i++;
        continue;
      }

      // GFM Tables
      if (
        trimmed.includes("|") &&
        i + 1 < lines.length &&
        /^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(lines[i + 1])
      ) {
        const parseRow = (r) =>
          r
            .trim()
            .replace(/^\|/, "")
            .replace(/\|$/, "")
            .split("|")
            .map((c) => renderInline(escapeHtml(c.trim())));
        const headers = parseRow(lines[i]);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim().includes("|") && lines[i].trim() !== "") {
          rows.push(parseRow(lines[i]));
          i++;
        }
        out.push(`
          <div class="sp-table-wrap">
            <table class="sp-table">
              <thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead>
              <tbody>
                ${rows
                  .map(
                    (r) =>
                      `<tr>${headers.map((_, idx) => `<td>${r[idx] ?? ""}</td>`).join("")}</tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>`);
        continue;
      }

      // Blockquotes & GitHub Alerts (> [!NOTE], > [!WARNING], etc.)
      if (trimmed.startsWith(">")) {
        const qLines = [];
        while (i < lines.length && lines[i].trim().startsWith(">")) {
          qLines.push(lines[i].trim().replace(/^>\s?/, ""));
          i++;
        }
        const alertMatch = (qLines[0] || "").match(/^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*(.*)$/i);
        if (alertMatch) {
          const kind = alertMatch[1].toUpperCase();
          const restFirst = alertMatch[2] ? [alertMatch[2]] : [];
          const bodyLines = [...restFirst, ...qLines.slice(1)].filter(Boolean);
          const cls =
            kind === "WARNING"
              ? " is-warn"
              : kind === "CAUTION"
              ? " is-danger"
              : kind === "TIP"
              ? " is-tip"
              : "";
          out.push(`
            <div class="sp-callout${cls}">
              <div class="sp-callout-title">${escapeHtml(kind)}</div>
              <div>${bodyLines.map((l) => renderInline(escapeHtml(l))).join("<br />")}</div>
            </div>`);
        } else {
          out.push(
            `<div class="sp-callout">${qLines.map((l) => renderInline(escapeHtml(l))).join("<br />")}</div>`
          );
        }
        continue;
      }

      // Lists (unordered, ordered, task list)
      if (/^(?:[-*+]|\d+\.)\s+/.test(trimmed)) {
        const ordered = /^\d+\.\s+/.test(trimmed);
        const tag = ordered ? "ol" : "ul";
        const items = [];
        while (i < lines.length && /^(?:[-*+]|\d+\.)\s+/.test(lines[i].trim())) {
          let itemText = lines[i].trim().replace(/^(?:[-*+]|\d+\.)\s+/, "");
          const taskMatch = itemText.match(/^\[([ xX])\]\s+(.*)$/);
          if (taskMatch) {
            const checked = taskMatch[1].toLowerCase() === "x";
            items.push(
              `<li style="list-style:none;margin-left:-16px">${checked ? "&#9745;" : "&#9744;"} ${renderInline(escapeHtml(taskMatch[2]))}</li>`
            );
          } else {
            items.push(`<li>${renderInline(escapeHtml(itemText))}</li>`);
          }
          i++;
        }
        out.push(`<${tag}>${items.join("")}</${tag}>`);
        continue;
      }

      // Paragraph
      const para = [];
      while (
        i < lines.length &&
        lines[i].trim() !== "" &&
        !lines[i].match(/^\s{0,3}(`{3,}|~{3,})/) &&
        !lines[i].trim().match(/^(#{1,6})\s+/) &&
        !lines[i].trim().startsWith(">") &&
        !/^(?:[-*+]|\d+\.)\s+/.test(lines[i].trim()) &&
        !/^(?:-{3,}|\*{3,}|_{3,})$/.test(lines[i].trim())
      ) {
        para.push(renderInline(escapeHtml(lines[i].trim())));
        i++;
      }
      if (para.length > 0) {
        out.push(`<p>${para.join(" ")}</p>`);
      } else {
        i++;
      }
    }

    return `<div class="sp-md">${out.join("")}</div>`;
  }

  // ==========================================================================
  // DRAWER TREE & DOCUMENT VIEW RENDERING
  // ==========================================================================
  function getFlatFiles() {
    const list = [];
    for (const g of state.groups) {
      for (const f of g.files) {
        list.push(f);
      }
    }
    return list;
  }

  function renderDrawerGroupsHtml() {
    const q = state.filterQuery.trim().toLowerCase();
    const blocks = [];

    for (const g of state.groups) {
      const matched = q
        ? g.files.filter(
            (f) =>
              f.name.toLowerCase().includes(q) ||
              f.relPath.toLowerCase().includes(q)
          )
        : g.files;

      if (matched.length === 0) continue;

      const itemsHtml = matched
        .map((f) => {
          const active = f.relPath === state.activeRelPath;
          return `
            <button type="button" class="sp-doc-item${active ? " is-active" : ""}"
                    data-action="select-file" data-rel="${escapeHtml(f.relPath)}"
                    title="${escapeHtml(f.relPath)}">
              <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escapeHtml(f.name)}</span>
            </button>`;
        })
        .join("");

      blocks.push(`
        <div>
          <div class="sp-group-title" title="${escapeHtml(g.folder)}">${escapeHtml(g.folder)}</div>
          <div>${itemsHtml}</div>
        </div>`);
    }

    if (blocks.length === 0) {
      return `<div style="font-size:12px;color:var(--sp-muted);padding:8px 6px">No matching Markdown files.</div>`;
    }
    return blocks.join("");
  }

  function render() {
    const root = document.getElementById("app");
    if (!root) return;

    // Preserve filter input focus/cursor across re-renders
    const prevInput = document.getElementById("sp-file-filter");
    const hadFilterFocus = prevInput && document.activeElement === prevInput;
    const selStart = hadFilterFocus ? prevInput.selectionStart : null;

    state.codeBlocks = [];

    if (state.loading) {
      root.innerHTML = `
        <div class="sp-root">
          <div class="sp-main">
            <div class="sp-body">
              <div class="sp-well" style="text-align:center;color:var(--sp-muted);padding:38px">
                Scanning repository Markdown files…
              </div>
            </div>
          </div>
        </div>`;
      return;
    }

    if (state.totalFiles === 0 || !state.doc) {
      root.innerHTML = `
        <div class="sp-root">
          <div class="sp-main">
            <header class="sp-header">
              <div class="sp-header-left">
                <span style="font-weight:600">Markdown Section Portal</span>
                <span class="sp-badge">${escapeHtml(state.workspaceName)}</span>
              </div>
              <div class="sp-header-right">
                ${renderThemeSelectHtml()}
                <button type="button" class="sp-btn" data-action="refresh-repo">Rescan</button>
              </div>
            </header>
            <div class="sp-body">
              <div class="sp-well" style="text-align:center;padding:34px">
                <div style="font-weight:600;margin-bottom:6px">${escapeHtml(state.error || "No Markdown (.md) files found in the open workspace.")}</div>
                <div style="font-size:12px;color:var(--sp-muted)">Open a folder containing <code>.md</code> files or open any Markdown file in VS Code and click the book icon.</div>
              </div>
            </div>
          </div>
        </div>`;
      return;
    }

    const doc = state.doc;
    const sections = Array.isArray(doc.sections) && doc.sections.length > 0 ? doc.sections : [
      { id: "sec-0", title: "Overview", level: 0, line: 1, markdown: doc.cleanFullMarkdown || "", subheadings: [] },
    ];
    if (state.secIdx >= sections.length) state.secIdx = 0;
    const curSec = sections[state.secIdx];

    const relParts = String(state.activeRelPath || "").split("/");
    const folderBadge = relParts.length > 1 ? relParts.slice(0, -1).join("/") : "root";

    const showDrawer = state.drawerOpen || state.drawerPinned;
    const showBackdrop = state.drawerOpen && !state.drawerPinned;

    const tabsHtml = sections
      .map(
        (s, idx) => `
        <button type="button" class="sp-tab${idx === state.secIdx ? " is-active" : ""}"
                data-action="select-sec" data-sec-idx="${idx}">
          ${escapeHtml(s.title)}
        </button>`
      )
      .join("");

    const fmChips = (doc.frontmatter || [])
      .filter((e) => e.key.toLowerCase() !== "title")
      .slice(0, 4)
      .map((e) => `<span class="sp-badge">${escapeHtml(e.key)}: ${escapeHtml(e.value)}</span>`)
      .join("");

    const subheadingJumpHtml =
      state.scope === "section" && Array.isArray(curSec.subheadings) && curSec.subheadings.length > 1
        ? `
          <div class="sp-chip-row" style="margin-bottom:2px">
            <span style="font-size:11px;font-family:var(--sp-mono);color:var(--sp-muted)">On this tab:</span>
            ${curSec.subheadings
              .map(
                (sh) =>
                  `<button type="button" class="sp-subjump" data-action="scroll-sub" data-slug="${escapeHtml(slugify(sh.title))}">${escapeHtml(sh.title)}</button>`
              )
              .join("")}
          </div>`
        : "";

    const activeLine = state.scope === "section" ? curSec.line || 1 : 1;
    const flatFiles = getFlatFiles();
    const curFileIdx = flatFiles.findIndex((f) => f.relPath === state.activeRelPath);

    const isFirstSec = state.secIdx === 0 && curFileIdx <= 0;
    let nextLabel = "Next →";
    if (state.secIdx + 1 < sections.length) {
      nextLabel = `${sections[state.secIdx + 1].title} →`;
    } else if (curFileIdx >= 0 && curFileIdx + 1 < flatFiles.length) {
      nextLabel = `Next Doc: ${flatFiles[curFileIdx + 1].name} →`;
    } else {
      nextLabel = "";
    }

    const renderedContent =
      state.scope === "section"
        ? curSec.markdown
          ? renderMarkdownToHtml(curSec.markdown)
          : `<div style="color:var(--sp-muted);font-style:italic">This section has no body text.</div>`
        : renderMarkdownToHtml(doc.cleanFullMarkdown);

    root.innerHTML = `
      <div class="sp-root">
        ${showBackdrop ? `<div class="sp-backdrop is-drawer-only" data-action="close-drawer"></div>` : ""}
        <div class="sp-layout">
          <aside class="sp-drawer${showDrawer ? "" : " is-hidden"}${state.drawerPinned ? "" : " is-floating"}">
            <div class="sp-drawer-head">
              <div style="min-width:0">
                <div class="sp-drawer-title" title="${escapeHtml(state.workspaceName)}">${escapeHtml(state.workspaceName)}</div>
                <div class="sp-drawer-sub">${state.totalFiles} ${state.totalFiles === 1 ? "markdown file" : "markdown files"}</div>
              </div>
              <div style="display:flex;gap:4px">
                <button type="button" class="sp-btn is-small${state.drawerPinned ? " is-solid" : " is-muted"}"
                        data-action="toggle-pin" title="Keep repository drawer docked">
                  ${state.drawerPinned ? "Pinned" : "Pin"}
                </button>
                ${
                  state.drawerPinned
                    ? ""
                    : `<button type="button" class="sp-btn is-small is-muted" data-action="close-drawer" title="Close drawer">&times;</button>`
                }
              </div>
            </div>

            <input id="sp-file-filter" class="sp-search-input" type="search"
                   placeholder="Filter .md files…" value="${escapeHtml(state.filterQuery)}" />

            <div id="sp-drawer-tree" class="sp-tree-scroll">
              ${renderDrawerGroupsHtml()}
            </div>

            <div class="sp-drawer-foot">
              <button type="button" class="sp-btn is-full is-muted" data-action="refresh-repo">&#8635; Rescan Workspace</button>
            </div>
          </aside>

          <main class="sp-main">
            <header class="sp-header">
              <div class="sp-header-left">
                <button type="button" class="sp-btn sp-crumb-btn" data-action="toggle-drawer" title="Browse Repository Markdown Files">
                  <span style="color:var(--sp-muted)">&#9776;</span>
                  <span class="sp-crumb-folder">${escapeHtml(folderBadge)}</span>
                  <span style="color:var(--sp-muted);opacity:0.45">/</span>
                  <span class="sp-crumb-title">${escapeHtml(doc.docTitle)}</span>
                  <span style="color:var(--sp-muted);font-size:10px">&#9662;</span>
                </button>
                ${fmChips}
              </div>

              <div class="sp-header-right">
                ${renderThemeSelectHtml()}

                <button type="button" class="sp-btn${state.scope === "full" ? " is-solid" : " is-muted"}"
                        data-action="toggle-scope" title="Switch between Focused Sections and Full Document">
                  ${state.scope === "section" ? "Full Doc" : "By Section"}
                </button>

                <button type="button" class="sp-btn is-muted" data-action="open-source" data-line="${activeLine}"
                        title="Open ${escapeHtml(state.activeRelPath)} at line ${activeLine} in VS Code editor">
                  Source :${activeLine} &#8599;
                </button>
              </div>
            </header>

            ${
              state.scope === "section" && sections.length > 1
                ? `<nav class="sp-tabs-wrap"><div class="sp-tabs">${tabsHtml}</div></nav>`
                : ""
            }

            <div class="sp-body">
              ${
                state.error
                  ? `<div class="sp-well" style="border-color:var(--sp-danger);color:var(--sp-danger)">${escapeHtml(state.error)}</div>`
                  : ""
              }
              <div class="sp-meta-strip">
                <span style="font-family:var(--sp-mono);font-size:11.5px;color:var(--sp-muted)">${escapeHtml(state.activeRelPath)}</span>
                ${
                  state.scope === "section"
                    ? `<span style="font-family:var(--sp-mono);font-size:11.5px;color:var(--sp-muted)">Section ${state.secIdx + 1} of ${sections.length}</span>`
                    : `<span style="font-family:var(--sp-mono);font-size:11.5px;color:var(--sp-muted)">Full Document (${sections.length} ${sections.length === 1 ? "section" : "sections"})</span>`
                }
              </div>

              ${subheadingJumpHtml}

              <article class="sp-well">
                ${renderedContent}
              </article>
            </div>

            ${
              state.scope === "section"
                ? `
              <footer class="sp-footer">
                <button type="button" class="sp-btn is-muted" data-action="step-sec" data-delta="-1"
                        style="visibility:${isFirstSec ? "hidden" : "visible"}">&larr; Previous</button>
                <span style="font-family:var(--sp-mono);font-size:11.5px;color:var(--sp-muted)">${state.secIdx + 1} / ${sections.length}</span>
                <button type="button" class="sp-btn" data-action="step-sec" data-delta="1"
                        style="visibility:${nextLabel ? "visible" : "hidden"}">${escapeHtml(nextLabel || "Next")}</button>
              </footer>`
                : ""
            }
          </main>
        </div>
      </div>`;

    const filterInput = document.getElementById("sp-file-filter");
    if (filterInput) {
      filterInput.addEventListener("input", (ev) => {
        state.filterQuery = ev.target.value;
        const treeEl = document.getElementById("sp-drawer-tree");
        if (treeEl) {
          treeEl.innerHTML = renderDrawerGroupsHtml();
        }
      });
      if (hadFilterFocus) {
        filterInput.focus();
        if (typeof selStart === "number") {
          filterInput.setSelectionRange(selStart, selStart);
        }
      }
    }
  }

  function focusAnchorIfPresent(anchor) {
    if (!anchor || !state.doc || !Array.isArray(state.doc.sections)) return;
    const targetSlug = slugify(anchor);
    if (!targetSlug) return;
    const exactSecIdx = state.doc.sections.findIndex((s) => slugify(s.title) === targetSlug);
    if (exactSecIdx >= 0) {
      state.secIdx = exactSecIdx;
      state.scope = "section";
      return;
    }
    const parentIdx = state.doc.sections.findIndex((s) =>
      (s.subheadings || []).some((sh) => slugify(sh.title) === targetSlug)
    );
    if (parentIdx >= 0) {
      state.secIdx = parentIdx;
      state.scope = "section";
    }
  }

  // ==========================================================================
  // DELEGATED UI EVENTS & MESSAGE BRIDGE
  // ==========================================================================
  function wireEvents() {
    const root = document.getElementById("app");
    if (!root) return;

    root.addEventListener("change", (ev) => {
      const picker = ev.target.closest('[data-role="theme-picker"]');
      if (!picker) return;
      applyTheme(picker.value);
      vscode.postMessage({ type: "setTheme", theme: state.theme });
    });

    root.addEventListener("click", async (ev) => {
      const btn = ev.target.closest("[data-action]");
      if (!btn) return;
      const action = btn.getAttribute("data-action");

      if (action === "toggle-drawer") {
        state.drawerOpen = !state.drawerOpen;
        render();
        return;
      }

      if (action === "close-drawer") {
        state.drawerOpen = false;
        render();
        return;
      }

      if (action === "toggle-pin") {
        state.drawerPinned = !state.drawerPinned;
        if (state.drawerPinned) state.drawerOpen = true;
        vscode.postMessage({ type: "setDrawerPinned", pinned: state.drawerPinned });
        render();
        return;
      }

      if (action === "select-file") {
        const rel = btn.getAttribute("data-rel") || "";
        if (!state.drawerPinned) state.drawerOpen = false;
        if (rel && rel !== state.activeRelPath) {
          state.secIdx = 0;
          vscode.postMessage({ type: "selectFile", relPath: rel });
        } else {
          render();
        }
        return;
      }

      if (action === "select-sec") {
        state.secIdx = Number(btn.getAttribute("data-sec-idx") || 0);
        render();
        window.scrollTo({ top: 0, behavior: "smooth" });
        return;
      }

      if (action === "step-sec" && state.doc) {
        const delta = Number(btn.getAttribute("data-delta") || 1);
        const sections = state.doc.sections || [];
        const flatFiles = getFlatFiles();
        const curFileIdx = flatFiles.findIndex((f) => f.relPath === state.activeRelPath);

        if (delta > 0) {
          if (state.secIdx + 1 < sections.length) {
            state.secIdx += 1;
            render();
            window.scrollTo({ top: 0, behavior: "smooth" });
          } else if (curFileIdx >= 0 && curFileIdx + 1 < flatFiles.length) {
            state.secIdx = 0;
            vscode.postMessage({ type: "selectFile", relPath: flatFiles[curFileIdx + 1].relPath });
          }
        } else {
          if (state.secIdx - 1 >= 0) {
            state.secIdx -= 1;
            render();
            window.scrollTo({ top: 0, behavior: "smooth" });
          } else if (curFileIdx > 0) {
            state.secIdx = 0;
            vscode.postMessage({ type: "selectFile", relPath: flatFiles[curFileIdx - 1].relPath });
          }
        }
        return;
      }

      if (action === "toggle-scope") {
        state.scope = state.scope === "section" ? "full" : "section";
        render();
        return;
      }

      if (action === "open-source") {
        const line = Number(btn.getAttribute("data-line") || 1);
        vscode.postMessage({
          type: "openSourceLine",
          relPath: state.activeRelPath,
          line,
        });
        return;
      }

      if (action === "refresh-repo") {
        vscode.postMessage({ type: "refreshRepo" });
        return;
      }

      if (action === "scroll-sub") {
        const slug = btn.getAttribute("data-slug") || "";
        const el = document.getElementById(`sec-anchor-${slug}`);
        if (el) {
          el.scrollIntoView({ behavior: "smooth", block: "start" });
        }
        return;
      }

      if (action === "copy-code") {
        const idx = Number(btn.getAttribute("data-code-idx") || 0);
        const raw = state.codeBlocks[idx] || "";
        try {
          await navigator.clipboard.writeText(raw);
          btn.textContent = "Copied ✓";
          setTimeout(() => {
            btn.textContent = "Copy";
          }, 1200);
        } catch {
          // Clipboard unavailable
        }
        return;
      }

      if (action === "open-link") {
        ev.preventDefault();
        const href = btn.getAttribute("data-href") || "";
        if (href.startsWith("#")) {
          const prevSec = state.secIdx;
          focusAnchorIfPresent(href.slice(1));
          if (state.secIdx !== prevSec) render();
          const el = document.getElementById(`sec-anchor-${slugify(href.slice(1))}`);
          if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
          return;
        }
        vscode.postMessage({ type: "openLink", href });
      }
    });

    window.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && state.drawerOpen && !state.drawerPinned) {
        state.drawerOpen = false;
        render();
      }
    });

    window.addEventListener("message", (ev) => {
      const msg = ev.data;
      if (!msg || msg.type !== "state") return;

      const fileChanged = msg.activeRelPath !== state.activeRelPath;
      state.loading = false;
      state.workspaceName = msg.workspaceName || "Repository";
      state.totalFiles = Number(msg.totalFiles || 0);
      state.groups = Array.isArray(msg.groups) ? msg.groups : [];
      state.activeRelPath = msg.activeRelPath || "";
      state.doc = msg.doc || null;
      state.error = msg.error || "";

      if (msg.theme) {
        applyTheme(msg.theme);
      }
      if (typeof msg.drawerPinned === "boolean") {
        state.drawerPinned = msg.drawerPinned;
      }
      if (fileChanged && !msg.preserveSection) {
        state.secIdx = 0;
      }
      if (msg.anchor) {
        focusAnchorIfPresent(msg.anchor);
      }
      render();
      if (msg.anchor) {
        const el = document.getElementById(`sec-anchor-${slugify(msg.anchor)}`);
        if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
  }

  applyTheme(document.documentElement.getAttribute("data-portal-theme") || "dark-slate");
  wireEvents();
  render();
  vscode.postMessage({ type: "ready" });
})();
