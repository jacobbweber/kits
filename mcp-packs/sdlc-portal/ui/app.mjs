import {
  App,
  applyDocumentTheme,
  applyHostFonts,
  applyHostStyleVariables,
} from "./vendor/ext-apps-with-deps.mjs";

const app = new App({ name: "SDLC Doc Portal", version: "1.0.0" }, {});

let mermaidSeq = 0;
let saveDebounceTimer = null;

const state = {
  connected: false,
  canAttach: false,
  loading: true,
  errorBanner: "",
  toast: "",
  hasProject: false,
  initialized: false,
  projectPath: "",
  projectName: "",
  workspaceRoot: "",
  portalTheme: "dark-slate",
  recentProjects: [],
  browser: { current_path: "", parent_path: "", workspace_root: "", subdirs: [], detected_projects: [] },
  showFolderBrowser: false,
  schemas: {},
  docs: [],
  cards: [],
  audit: { all_passed: false, blocker_count: 0, checks: [] },
  docIdx: 0,
  secIdx: 0,
  viewMode: "read",
  docScope: "section",
  mapOpen: false,
  mapPinned: false,
  showMoreMenu: false,
  showInbox: false,
  showExample: false,
  showStageGate: false,
  showSpikeComposer: false,
  showAddFeatureForm: false,
  expandedCardId: null,
  previewOptionKey: null,
  dirtySection: false,
};

export function escapeHtml(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function applyPortalTheme(themeId) {
  const valid = ["dark-slate", "midnight-blue", "paper-on-dark"];
  const chosen = valid.includes(themeId) ? themeId : "dark-slate";
  state.portalTheme = chosen;
  document.documentElement.setAttribute("data-portal-theme", chosen);
}

function renderThemeSelectHtml() {
  const opts = [
    { id: "dark-slate", label: "Dark Slate" },
    { id: "midnight-blue", label: "Midnight Blue" },
    { id: "paper-on-dark", label: "Paper on Dark" },
  ];
  return `
    <select class="sp-theme-pill" data-role="theme-picker" title="Switch Portal Theme" aria-label="Portal Theme">
      ${opts
        .map(
          (o) =>
            `<option value="${o.id}"${state.portalTheme === o.id ? " selected" : ""}>${o.label}</option>`
        )
        .join("")}
    </select>`;
}

function syncHostContext(ctx) {
  if (!ctx) return;
  if (ctx.theme) applyDocumentTheme(ctx.theme);
  if (ctx.styles?.variables) applyHostStyleVariables(ctx.styles.variables);
  if (ctx.styles?.css?.fonts) applyHostFonts(ctx.styles.css.fonts);
  const isInlineConstrained = typeof ctx.containerDimensions?.maxHeight === "number" && ctx.containerDimensions.maxHeight > 0;
  document.documentElement.classList.toggle("is-inline-host", isInlineConstrained);
}

// ============================================================================
// ZERO-CDN MERMAID FLOWCHART -> LAYERED ARCHITECTURAL SVG ENGINE
// ============================================================================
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
  const subgraphs = [];
  const nodes = new Map();
  const edges = [];
  let currentSg = null;

  function ensureNode(id, rawLabel) {
    const cleanId = id.trim();
    if (!cleanId) return null;
    if (!nodes.has(cleanId)) {
      const sgId = currentSg ? currentSg.id : null;
      const n = {
        id: cleanId,
        lines: wrapLabelLines(rawLabel || cleanId, 34),
        subgraphId: sgId,
      };
      nodes.set(cleanId, n);
      if (sgId) {
        const sg = subgraphs.find((s) => s.id === sgId);
        if (sg && !sg.nodeIds.includes(cleanId)) sg.nodeIds.push(cleanId);
      }
    } else if (rawLabel) {
      nodes.get(cleanId).lines = wrapLabelLines(rawLabel, 34);
    }
    return nodes.get(cleanId);
  }

  function parseNodeToken(tok) {
    const t = tok.trim();
    const m = t.match(
      /^([A-Za-z0-9_-]+)\s*(?:\[\s*"([^"]*)"\s*\]|\[\s*([^\]]*)\s*\]|\(\s*"([^"]*)"\s*\)|\(\s*([^)]*)\s*\))$/
    );
    if (m) {
      const id = m[1];
      const lbl = m[2] ?? m[3] ?? m[4] ?? m[5] ?? id;
      return ensureNode(id, lbl);
    }
    const bare = t.match(/^([A-Za-z0-9_-]+)$/);
    if (bare) return ensureNode(bare[1], null);
    return null;
  }

  const arrowRe =
    /(-->\s*\|"([^"]*)"\||-->\s*\|([^|]*)\||-\.->\s*\|"([^"]*)"\||-\.->\s*\|([^|]*)\||-\.\s*"([^"]*)"\s*\.->|--\s*"([^"]*)"\s*-->|-\.->|-->)/g;

  for (const rawLine of lines) {
    const line = rawLine.trim();
    if (!line || line.startsWith("%%")) continue;

    const dirMatch = line.match(/^(?:flowchart|graph)\s+(LR|RL|TD|TB|BT)\b/i);
    if (dirMatch) {
      direction = dirMatch[1].toUpperCase();
      if (direction === "TB") direction = "TD";
      continue;
    }

    if (/^end\b/i.test(line)) {
      currentSg = null;
      continue;
    }

    const sgMatch =
      line.match(/^subgraph\s+([A-Za-z0-9_-]+)\s*(?:\[\s*"([^"]*)"\s*\]|\[\s*([^\]]*)\s*\])?$/i) ||
      line.match(/^subgraph\s+"?([^"]+)"?$/i);
    if (sgMatch) {
      const id = sgMatch[1].trim();
      const title = (sgMatch[2] || sgMatch[3] || sgMatch[1]).trim();
      currentSg = { id, title, nodeIds: [] };
      subgraphs.push(currentSg);
      continue;
    }

    arrowRe.lastIndex = 0;
    if (arrowRe.test(line)) {
      arrowRe.lastIndex = 0;
      const parts = [];
      const ops = [];
      let lastIdx = 0;
      let m;
      while ((m = arrowRe.exec(line)) !== null) {
        parts.push(line.slice(lastIdx, m.index));
        const fullOp = m[1];
        const dotted = fullOp.startsWith("-.");
        const lbl = (m[2] || m[3] || m[4] || m[5] || m[6] || m[7] || "").trim();
        ops.push({ dotted, label: lbl });
        lastIdx = m.index + fullOp.length;
      }
      parts.push(line.slice(lastIdx));

      for (let k = 0; k < ops.length; k++) {
        const nFrom = parseNodeToken(parts[k]);
        const nTo = parseNodeToken(parts[k + 1]);
        if (nFrom && nTo) {
          edges.push({ from: nFrom.id, to: nTo.id, dotted: ops[k].dotted, label: ops[k].label });
        }
      }
      continue;
    }

    parseNodeToken(line);
  }

  return { direction, subgraphs, nodes, edges };
}

function renderMermaidToSvg(src) {
  const { direction, subgraphs, nodes, edges } = parseMermaidFlowchart(src);
  if (nodes.size === 0) {
    return `<pre class="sp-pre">${escapeHtml(src)}</pre>`;
  }

  const svgId = `mm-${++mermaidSeq}`;
  const CHAR_W = 6.6;
  const LINE_H = 16;
  const NODE_PAD_X = 16;
  const NODE_PAD_Y = 11;

  nodes.forEach((n) => {
    const maxLen = Math.max(...n.lines.map((l) => l.length), 10);
    n.w = Math.min(270, Math.max(175, Math.ceil(maxLen * CHAR_W + NODE_PAD_X * 2)));
    n.h = n.lines.length * LINE_H + NODE_PAD_Y * 2;
  });

  const SG_PAD = 18;
  const SG_HEAD = 32;
  const NODE_GAP = 14;
  const SG_GAP_X = 82;
  const SG_GAP_Y = 52;
  const CANVAS_PAD = 14;

  let totalW = 600;
  let totalH = 260;
  const sgBoxes = [];

  if (subgraphs.length >= 2) {
    subgraphs.forEach((sg) => {
      const children = sg.nodeIds.map((id) => nodes.get(id)).filter(Boolean);
      const innerW = children.length ? Math.max(...children.map((c) => c.w), 190) : 190;
      const titleW = Math.ceil(sg.title.length * 6.8 + 30);
      sg.w = Math.max(innerW + SG_PAD * 2, titleW);
      const childrenH =
        children.reduce((acc, c) => acc + c.h, 0) + Math.max(0, children.length - 1) * NODE_GAP;
      sg.h = SG_HEAD + SG_PAD * 2 + Math.max(childrenH, 40);
    });

    function placeSubgraphChildren(sg) {
      let cy = sg.y + SG_HEAD + SG_PAD;
      sg.nodeIds.forEach((id) => {
        const c = nodes.get(id);
        if (!c) return;
        c.x = sg.x + Math.round((sg.w - c.w) / 2);
        c.y = cy;
        cy += c.h + NODE_GAP;
      });
      sgBoxes.push(sg);
    }

    if (direction === "TD" && (subgraphs.length === 3 || subgraphs.length === 4)) {
      const topCount = subgraphs.length === 4 ? 2 : 1;
      const leftLeg = subgraphs[topCount];
      const rightLeg = subgraphs[topCount + 1];
      const legsW = leftLeg.w + SG_GAP_X + rightLeg.w;
      const maxTopW = Math.max(...subgraphs.slice(0, topCount).map((s) => s.w));
      const contentW = Math.max(legsW, maxTopW);

      let curY = CANVAS_PAD;
      for (let t = 0; t < topCount; t++) {
        const topSg = subgraphs[t];
        topSg.x = CANVAS_PAD + Math.round((contentW - topSg.w) / 2);
        topSg.y = curY;
        placeSubgraphChildren(topSg);
        curY += topSg.h + SG_GAP_Y;
      }

      const legsStartX = CANVAS_PAD + Math.round((contentW - legsW) / 2);
      leftLeg.x = legsStartX;
      leftLeg.y = curY;
      rightLeg.x = legsStartX + leftLeg.w + SG_GAP_X;
      rightLeg.y = curY;
      placeSubgraphChildren(leftLeg);
      placeSubgraphChildren(rightLeg);

      totalW = contentW + CANVAS_PAD * 2;
      totalH = curY + Math.max(leftLeg.h, rightLeg.h) + CANVAS_PAD;
    } else if (direction === "LR") {
      const maxH = Math.max(...subgraphs.map((s) => s.h));
      let curX = CANVAS_PAD;
      subgraphs.forEach((sg) => {
        sg.x = curX;
        sg.y = CANVAS_PAD + Math.round((maxH - sg.h) / 2);
        placeSubgraphChildren(sg);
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
        placeSubgraphChildren(sg);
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
        curX += cm.colW + 56;
      });
      totalW = curX - 56 + CANVAS_PAD;
      totalH = maxColH + CANVAS_PAD * 2;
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
      totalW = maxRowW + CANVAS_PAD * 2;
      totalH = curY - 44 + CANVAS_PAD;
    }
  }

  const sgBgSvg = sgBoxes
    .map(
      (sg) => `
    <rect x="${sg.x}" y="${sg.y}" width="${sg.w}" height="${sg.h}" rx="12"
          fill="var(--sp-well)" stroke="var(--sp-border)" stroke-width="1.25" />`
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

      let x1, y1, x2, y2, pathD;
      if (a.subgraphId && a.subgraphId === b.subgraphId && Math.abs(dy) > 10) {
        if (dy > 0) {
          x1 = acx;
          y1 = a.y + a.h;
          x2 = bcx;
          y2 = b.y - 4;
        } else {
          x1 = acx;
          y1 = a.y;
          x2 = bcx;
          y2 = b.y + b.h + 4;
        }
        const my = (y1 + y2) / 2;
        pathD = `M ${x1} ${y1} C ${x1} ${my}, ${x2} ${my}, ${x2} ${y2}`;
      } else if (dy > Math.abs(dx) * 0.48 && b.y > a.y + a.h - 4) {
        const offset = dx < -40 ? -Math.min(44, a.w * 0.25) : dx > 40 ? Math.min(44, a.w * 0.25) : 0;
        x1 = acx + offset;
        y1 = a.y + a.h;
        x2 = bcx;
        y2 = b.y - 4;
        const my = y1 + (y2 - y1) * 0.42;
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

      const midX = (x1 + x2) / 2;
      const midY = (y1 + y2) / 2;
      const dashAttr = e.dotted ? 'stroke-dasharray="4,4"' : "";

      if (e.label) {
        const lw = Math.ceil(e.label.length * 6.5 + 18);
        edgeLabels.push(`
          <g class="mm-edge-lbl" data-svg="${svgId}" data-from="${escapeHtml(e.from)}" data-to="${escapeHtml(e.to)}">
            <rect x="${midX - lw / 2}" y="${midY - 10}" width="${lw}" height="19" rx="6"
                  fill="var(--sp-card)" stroke="var(--sp-border)" stroke-width="1" />
            <text x="${midX}" y="${midY + 3}" text-anchor="middle" fill="var(--sp-muted)"
                  font-size="10.5" font-family="monospace">${escapeHtml(e.label)}</text>
          </g>`);
      }

      return `
        <g class="mm-edge" data-svg="${svgId}" data-from="${escapeHtml(e.from)}" data-to="${escapeHtml(e.to)}" style="opacity:0.65">
          <path d="${pathD}" fill="none" stroke="var(--sp-muted)" stroke-width="1.5" ${dashAttr}
                marker-end="url(#${svgId}-arrow-muted)" />
        </g>`;
    })
    .join("");

  const sgHeaderSvg = sgBoxes
    .map(
      (sg) => `
    <g>
      <rect x="${sg.x + 1}" y="${sg.y + 1}" width="${sg.w - 2}" height="${SG_HEAD - 1}" rx="11" fill="var(--sp-card)" />
      <line x1="${sg.x}" y1="${sg.y + SG_HEAD}" x2="${sg.x + sg.w}" y2="${sg.y + SG_HEAD}" stroke="var(--sp-border)" stroke-width="1" />
      <text x="${sg.x + 14}" y="${sg.y + 20}" fill="var(--sp-text)" font-size="11" font-weight="600" font-family="monospace">${escapeHtml(sg.title)}</text>
    </g>`
    )
    .join("");

  const nodeFill = sgBoxes.length >= 2 ? "var(--sp-card)" : "var(--sp-well)";
  const nodeSvg = [...nodes.values()]
    .map((n) => {
      const textLines = n.lines
        .map((line, lIdx) => {
          const ty = n.y + NODE_PAD_Y + 11 + lIdx * LINE_H;
          const isTitle = lIdx === 0;
          return `<text x="${n.x + n.w / 2}" y="${ty}" text-anchor="middle"
                        fill="${isTitle ? "var(--sp-text)" : "var(--sp-muted)"}"
                        font-size="${isTitle ? "11.5" : "10.6"}"
                        font-weight="${isTitle ? "600" : "400"}"
                        font-family="${isTitle ? "monospace" : "sans-serif"}">${escapeHtml(line)}</text>`;
        })
        .join("");

      return `
        <g class="mm-node" style="cursor:pointer" data-svg="${svgId}" data-node="${escapeHtml(n.id)}">
          <rect x="${n.x}" y="${n.y}" width="${n.w}" height="${n.h}" rx="8"
                fill="${nodeFill}" stroke="var(--sp-border)" stroke-width="1.35" />
          ${textLines}
        </g>`;
    })
    .join("");

  return `
    <figure class="sp-diagram-fig">
      <svg id="${svgId}" viewBox="0 0 ${totalW} ${totalH}" width="${totalW}" height="${totalH}" style="max-width:100%;height:auto">
        <defs>
          <marker id="${svgId}-arrow-active" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--sp-primary)" />
          </marker>
          <marker id="${svgId}-arrow-muted" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
            <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--sp-muted)" />
          </marker>
        </defs>
        ${sgBgSvg}
        ${edgeSvg}
        ${sgHeaderSvg}
        ${nodeSvg}
        ${edgeLabels.join("")}
      </svg>
    </figure>`;
}

function highlightDiagramNode(svgId, nodeId) {
  const connected = new Set([nodeId]);
  document.querySelectorAll(`.mm-edge[data-svg="${svgId}"]`).forEach((el) => {
    const f = el.getAttribute("data-from");
    const t = el.getAttribute("data-to");
    const path = el.querySelector("path");
    if (f === nodeId || t === nodeId) {
      connected.add(f);
      connected.add(t);
      el.style.opacity = "1";
      if (path) {
        path.setAttribute("stroke", "var(--sp-primary)");
        path.setAttribute("stroke-width", "2");
        path.setAttribute("marker-end", `url(#${svgId}-arrow-active)`);
      }
    } else {
      el.style.opacity = "0.18";
    }
  });
  document.querySelectorAll(`.mm-edge-lbl[data-svg="${svgId}"]`).forEach((el) => {
    const f = el.getAttribute("data-from");
    const t = el.getAttribute("data-to");
    el.style.opacity = f === nodeId || t === nodeId ? "1" : "0.2";
  });
  document.querySelectorAll(`.mm-node[data-svg="${svgId}"]`).forEach((el) => {
    const id = el.getAttribute("data-node");
    const rect = el.querySelector("rect");
    if (id === nodeId) {
      el.style.opacity = "1";
      if (rect) {
        rect.setAttribute("stroke", "var(--sp-primary)");
        rect.setAttribute("stroke-width", "2");
      }
    } else if (connected.has(id)) {
      el.style.opacity = "1";
    } else {
      el.style.opacity = "0.35";
    }
  });
}

function clearDiagramHighlight(svgId) {
  document.querySelectorAll(`.mm-edge[data-svg="${svgId}"]`).forEach((el) => {
    el.style.opacity = "0.65";
    const path = el.querySelector("path");
    if (path) {
      path.setAttribute("stroke", "var(--sp-muted)");
      path.setAttribute("stroke-width", "1.5");
      path.setAttribute("marker-end", `url(#${svgId}-arrow-muted)`);
    }
  });
  document.querySelectorAll(`.mm-edge-lbl[data-svg="${svgId}"]`).forEach((el) => {
    el.style.opacity = "1";
  });
  document.querySelectorAll(`.mm-node[data-svg="${svgId}"]`).forEach((el) => {
    el.style.opacity = "1";
    const rect = el.querySelector("rect");
    if (rect) {
      rect.setAttribute("stroke", "var(--sp-border)");
      rect.setAttribute("stroke-width", "1.35");
    }
  });
}

// ============================================================================
// GFM MARKDOWN -> GROUNDED LAYERED HTML RENDERER
// ============================================================================
function renderInline(escapedLine) {
  const codeTokens = [];
  let s = escapedLine;

  s = s.replace(/``(.+?)``/g, (_, code) => {
    const idx = codeTokens.length;
    codeTokens.push(`<code class="sp-code-inline">${code.trim()}</code>`);
    return `\u0000CODE${idx}\u0000`;
  });

  s = s.replace(/`([^`]+)`/g, (_, code) => {
    const idx = codeTokens.length;
    codeTokens.push(`<code class="sp-code-inline">${code}</code>`);
    return `\u0000CODE${idx}\u0000`;
  });

  s = s.replace(
    /\*\*\[LOCKED\]\*\*|\[LOCKED\]/g,
    '<span class="sp-badge is-success">LOCKED</span>'
  );
  s = s.replace(
    /\*\*\[OPEN\]\*\*|\[OPEN\]/g,
    '<span class="sp-badge is-warn">OPEN</span>'
  );

  s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/(^|[\s(])\*([^*]+)\*(?=[\s).,!?:;]|$)/g, "$1<em>$2</em>");
  s = s.replace(/--&gt;|-&gt;/g, "&rarr;");

  s = s.replace(/\u0000CODE(\d+)\u0000/g, (_, idx) => codeTokens[Number(idx)] || "");
  return s;
}

function renderMarkdownToHtml(rawMd) {
  const text = String(rawMd || "").replace(/\r\n/g, "\n").trim();
  if (!text) return "";

  const lines = text.split("\n");
  const out = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];

    if (line.trim().startsWith("<!--") && line.trim().endsWith("-->")) {
      i++;
      continue;
    }
    if (!line.trim()) {
      i++;
      continue;
    }

    if (line.trim().startsWith("```")) {
      const lang = line.trim().slice(3).trim().toLowerCase();
      const rawCodeLines = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        rawCodeLines.push(lines[i]);
        i++;
      }
      i++;
      if (lang === "mermaid") {
        out.push(renderMermaidToSvg(rawCodeLines.join("\n")));
      } else {
        out.push(`<pre class="sp-pre">${rawCodeLines.map(escapeHtml).join("\n")}</pre>`);
      }
      continue;
    }

    if (line.trim().startsWith("|") && i + 1 < lines.length && /^\s*\|[\s:\-|]+\|\s*$/.test(lines[i + 1])) {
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
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        rows.push(parseRow(lines[i]));
        i++;
      }
      const thHtml = headers.map((h) => `<th>${h}</th>`).join("");
      const trHtml = rows
        .map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join("")}</tr>`)
        .join("");
      out.push(
        `<div class="sp-table-wrap"><table class="sp-table"><thead><tr>${thHtml}</tr></thead><tbody>${trHtml}</tbody></table></div>`
      );
      continue;
    }

    const hMatch = line.match(/^(#{1,4})\s+(.+)$/);
    if (hMatch) {
      const lvl = Math.min(3, hMatch[1].length);
      out.push(`<h${lvl}>${renderInline(escapeHtml(hMatch[2]))}</h${lvl}>`);
      i++;
      continue;
    }

    if (/^\s*[-*]\s+/.test(line)) {
      const items = [];
      while (i < lines.length && (/^\s*[-*]\s+/.test(lines[i]) || /^\s{2,}\S/.test(lines[i]))) {
        if (/^\s*[-*]\s+/.test(lines[i])) items.push(lines[i].replace(/^\s*[-*]\s+/, ""));
        else if (items.length > 0) items[items.length - 1] += " " + lines[i].trim();
        i++;
      }
      const liHtml = items
        .map((item) => {
          if (item.startsWith("[x] ") || item.startsWith("[X] ")) {
            return `<li><span style="color:var(--sp-success);font-weight:700">&check;</span><span>${renderInline(escapeHtml(item.slice(4)))}</span></li>`;
          }
          if (item.startsWith("[ ] ")) {
            return `<li><span style="color:var(--sp-muted)">&#9744;</span><span>${renderInline(escapeHtml(item.slice(4)))}</span></li>`;
          }
          return `<li><span style="color:var(--sp-muted)">&bull;</span><span>${renderInline(escapeHtml(item))}</span></li>`;
        })
        .join("");
      out.push(`<ul>${liHtml}</ul>`);
      continue;
    }

    if (/^\s*\d+\.\s+/.test(line)) {
      const items = [];
      while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*\d+\.\s+/, ""));
        i++;
      }
      const liHtml = items
        .map(
          (item, idx) =>
            `<li><span style="font-family:var(--sp-mono);font-size:11.5px;color:var(--sp-muted)">${idx + 1}.</span><span>${renderInline(escapeHtml(item))}</span></li>`
        )
        .join("");
      out.push(`<ol>${liHtml}</ol>`);
      continue;
    }

    const para = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().startsWith("#") &&
      !lines[i].trim().startsWith("```") &&
      !lines[i].trim().startsWith("|") &&
      !/^\s*[-*]\s+/.test(lines[i]) &&
      !/^\s*\d+\.\s+/.test(lines[i])
    ) {
      para.push(renderInline(escapeHtml(lines[i].trim())));
      i++;
    }
    out.push(`<p>${para.join(" ")}</p>`);
  }

  return `<div class="sp-md">${out.join("")}</div>`;
}

// ============================================================================
// SERVER PAYLOAD APPLICATION & RPC CALLS
// ============================================================================
let toastTimer = null;
function showToast(msg) {
  if (!msg) return;
  state.toast = msg;
  const el = document.getElementById("sp-toast");
  if (el) {
    el.textContent = msg;
    el.classList.add("is-visible");
  }
  if (toastTimer) clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    state.toast = "";
    const cur = document.getElementById("sp-toast");
    if (cur) cur.classList.remove("is-visible");
  }, 1400);
}

function applyServerPayload(sc, preserveLocalCursor = false) {
  state.loading = false;
  if (!sc || !sc.ok) {
    state.errorBanner = sc?.error || "Unable to load SDLC Doc Portal state.";
    render();
    return;
  }
  state.errorBanner = "";
  if (sc.theme) {
    applyPortalTheme(sc.theme);
  }
  state.hasProject = Boolean(sc.has_project);
  state.initialized = Boolean(sc.initialized);
  state.projectPath = sc.project_path || "";
  state.projectName = sc.project_name || "";
  state.workspaceRoot = sc.workspace_root || "";
  state.recentProjects = Array.isArray(sc.recent_projects) ? sc.recent_projects : [];
  if (sc.browser) {
    state.browser = sc.browser;
  }
  if (sc.show_picker) {
    state.showFolderBrowser = true;
  }
  if (sc.schemas && Object.keys(sc.schemas).length > 0) {
    state.schemas = sc.schemas;
  }
  state.docs = Array.isArray(sc.docs) ? sc.docs : [];
  state.cards = Array.isArray(sc.cards) ? sc.cards : [];
  state.audit = sc.audit || { all_passed: false, blocker_count: 0, checks: [] };

  if (!preserveLocalCursor) {
    if (typeof sc.focus_doc_idx === "number" && sc.focus_doc_idx < state.docs.length) {
      state.docIdx = Math.max(0, sc.focus_doc_idx);
    } else if (state.docIdx >= state.docs.length) {
      state.docIdx = 0;
    }
    const curDoc = state.docs[state.docIdx];
    const curLen = curDoc ? (state.schemas[curDoc.schema] || []).length : 1;
    if (typeof sc.focus_sec_idx === "number") {
      state.secIdx = Math.max(0, Math.min(sc.focus_sec_idx, curLen - 1));
    } else if (state.secIdx >= curLen) {
      state.secIdx = 0;
    }
  }

  if (sc.expand_card_id !== undefined && sc.expand_card_id !== "") {
    state.expandedCardId = sc.expand_card_id;
  }
  if (sc.show_stage_gate) {
    state.showStageGate = true;
  }
  render();
  if (sc.toast) showToast(sc.toast);
}

async function invokeUiAction(args, { preserveCursor = false, enterEditAfter = false } = {}) {
  if (!state.connected) return;
  try {
    const res = await app.callServerTool({
      name: "sdlc_ui_action",
      arguments: args,
    });
    const sc = res?.structuredContent;
    if (!sc?.ok) {
      state.errorBanner = sc?.error || "Operation failed.";
      render();
      return;
    }
    if (enterEditAfter) state.viewMode = "edit";
    applyServerPayload(sc, preserveCursor);
    if (enterEditAfter) {
      const ta = document.getElementById("sp-editor");
      if (ta) ta.focus();
    }
  } catch (err) {
    state.errorBanner = err?.message || String(err);
    render();
  }
}

async function flushPendingEdit() {
  if (!state.dirtySection) return;
  if (saveDebounceTimer) {
    clearTimeout(saveDebounceTimer);
    saveDebounceTimer = null;
  }
  state.dirtySection = false;
  const doc = state.docs[state.docIdx];
  if (!doc) return;
  const schema = state.schemas[doc.schema] || [];
  const sec = schema[state.secIdx];
  if (!sec) return;
  await invokeUiAction(
    {
      action: "save_section",
      project_path: state.projectPath,
      doc_path: doc.path,
      section_heading: sec.heading,
      content: doc.values[state.secIdx] || "",
      mode: "replace",
    },
    { preserveCursor: true }
  );
}

function dotClassForCard(cardType) {
  if (cardType === "draft") return "is-draft";
  if (cardType === "spike_fact") return "is-spike";
  return "is-warn";
}

function findCardSectionIndex(doc, card) {
  const schema = state.schemas[doc.schema] || [];
  const target = String(card.section_heading || "").trim().toLowerCase();
  const exact = schema.findIndex((s) => s.heading.toLowerCase() === target);
  if (exact >= 0) return exact;
  const partial = schema.findIndex(
    (s) => s.heading.toLowerCase().includes(target) || target.includes(s.heading.toLowerCase())
  );
  return partial >= 0 ? partial : 0;
}

function assembleFullDocMarkdown(doc) {
  const schema = state.schemas[doc.schema] || [];
  const lines = [`# ${doc.h1_title || doc.title}`, ""];
  schema.forEach((sec, idx) => {
    lines.push(`## ${sec.heading}`);
    lines.push("");
    lines.push((doc.values[idx] || "").trim() || `*(Empty — ${sec.purpose})*`);
    lines.push("");
  });
  return lines.join("\n");
}

// ============================================================================
// RENDERING
// ============================================================================
function renderVisualFolderBrowser(compact = false) {
  const b = state.browser || {};
  const cur = b.current_path || state.projectPath || state.workspaceRoot || "";
  const subdirs = Array.isArray(b.subdirs) ? b.subdirs : [];
  const curName = cur.split(/[\\/]/).filter(Boolean).pop() || cur;

  return `
    <div class="sp-well" style="padding:${compact ? "9px" : "12px"};background:var(--sp-card);display:flex;flex-direction:column;gap:8px">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
        <div class="sp-proj-label" style="word-break:break-all">
          Browsing: <strong style="color:var(--sp-text)">${escapeHtml(cur || "(home)")}</strong>
        </div>
        <div style="display:flex;gap:5px">
          ${
            b.parent_path
              ? `<button type="button" class="sp-btn is-small is-muted" data-action="browse-dir" data-path="${escapeHtml(b.parent_path)}">&uarr; Up</button>`
              : ""
          }
          ${
            cur && cur !== state.projectPath
              ? `<button type="button" class="sp-btn is-small is-solid" data-action="switch-project" data-path="${escapeHtml(cur)}">Use "${escapeHtml(curName)}"</button>`
              : ""
          }
        </div>
      </div>
      <div class="sp-scrollbar" style="display:flex;flex-wrap:wrap;gap:5px;max-height:${compact ? "140px" : "180px"};overflow-y:auto">
        ${
          subdirs.length === 0
            ? `<span style="font-size:11px;color:var(--sp-muted)">No subdirectories inside this folder.</span>`
            : subdirs
                .map(
                  (d) => `
                  <button type="button" class="sp-btn is-small" data-action="${d.initialized ? "switch-project" : "browse-dir"}" data-path="${escapeHtml(d.path)}"
                          title="${escapeHtml(d.path)}">
                    <span style="opacity:0.7">&#128193;</span>
                    <span>${escapeHtml(d.name)}</span>
                    ${d.initialized ? `<span class="sp-dot is-spike" title="Has Guided SDLC Docs"></span>` : ""}
                  </button>`
                )
                .join("")
        }
      </div>
    </div>`;
}

function renderSetupSurface() {
  const b = state.browser || {};
  const detected = Array.isArray(b.detected_projects) ? b.detected_projects : [];
  const targetPath = state.projectPath || state.workspaceRoot || b.current_path || "";
  const targetName = state.projectName || targetPath.split(/[\\/]/).filter(Boolean).pop() || "this project";

  const detectedHtml = detected.length
    ? `
      <div style="display:flex;flex-direction:column;gap:7px;padding-top:10px;border-top:1px solid var(--sp-border)">
        <div class="sp-proj-label">Projects Detected Inside Open Workspace</div>
        <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:7px">
          ${detected
            .map(
              (p) => `
              <button type="button" class="sp-btn" style="justify-content:space-between;text-align:left;padding:8px 10px;background:var(--sp-card)"
                      data-action="switch-project" data-path="${escapeHtml(p.path)}">
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escapeHtml(p.rel_path || p.name)}</span>
                ${
                  p.initialized
                    ? `<span class="sp-badge is-success">SDLC ✓</span>`
                    : `<span style="font-size:10.5px;color:var(--sp-muted)">Select</span>`
                }
              </button>`
            )
            .join("")}
        </div>
      </div>`
    : "";

  return `
    <div class="sp-main">
      <div class="sp-header">
        <div class="sp-header-left">
          <span style="font-weight:600">Guided SDLC Doc Portal</span>
          ${targetName ? `<span class="sp-badge">${escapeHtml(targetName)}</span>` : ""}
        </div>
        <div class="sp-header-right">
          ${renderThemeSelectHtml()}
        </div>
      </div>
      <div class="sp-body">
        ${
          state.errorBanner
            ? `<div class="sp-well" style="border-color:var(--sp-danger);color:var(--sp-danger)">${escapeHtml(state.errorBanner)}</div>`
            : ""
        }
        <div class="sp-well" style="max-width:660px;margin:8px auto;display:flex;flex-direction:column;gap:14px">
          <div>
            <div style="font-size:14px;font-weight:600">Initialize Guided SDLC Docs in ${escapeHtml(targetName)}</div>
            <div style="font-size:12px;color:var(--sp-muted);margin-top:4px">
              Bound to active folder <code class="sp-code-inline">${escapeHtml(targetPath || "(none)")}</code>.
              Initialize Stage 1–4 Markdown templates here in one click (existing files are never overwritten), or pick a child project below.
            </div>
          </div>

          <div style="display:flex;gap:8px;align-items:flex-end;flex-wrap:wrap">
            <div style="flex:1;min-width:180px">
              <label class="sp-proj-label" for="sp-setup-slug">First Feature Slice Slug</label>
              <input id="sp-setup-slug" class="sp-input" style="margin-top:4px" type="text" value="first-feature"
                     placeholder="e.g., vault-approle-health" />
            </div>
            <button type="button" class="sp-btn is-solid" style="padding:7px 14px"
                    data-action="init-project" data-path="${escapeHtml(targetPath)}">
              Initialize Guided SDLC Docs
            </button>
            <button type="button" class="sp-btn is-muted" style="padding:7px 11px"
                    data-action="toggle-folder-browser">
              ${state.showFolderBrowser ? "Hide Folders ▴" : "Browse Folders ▾"}
            </button>
          </div>

          ${state.showFolderBrowser ? renderVisualFolderBrowser(false) : ""}
          ${detectedHtml}
        </div>
      </div>
    </div>`;
}

function render() {
  const root = document.getElementById("app");
  if (!root) return;

  if (state.loading) {
    root.innerHTML = `<div class="sp-root"><div class="sp-main"><div class="sp-body"><div class="sp-well" style="text-align:center;color:var(--sp-muted);padding:36px">Loading Guided SDLC Doc Portal…</div></div></div></div>`;
    return;
  }

  if (!state.hasProject || !state.initialized || state.docs.length === 0) {
    root.innerHTML = `<div class="sp-root">${renderSetupSurface()}</div>`;
    return;
  }

  const doc = state.docs[state.docIdx] || state.docs[0];
  const schema = state.schemas[doc.schema] || [];
  const secTpl = schema[state.secIdx] || { heading: "Section", purpose: "", example: "", starter: "" };

  let totalSecs = 0;
  let filledSecs = 0;
  state.docs.forEach((d) => {
    const sch = state.schemas[d.schema] || [];
    totalSecs += sch.length;
    (d.values || []).forEach((v) => {
      if (String(v || "").trim().length > 0) filledSecs++;
    });
  });

  const hasPopover = state.showMoreMenu || state.showInbox;
  const hasMapBackdrop = state.mapOpen && !state.mapPinned;
  const anyOverlay = hasPopover || hasMapBackdrop;
  const mapOnlyBackdrop = !hasPopover && hasMapBackdrop;

  // Group docs for Slide-Out Map
  const groups = [];
  state.docs.forEach((d, idx) => {
    let g = groups.find((x) => x.name === d.group);
    if (!g) {
      g = { name: d.group, items: [] };
      groups.push(g);
    }
    g.items.push({ doc: d, idx });
  });

  const treeHtml = groups
    .map(
      (g) => `
      <div>
        <div class="sp-group-title">${escapeHtml(g.name)}</div>
        ${g.items
          .map(({ doc: d, idx }) => {
            const total = (state.schemas[d.schema] || []).length;
            const filled = (d.values || []).filter((v) => String(v || "").trim().length > 0).length;
            const dCards = state.cards.filter((c) => c.doc_path === d.path);
            const dotCls = dCards.some((c) => c.card_type === "review")
              ? "is-warn"
              : dCards.some((c) => c.card_type === "draft")
                ? "is-draft"
                : "is-spike";
            return `
              <button type="button" class="sp-tree-item${idx === state.docIdx ? " is-active" : ""}"
                      data-action="select-doc" data-doc-idx="${idx}">
                <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escapeHtml(d.title)}</span>
                <span style="display:flex;align-items:center;gap:6px;flex-shrink:0">
                  ${dCards.length > 0 ? `<span class="sp-dot ${dotCls}"></span>` : ""}
                  ${filled < total ? `<span style="font-family:var(--sp-mono);font-size:11px;opacity:0.65">${filled}/${total}</span>` : ""}
                </span>
              </button>`;
          })
          .join("")}
      </div>`
    )
    .join("");

  // Top-right AI Cards Pill
  const topDotCls =
    state.cards.length === 0
      ? "is-spike"
      : state.cards.some((c) => c.card_type === "review")
        ? "is-warn"
        : state.cards.some((c) => c.card_type === "draft")
          ? "is-draft"
          : "is-spike";

  // Inbox Popover Items
  const inboxListHtml =
    state.cards.length === 0
      ? `<div class="sp-well" style="text-align:center;padding:12px;color:var(--sp-muted)">
           <div>All AI guidance cards cleared.</div>
           <button type="button" class="sp-link-btn" style="margin-top:6px" data-action="run-stage-gate">Verify Stage 5 Gate &rarr;</button>
         </div>`
      : state.cards
          .map((c) => {
            const tDoc = state.docs.find((d) => d.path === c.doc_path);
            return `
              <button type="button" class="sp-well" style="width:100%;text-align:left;padding:9px 11px;cursor:pointer;display:block;margin-bottom:6px"
                      data-action="jump-card" data-card-id="${escapeHtml(c.id)}">
                <div style="display:flex;align-items:center;justify-content:space-between;font-size:11px">
                  <span style="display:flex;align-items:center;gap:6px;font-family:var(--sp-mono)">
                    <span class="sp-dot ${dotClassForCard(c.card_type)}"></span>
                    <span>${escapeHtml(c.kind)}</span>
                  </span>
                  <span style="color:var(--sp-muted)">&rarr;</span>
                </div>
                <div style="font-weight:600;font-size:12px;margin-top:3px;color:var(--sp-text)">${escapeHtml(c.title)}</div>
                <div style="font-family:var(--sp-mono);font-size:11px;color:var(--sp-muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-top:2px">
                  ${escapeHtml(tDoc ? tDoc.title : c.doc_path)} / ${escapeHtml(c.section_heading)}
                </div>
              </button>`;
          })
          .join("");

  // Section Underline Tabs
  const tabsHtml = schema
    .map((s, sIdx) => {
      const isCur = sIdx === state.secIdx;
      const isEmpty = String(doc.values[sIdx] || "").trim().length === 0;
      const secCards = state.cards.filter(
        (c) => c.doc_path === doc.path && findCardSectionIndex(doc, c) === sIdx
      );
      const dotCls = secCards.some((c) => c.card_type === "review")
        ? "is-warn"
        : secCards.some((c) => c.card_type === "draft")
          ? "is-draft"
          : "is-spike";
      return `
        <button type="button" class="sp-tab${isCur ? " is-active" : ""}"
                data-action="select-sec" data-sec-idx="${sIdx}">
          <span>${escapeHtml(s.heading)}</span>
          ${secCards.length > 0 ? `<span class="sp-dot ${dotCls}"></span>` : ""}
          ${secCards.length === 0 && isEmpty ? `<span class="sp-dot is-empty"></span>` : ""}
        </button>`;
    })
    .join("");

  // Active Section AI Cards
  const activeCards = state.cards.filter(
    (c) => c.doc_path === doc.path && findCardSectionIndex(doc, c) === state.secIdx
  );
  const activeCardsHtml = activeCards
    .map((c) => {
      const isExp = state.expandedCardId === c.id;
      return `
        <div class="sp-ai-card">
          <div class="sp-ai-card-bar">
            <button type="button" class="sp-ai-card-title-btn" data-action="toggle-card" data-card-id="${escapeHtml(c.id)}">
              <span class="sp-dot ${dotClassForCard(c.card_type)}"></span>
              <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escapeHtml(c.title)}</span>
              <span style="font-family:var(--sp-mono);font-size:11px;color:var(--sp-muted)">&bull; ${escapeHtml(c.kind)}</span>
            </button>
            <div style="display:flex;align-items:center;gap:6px;flex-shrink:0">
              <button type="button" class="sp-btn is-small" data-action="toggle-card" data-card-id="${escapeHtml(c.id)}">
                ${isExp ? "Hide Options ▴" : "3 Options ▾"}
              </button>
              <button type="button" class="sp-btn is-small is-muted" title="Dismiss card"
                      data-action="dismiss-card" data-card-id="${escapeHtml(c.id)}">&times;</button>
            </div>
          </div>
          ${
            isExp
              ? `
            <div style="margin-top:10px;padding-top:10px;border-top:1px solid var(--sp-border)">
              <div style="color:var(--sp-muted);font-size:12px">${escapeHtml(c.message)}</div>
              <div class="sp-opt-grid">
                ${(c.options || [])
                  .map((opt, oIdx) => {
                    const pKey = `${c.id}-${oIdx}`;
                    const pOpen = state.previewOptionKey === pKey;
                    const verb = opt.mode === "append" ? "Append" : "Adopt";
                    return `
                      <div class="sp-opt-card${opt.recommended ? " is-rec" : ""}">
                        <div style="display:flex;flex-direction:column;gap:6px">
                          <div style="font-weight:600;font-size:12px">${escapeHtml(opt.label)}</div>
                          <div style="display:flex;flex-wrap:wrap;gap:4px">
                            ${opt.recommended ? `<span class="sp-badge">Recommended</span>` : ""}
                            ${opt.mode === "append" ? `<span class="sp-badge is-success">+ append</span>` : ""}
                          </div>
                          <div style="font-size:11.5px;color:var(--sp-muted)">${escapeHtml(opt.rationale)}</div>
                          <div>
                            <button type="button" class="sp-link-btn" data-action="toggle-preview" data-pkey="${escapeHtml(pKey)}">
                              ${pOpen ? "Hide Wording" : "Preview Wording"}
                            </button>
                          </div>
                          ${
                            pOpen
                              ? `<div class="sp-well sp-scrollbar" style="padding:10px;max-height:175px;overflow-y:auto">${renderMarkdownToHtml(opt.proposed_markdown)}</div>`
                              : ""
                          }
                        </div>
                        <div style="display:flex;gap:6px;padding-top:8px;border-top:1px solid var(--sp-border)">
                          <button type="button" class="sp-btn is-small ${opt.recommended ? "is-solid" : ""}" style="flex:1"
                                  data-action="adopt-opt" data-card-id="${escapeHtml(c.id)}" data-opt-idx="${oIdx}" data-tweak="0">
                            ${verb}
                          </button>
                          <button type="button" class="sp-btn is-small is-muted"
                                  data-action="adopt-opt" data-card-id="${escapeHtml(c.id)}" data-opt-idx="${oIdx}" data-tweak="1">
                            Tweak
                          </button>
                        </div>
                      </div>`;
                  })
                  .join("")}
              </div>
            </div>`
              : ""
          }
        </div>`;
    })
    .join("");

  // Stage-Gate Panel
  const gateHtml = state.showStageGate
    ? `
      <div class="sp-well">
        <div style="display:flex;align-items:center;justify-content:space-between;padding-bottom:8px;border-bottom:1px solid var(--sp-border)">
          <div style="display:flex;align-items:center;gap:8px;font-weight:600">
            <span class="sp-dot ${state.audit.all_passed ? "is-spike" : "is-warn"}"></span>
            <span>${
              state.audit.all_passed
                ? "Stage 5 Implementation Gate Passed — Ready to Code"
                : "Stage 5 Implementation Gate — Items Remaining Before Coding"
            }</span>
          </div>
          <button type="button" class="sp-btn is-small is-muted" data-action="close-stage-gate">&times;</button>
        </div>
        <div class="sp-gate-grid">
          ${(state.audit.checks || [])
            .map(
              (chk) => `
              <div class="sp-gate-cell">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;font-size:12px">
                  <span style="font-weight:500">${escapeHtml(chk.name)}</span>
                  <span style="font-family:var(--sp-mono);font-size:11px;color:${chk.passed ? "var(--sp-success)" : "var(--sp-warning)"}">
                    ${chk.passed ? "PASS" : `${chk.items.length} open`}
                  </span>
                </div>
                ${
                  !chk.passed
                    ? `<div style="display:flex;flex-wrap:wrap;gap:5px;margin-top:7px">
                        ${chk.items
                          .slice(0, 4)
                          .map(
                            (it) => `
                            <button type="button" class="sp-btn is-small is-muted"
                                    data-action="jump-gate-item"
                                    data-doc-idx="${it.doc_idx}"
                                    data-sec-idx="${it.sec_idx}"
                                    data-card-id="${escapeHtml(it.card_id || "")}">
                              ${escapeHtml(it.label)} &rarr;
                            </button>`
                          )
                          .join("")}
                      </div>`
                    : ""
                }
              </div>`
            )
            .join("")}
        </div>
      </div>`
    : "";

  // Spike Composer
  const spikeHtml = state.showSpikeComposer
    ? `
      <div class="sp-well" style="display:flex;flex-direction:column;gap:8px">
        <div style="display:flex;align-items:center;justify-content:space-between">
          <div style="display:flex;align-items:center;gap:8px;font-weight:600;font-size:12px">
            <span class="sp-dot is-spike"></span>
            <span>Capture Verified External System Fact &rarr; <code class="sp-code-inline">docs/architecture.md</code></span>
          </div>
          <button type="button" class="sp-btn is-small is-muted" data-action="close-spike">&times;</button>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <input id="sp-spike-input" class="sp-input" style="flex:1;min-width:200px" type="text"
                 placeholder="e.g., Vault AppRole auth/approle/login returns lease_duration in seconds; renew when TTL <= 30s" />
          <button type="button" class="sp-btn" data-action="submit-spike">Generate 3 Append Options &rarr;</button>
        </div>
      </div>`
    : "";

  // Reference Example Guide Box
  const exampleHtml = state.showExample
    ? `
      <div class="sp-well" style="display:flex;flex-direction:column;gap:10px;font-size:12px">
        <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:10px">
          <div style="color:var(--sp-muted)">
            <strong style="color:var(--sp-text)">Goal of this section:</strong> ${escapeHtml(secTpl.purpose)}
          </div>
          <div style="display:flex;gap:6px;flex-shrink:0">
            <button type="button" class="sp-btn is-small" data-action="insert-starter">Insert Starter</button>
            <button type="button" class="sp-btn is-small is-muted" data-action="toggle-example">&times;</button>
          </div>
        </div>
        <div style="padding-top:8px;border-top:1px solid var(--sp-border)">
          <div class="sp-proj-label" style="margin-bottom:6px">Reference Example:</div>
          <div style="padding:11px;border-radius:9px;background:var(--sp-card);border:1px solid var(--sp-border)">
            ${renderMarkdownToHtml(secTpl.example)}
          </div>
        </div>
      </div>`
    : "";

  const curVal = doc.values[state.secIdx] || "";
  let sectionMainBody = "";
  if (state.viewMode === "read") {
    if (curVal.trim()) {
      sectionMainBody = `<article class="sp-well sp-article-well">${renderMarkdownToHtml(curVal)}</article>`;
    } else {
      sectionMainBody = `
        <article class="sp-well sp-article-well" style="display:flex;align-items:center;justify-content:center">
          <div style="max-width:460px;width:100%;text-align:center;display:flex;flex-direction:column;gap:12px;padding:18px 8px">
            <div>
              <div style="font-weight:600;font-size:13px">${escapeHtml(secTpl.heading)} is blank</div>
              <div style="font-size:12px;color:var(--sp-muted);margin-top:3px">${escapeHtml(secTpl.purpose)}</div>
            </div>
            <input id="sp-empty-idea" class="sp-input" type="text"
                   placeholder="Optional 1-line rough idea (e.g., Authenticate to Vault via AppRole and test connection)..." />
            <div style="display:flex;justify-content:center;gap:8px;flex-wrap:wrap">
              <button type="button" class="sp-btn is-solid" data-action="draft-from-empty">Draft 3 Starters</button>
              <button type="button" class="sp-btn" data-action="toggle-edit">Write Manually</button>
            </div>
          </div>
        </article>`;
    }
  } else {
    sectionMainBody = `
      <div class="sp-edit-wrap">
        <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;font-size:11.5px;color:var(--sp-muted)">
          <span style="font-family:var(--sp-mono)">${escapeHtml(doc.path)} &rsaquo; ## ${escapeHtml(secTpl.heading)}</span>
          <div style="display:flex;align-items:center;gap:12px">
            <button type="button" class="sp-link-btn" data-action="propose-starters">Draft 3 Starters</button>
            <button type="button" class="sp-link-btn" data-action="toggle-example">${state.showExample ? "Hide Guide" : "Show Guide & Example"}</button>
            <button type="button" class="sp-link-btn" data-action="insert-starter">Insert Starter</button>
            <span id="sp-char-count" style="font-family:var(--sp-mono)">${curVal.trim().length} chars</span>
          </div>
        </div>
        <textarea id="sp-editor" class="sp-textarea" placeholder="Write Markdown or \`\`\`mermaid diagrams...">${escapeHtml(curVal)}</textarea>
      </div>`;
  }

  const isVeryFirst = state.docIdx === 0 && state.secIdx === 0;
  const isVeryLast = state.docIdx === state.docs.length - 1 && state.secIdx === schema.length - 1;
  let nextLabel = "End of Docs ✓";
  if (state.secIdx + 1 < schema.length) {
    nextLabel = `${schema[state.secIdx + 1].heading} →`;
  } else if (!isVeryLast) {
    nextLabel = `${state.docs[state.docIdx + 1].title} →`;
  }

  const fullMd = state.docScope === "full" ? assembleFullDocMarkdown(doc) : "";

  root.innerHTML = `
    <div class="sp-root">
      <div class="sp-backdrop${anyOverlay ? "" : " sp-hidden"}${mapOnlyBackdrop ? " is-map-only" : ""}" data-action="close-overlays"></div>

      <div class="sp-stage">
        <!-- SLIDE-OUT / SIDE-DOCKED PROJECT LIFECYCLE MAP -->
        <aside class="sp-drawer${state.mapOpen ? "" : " sp-hidden"}">
          <div class="sp-drawer-head">
            <div>
              <div class="sp-drawer-title">Project Lifecycle</div>
              <div class="sp-drawer-sub">${state.docs.length} docs &bull; ${filledSecs}/${totalSecs} sections</div>
            </div>
            <div style="display:flex;gap:5px">
              <button type="button" class="sp-btn is-small${state.mapPinned ? " is-solid" : " is-muted"}" data-action="toggle-pin">
                ${state.mapPinned ? "Unpin" : "Pin"}
              </button>
              <button type="button" class="sp-btn is-small is-muted" data-action="close-map">&times;</button>
            </div>
          </div>

          <!-- Project Switcher inside Map Drawer (Zero raw path typing!) -->
          <div class="sp-proj-box">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:6px">
              <div class="sp-proj-label" style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${escapeHtml(state.projectPath)}">
                Project: <strong style="color:var(--sp-text)">${escapeHtml(state.projectName || state.projectPath)}</strong>
              </div>
              <button type="button" class="sp-btn is-small is-muted" data-action="toggle-folder-browser">
                ${state.showFolderBrowser ? "Close ▴" : "Switch ▾"}
              </button>
            </div>
            ${
              state.workspaceRoot && state.workspaceRoot !== state.projectPath
                ? `<button type="button" class="sp-link-btn" style="text-align:left" data-action="switch-project" data-path="${escapeHtml(state.workspaceRoot)}">
                     &larr; Back to workspace root (${escapeHtml(state.workspaceRoot.split(/[\\/]/).filter(Boolean).pop() || "root")})
                   </button>`
                : ""
            }
            ${
              state.showFolderBrowser
                ? `
                  ${
                    (state.browser?.detected_projects || []).length > 0
                      ? `<div style="display:flex;flex-wrap:wrap;gap:4px">
                          ${(state.browser.detected_projects || [])
                            .slice(0, 8)
                            .map(
                              (p) => `
                              <button type="button" class="sp-btn is-small${p.path === state.projectPath ? " is-solid" : ""}"
                                      data-action="switch-project" data-path="${escapeHtml(p.path)}">
                                <span>${escapeHtml(p.name)}</span>
                                ${p.initialized ? `<span class="sp-dot is-spike"></span>` : ""}
                              </button>`
                            )
                            .join("")}
                         </div>`
                      : ""
                  }
                  ${renderVisualFolderBrowser(true)}`
                : ""
            }
          </div>

          <div class="sp-tree-scroll">${treeHtml}</div>

          <div class="sp-drawer-foot">
            ${
              state.showAddFeatureForm
                ? `<div style="display:flex;gap:5px">
                     <input id="sp-new-feat-slug" class="sp-input" style="padding:5px 8px;font-size:11.5px" type="text"
                            placeholder="feature-slug (e.g. vault-health)" />
                     <button type="button" class="sp-btn is-small is-solid" data-action="confirm-add-feature">Add</button>
                   </div>`
                : `<button type="button" class="sp-btn is-full is-muted" data-action="show-add-feature">+ Add Feature Slice</button>`
            }
            <button type="button" class="sp-btn is-full is-muted" data-action="run-stage-gate">Run Stage-Gate Check</button>
          </div>
        </aside>

        <!-- ELEVATED PORTAL MAIN CARD -->
        <main class="sp-main">
          <header class="sp-header">
            <div class="sp-header-left">
              <button type="button" class="sp-btn sp-crumb-btn" data-action="toggle-map" title="Open Project Lifecycle Map">
                <span style="color:var(--sp-muted)">&#9776;</span>
                <span class="sp-crumb-stage">${escapeHtml(doc.stage_badge)}</span>
                <span style="color:var(--sp-muted);opacity:0.4">/</span>
                <span class="sp-crumb-title">${escapeHtml(doc.title)}</span>
                <span style="color:var(--sp-muted);font-size:10px">&#9662;</span>
              </button>
              <span id="sp-toast" class="sp-toast${state.toast ? " is-visible" : ""}">${escapeHtml(state.toast || "Saved ✓")}</span>
            </div>

            <div class="sp-header-right">
              ${renderThemeSelectHtml()}

              <button type="button" class="sp-btn" data-action="toggle-inbox">
                <span class="sp-dot ${topDotCls}"></span>
                <span>${state.cards.length} ${state.cards.length === 1 ? "card" : "cards"}</span>
              </button>

              ${
                state.canAttach
                  ? `<button type="button" class="sp-btn is-muted" data-action="attach-context" title="Attach this section to your next chat message">Attach</button>`
                  : ""
              }

              <button type="button" class="sp-btn${state.viewMode === "edit" ? " is-solid" : ""}" data-action="toggle-edit">
                ${state.viewMode === "edit" ? "Done" : "Edit"}
              </button>

              <button type="button" class="sp-btn is-muted" data-action="toggle-more" title="View options &amp; AI workflows">&bull;&bull;&bull;</button>

              <!-- AI GUIDANCE INBOX POPOVER -->
              <div class="sp-popover sp-popover-inbox${state.showInbox ? "" : " sp-hidden"}">
                <div class="sp-pop-head">
                  <span>AI Guidance Inbox</span>
                  <button type="button" class="sp-btn is-small is-muted" data-action="run-stage-gate">Stage-Gate Check</button>
                </div>
                <div class="sp-scrollbar" style="max-height:290px;overflow-y:auto">${inboxListHtml}</div>
              </div>

              <!-- "•••" OPTIONS & AI WORKFLOWS POPOVER -->
              <div class="sp-popover sp-popover-more${state.showMoreMenu ? "" : " sp-hidden"}">
                <div>
                  <div class="sp-proj-label" style="margin-bottom:5px">Reading Scope</div>
                  <div class="sp-seg-grid">
                    <button type="button" class="sp-seg-btn${state.docScope === "section" ? " is-active" : ""}" data-action="set-scope" data-scope="section">Focused Section</button>
                    <button type="button" class="sp-seg-btn${state.docScope === "full" ? " is-active" : ""}" data-action="set-scope" data-scope="full">Full Document</button>
                  </div>
                </div>

                <div class="sp-pop-section">
                  <div class="sp-proj-label" style="padding:0 6px 2px">AI Workflows</div>
                  <button type="button" class="sp-menu-item" data-action="propose-starters">
                    <span>Draft 3 Starters (This Section)</span>
                    <span class="sp-dot is-draft"></span>
                  </button>
                  <button type="button" class="sp-menu-item" data-action="run-stage-gate">
                    <span>Run Stage-Gate Check</span>
                    <span style="font-family:var(--sp-mono);font-size:11px;color:var(--sp-muted)">4 checks</span>
                  </button>
                  <button type="button" class="sp-menu-item" data-action="open-spike">
                    <span>Capture Post-Spike Fact…</span>
                    <span class="sp-dot is-spike"></span>
                  </button>
                </div>

                <div class="sp-pop-section">
                  <button type="button" class="sp-menu-item" data-action="toggle-example">
                    <span>Section Guide &amp; Example</span>
                    <span style="font-family:var(--sp-mono);font-size:11px;color:var(--sp-muted)">${state.showExample ? "Shown" : "Hidden"}</span>
                  </button>
                  <button type="button" class="sp-menu-item" data-action="open-raw-file">
                    <span>Open Raw File in Side Tab</span>
                    <span style="font-family:var(--sp-mono);font-size:11px;color:var(--sp-muted)">.md</span>
                  </button>
                  <button type="button" class="sp-menu-item" data-action="copy-doc">
                    <span>Copy Full Markdown</span>
                    <span style="font-family:var(--sp-mono);font-size:11px;color:var(--sp-muted)">copy</span>
                  </button>
                  <button type="button" class="sp-menu-item" data-action="refresh-disk">
                    <span>Reload From Disk</span>
                    <span style="font-family:var(--sp-mono);font-size:11px;color:var(--sp-muted)">&#8635;</span>
                  </button>
                </div>
              </div>
            </div>
          </header>

          ${
            state.docScope === "section"
              ? `<nav class="sp-tabs-wrap"><div class="sp-tabs">${tabsHtml}</div></nav>`
              : ""
          }

          <div class="sp-body">
            ${
              state.errorBanner
                ? `<div class="sp-well" style="border-color:var(--sp-danger);color:var(--sp-danger);padding:10px 14px">${escapeHtml(state.errorBanner)}</div>`
                : ""
            }
            ${
              state.docScope === "section"
                ? `${gateHtml}${spikeHtml}${exampleHtml}${activeCardsHtml}${sectionMainBody}`
                : `
                  <div style="display:flex;align-items:center;justify-content:space-between;font-size:12px;color:var(--sp-muted)">
                    <code class="sp-code-inline">${escapeHtml(doc.path)}</code>
                    <button type="button" class="sp-link-btn" data-action="set-scope" data-scope="section">Return to Focused Sections</button>
                  </div>
                  ${
                    state.viewMode === "read"
                      ? `<article class="sp-well">${renderMarkdownToHtml(fullMd)}</article>`
                      : `<pre class="sp-pre">${escapeHtml(fullMd)}</pre>`
                  }`
            }
          </div>

          ${
            state.docScope === "section"
              ? `
            <footer class="sp-footer">
              <button type="button" class="sp-btn is-muted" data-action="step-sec" data-delta="-1"
                      style="visibility:${isVeryFirst ? "hidden" : "visible"}">&larr; Previous</button>
              <span style="font-family:var(--sp-mono);font-size:11.5px;color:var(--sp-muted)">${state.secIdx + 1} / ${schema.length}</span>
              <button type="button" class="sp-btn" data-action="step-sec" data-delta="1">${escapeHtml(nextLabel)}</button>
            </footer>`
              : ""
          }
        </main>
      </div>
    </div>`;

  // Wire live textarea & select inputs after DOM mount
  const editorEl = document.getElementById("sp-editor");
  if (editorEl) {
    editorEl.addEventListener("input", (ev) => {
      const val = ev.target.value;
      doc.values[state.secIdx] = val;
      state.dirtySection = true;
      const cc = document.getElementById("sp-char-count");
      if (cc) cc.textContent = `${val.trim().length} chars`;
      if (saveDebounceTimer) clearTimeout(saveDebounceTimer);
      saveDebounceTimer = setTimeout(() => {
        flushPendingEdit();
      }, 420);
    });
  }

  const recentSel = document.getElementById("sp-recent-select");
  if (recentSel) {
    recentSel.addEventListener("change", async (ev) => {
      await flushPendingEdit();
      await invokeUiAction({ action: "load_project", project_path: ev.target.value });
    });
  }

  const emptyIdea = document.getElementById("sp-empty-idea");
  if (emptyIdea) {
    emptyIdea.addEventListener("keydown", async (ev) => {
      if (ev.key === "Enter") {
        ev.preventDefault();
        await invokeUiAction({
          action: "propose_starters",
          project_path: state.projectPath,
          doc_path: doc.path,
          section_heading: secTpl.heading,
          rough_idea: emptyIdea.value.trim(),
        });
      }
    });
  }

  // Diagram hover path tracing
  root.querySelectorAll(".mm-node").forEach((nodeEl) => {
    const svgId = nodeEl.getAttribute("data-svg");
    const nodeId = nodeEl.getAttribute("data-node");
    nodeEl.addEventListener("mouseenter", () => highlightDiagramNode(svgId, nodeId));
    nodeEl.addEventListener("mouseleave", () => clearDiagramHighlight(svgId));
  });
}

// ============================================================================
// DELEGATED CLICK HANDLER
// ============================================================================
function wireDelegatedEvents() {
  const root = document.getElementById("app");
  if (!root) return;

  root.addEventListener("change", async (ev) => {
    const picker = ev.target.closest('[data-role="theme-picker"]');
    if (!picker) return;
    const chosen = picker.value;
    applyPortalTheme(chosen);
    if (state.connected) {
      const doc = state.docs[state.docIdx];
      const schema = doc ? state.schemas[doc.schema] || [] : [];
      const secTpl = schema[state.secIdx];
      try {
        await app.callServerTool({
          name: "sdlc_ui_action",
          arguments: {
            action: "set_theme",
            project_path: state.projectPath,
            doc_path: doc ? doc.path : "",
            section_heading: secTpl ? secTpl.heading : "",
            theme: chosen,
          },
        });
      } catch {
        // Ignore transient bridge errors; local theme remains applied
      }
    }
  });

  root.addEventListener("click", async (ev) => {
    const target = ev.target.closest("[data-action]");
    if (!target) return;
    const action = target.getAttribute("data-action");

    const doc = state.docs[state.docIdx];
    const schema = doc ? state.schemas[doc.schema] || [] : [];
    const secTpl = schema[state.secIdx];

    if (action === "close-overlays") {
      state.showMoreMenu = false;
      state.showInbox = false;
      if (!state.mapPinned) state.mapOpen = false;
      render();
      return;
    }

    if (action === "toggle-map") {
      state.showMoreMenu = false;
      state.showInbox = false;
      state.mapOpen = !state.mapOpen;
      render();
      return;
    }

    if (action === "close-map") {
      state.mapOpen = false;
      render();
      return;
    }

    if (action === "toggle-pin") {
      state.mapPinned = !state.mapPinned;
      if (state.mapPinned) state.mapOpen = true;
      render();
      return;
    }

    if (action === "toggle-inbox") {
      state.showMoreMenu = false;
      if (!state.mapPinned) state.mapOpen = false;
      state.showInbox = !state.showInbox;
      render();
      return;
    }

    if (action === "toggle-more") {
      state.showInbox = false;
      if (!state.mapPinned) state.mapOpen = false;
      state.showMoreMenu = !state.showMoreMenu;
      render();
      return;
    }

    if (action === "toggle-edit") {
      if (state.viewMode === "edit") {
        await flushPendingEdit();
        state.viewMode = "read";
        render();
      } else {
        state.viewMode = "edit";
        render();
        const ta = document.getElementById("sp-editor");
        if (ta) ta.focus();
      }
      return;
    }

    if (action === "set-scope") {
      await flushPendingEdit();
      state.docScope = target.getAttribute("data-scope") || "section";
      state.showMoreMenu = false;
      render();
      return;
    }

    if (action === "select-doc") {
      await flushPendingEdit();
      state.docIdx = Number(target.getAttribute("data-doc-idx") || 0);
      state.secIdx = 0;
      state.expandedCardId = null;
      state.previewOptionKey = null;
      if (!state.mapPinned) state.mapOpen = false;
      render();
      return;
    }

    if (action === "select-sec") {
      await flushPendingEdit();
      state.secIdx = Number(target.getAttribute("data-sec-idx") || 0);
      state.expandedCardId = null;
      state.previewOptionKey = null;
      render();
      return;
    }

    if (action === "step-sec") {
      await flushPendingEdit();
      const delta = Number(target.getAttribute("data-delta") || 1);
      state.expandedCardId = null;
      state.previewOptionKey = null;
      if (delta > 0) {
        if (state.secIdx + 1 < schema.length) state.secIdx++;
        else if (state.docIdx + 1 < state.docs.length) {
          state.docIdx++;
          state.secIdx = 0;
        }
      } else {
        if (state.secIdx - 1 >= 0) state.secIdx--;
        else if (state.docIdx - 1 >= 0) {
          state.docIdx--;
          const prevSch = state.schemas[state.docs[state.docIdx].schema] || [];
          state.secIdx = Math.max(0, prevSch.length - 1);
        }
      }
      render();
      return;
    }

    if (action === "toggle-example") {
      state.showExample = !state.showExample;
      state.showMoreMenu = false;
      render();
      return;
    }

    if (action === "insert-starter" && doc && secTpl) {
      const cur = doc.values[state.secIdx] || "";
      doc.values[state.secIdx] = cur.trim() ? `${cur.trim()}\n\n${secTpl.starter}` : secTpl.starter;
      state.viewMode = "edit";
      state.docScope = "section";
      state.dirtySection = true;
      await flushPendingEdit();
      render();
      const ta = document.getElementById("sp-editor");
      if (ta) ta.focus();
      return;
    }

    if (action === "toggle-card") {
      const cid = target.getAttribute("data-card-id");
      state.expandedCardId = state.expandedCardId === cid ? null : cid;
      state.previewOptionKey = null;
      render();
      return;
    }

    if (action === "toggle-preview") {
      const pkey = target.getAttribute("data-pkey");
      state.previewOptionKey = state.previewOptionKey === pkey ? null : pkey;
      render();
      return;
    }

    if (action === "jump-card") {
      await flushPendingEdit();
      const cid = target.getAttribute("data-card-id");
      const card = state.cards.find((c) => c.id === cid);
      if (card) {
        const dIdx = state.docs.findIndex((d) => d.path === card.doc_path);
        if (dIdx >= 0) {
          state.docIdx = dIdx;
          state.secIdx = findCardSectionIndex(state.docs[dIdx], card);
          state.docScope = "section";
          state.showInbox = false;
          state.expandedCardId = card.id;
          state.previewOptionKey = null;
          render();
        }
      }
      return;
    }

    if (action === "adopt-opt") {
      await flushPendingEdit();
      const cid = target.getAttribute("data-card-id");
      const oIdx = Number(target.getAttribute("data-opt-idx") || 0);
      const tweak = target.getAttribute("data-tweak") === "1";
      if (!tweak) state.viewMode = "read";
      await invokeUiAction(
        {
          action: "adopt_option",
          project_path: state.projectPath,
          card_id: cid,
          option_index: oIdx,
          tweak_only: tweak,
        },
        { enterEditAfter: tweak }
      );
      return;
    }

    if (action === "dismiss-card" && doc && secTpl) {
      const cid = target.getAttribute("data-card-id");
      await invokeUiAction(
        {
          action: "dismiss_card",
          project_path: state.projectPath,
          card_id: cid,
          doc_path: doc.path,
          section_heading: secTpl.heading,
        },
        { preserveCursor: true }
      );
      return;
    }

    if (action === "draft-from-empty" && doc && secTpl) {
      const inp = document.getElementById("sp-empty-idea");
      const idea = inp ? inp.value.trim() : "";
      await invokeUiAction({
        action: "propose_starters",
        project_path: state.projectPath,
        doc_path: doc.path,
        section_heading: secTpl.heading,
        rough_idea: idea,
      });
      return;
    }

    if (action === "propose-starters" && doc && secTpl) {
      await flushPendingEdit();
      state.showMoreMenu = false;
      await invokeUiAction({
        action: "propose_starters",
        project_path: state.projectPath,
        doc_path: doc.path,
        section_heading: secTpl.heading,
        rough_idea: "",
      });
      return;
    }

    if (action === "run-stage-gate") {
      await flushPendingEdit();
      state.showMoreMenu = false;
      state.showInbox = false;
      if (!state.mapPinned) state.mapOpen = false;
      await invokeUiAction(
        {
          action: "stage_gate_check",
          project_path: state.projectPath,
          doc_path: doc ? doc.path : "",
          section_heading: secTpl ? secTpl.heading : "",
        },
        { preserveCursor: true }
      );
      return;
    }

    if (action === "close-stage-gate") {
      state.showStageGate = false;
      render();
      return;
    }

    if (action === "jump-gate-item") {
      await flushPendingEdit();
      state.docIdx = Number(target.getAttribute("data-doc-idx") || 0);
      state.secIdx = Number(target.getAttribute("data-sec-idx") || 0);
      const cid = target.getAttribute("data-card-id");
      state.expandedCardId = cid || null;
      state.docScope = "section";
      render();
      return;
    }

    if (action === "open-spike") {
      state.showMoreMenu = false;
      state.docScope = "section";
      state.showSpikeComposer = true;
      render();
      const inp = document.getElementById("sp-spike-input");
      if (inp) inp.focus();
      return;
    }

    if (action === "close-spike") {
      state.showSpikeComposer = false;
      render();
      return;
    }

    if (action === "submit-spike") {
      const inp = document.getElementById("sp-spike-input");
      const rawFact = inp ? inp.value.trim() : "";
      state.showSpikeComposer = false;
      await invokeUiAction({
        action: "capture_spike_fact",
        project_path: state.projectPath,
        raw_fact: rawFact,
      });
      return;
    }

    if (action === "show-add-feature") {
      state.showAddFeatureForm = true;
      render();
      const inp = document.getElementById("sp-new-feat-slug");
      if (inp) inp.focus();
      return;
    }

    if (action === "confirm-add-feature") {
      const inp = document.getElementById("sp-new-feat-slug");
      const slug = inp ? inp.value.trim() : "new-feature";
      state.showAddFeatureForm = false;
      state.viewMode = "read";
      if (!state.mapPinned) state.mapOpen = false;
      await invokeUiAction({
        action: "add_feature",
        project_path: state.projectPath,
        slug,
      });
      return;
    }

    if (action === "init-project") {
      const sInp = document.getElementById("sp-setup-slug");
      const pVal = target.getAttribute("data-path") || state.projectPath || state.workspaceRoot;
      const sVal = sInp ? sInp.value.trim() : "first-feature";
      state.showFolderBrowser = false;
      await invokeUiAction({
        action: "scaffold_project",
        project_path: pVal,
        first_feature_slug: sVal,
      });
      return;
    }

    if (action === "toggle-folder-browser") {
      state.showFolderBrowser = !state.showFolderBrowser;
      render();
      return;
    }

    if (action === "browse-dir") {
      const bPath = target.getAttribute("data-path") || "";
      await invokeUiAction(
        {
          action: "browse_dir",
          project_path: state.projectPath,
          browse_path: bPath,
          doc_path: doc ? doc.path : "",
          section_heading: secTpl ? secTpl.heading : "",
        },
        { preserveCursor: true }
      );
      return;
    }

    if (action === "switch-project") {
      await flushPendingEdit();
      const pVal = target.getAttribute("data-path") || "";
      state.showFolderBrowser = false;
      if (!state.mapPinned) state.mapOpen = false;
      await invokeUiAction({ action: "load_project", project_path: pVal });
      return;
    }

    if (action === "refresh-disk") {
      await flushPendingEdit();
      state.showMoreMenu = false;
      await invokeUiAction(
        {
          action: "load_project",
          project_path: state.projectPath,
          doc_path: doc ? doc.path : "",
          section_heading: secTpl ? secTpl.heading : "",
        },
        { preserveCursor: true }
      );
      showToast("Reloaded ✓");
      return;
    }

    if (action === "copy-doc" && doc) {
      state.showMoreMenu = false;
      try {
        await navigator.clipboard.writeText(assembleFullDocMarkdown(doc));
        showToast("Copied .md ✓");
      } catch {
        // Ignore if clipboard blocked
      }
      render();
      return;
    }

    if (action === "open-raw-file" && doc && doc.abs_path) {
      state.showMoreMenu = false;
      render();
      const normalized = doc.abs_path.startsWith("/") ? `file://${doc.abs_path}` : `file:///${doc.abs_path.replace(/\\/g, "/")}`;
      try {
        await app.request(
          {
            method: "com.google.antigravity/toggle-aux-pane",
            params: { tabType: "fileView", uri: normalized },
          },
          { parse: (v) => v }
        );
      } catch {
        // Ignore if unsupported on global surface
      }
      return;
    }

    if (action === "attach-context" && state.canAttach && doc && secTpl) {
      const val = (doc.values[state.secIdx] || "").trim();
      try {
        await app.updateModelContext({
          content: [
            {
              type: "text",
              text:
                `[SDLC Doc Portal Focus]\n` +
                `Project: ${state.projectPath}\n` +
                `Document: ${doc.path}\n` +
                `Section: ## ${secTpl.heading}\n\n` +
                (val || "(Section is currently blank)"),
            },
          ],
        });
        showToast("Attached to Chat ✓");
      } catch {
        // Ignore
      }
    }
  });
}

// ============================================================================
// MCP APP LIFECYCLE HANDSHAKE
// ============================================================================
app.ontoolinput = () => {
  state.loading = true;
  render();
};

app.ontoolresult = (result) => {
  applyServerPayload(result?.structuredContent, false);
};

app.onhostcontextchanged = (ctx) => {
  syncHostContext(ctx);
};

async function boot() {
  applyPortalTheme(state.portalTheme);
  wireDelegatedEvents();
  render();
  try {
    await app.connect();
    state.connected = true;
    const caps = app.getHostCapabilities();
    state.canAttach = Boolean(caps?.updateModelContext);
    syncHostContext(app.getHostContext());
    render();
  } catch (err) {
    state.loading = false;
    state.errorBanner = `MCP App bridge status: ${err?.message || String(err)}`;
    render();
  }
}

if (typeof document !== "undefined") {
  boot();
}
