# Interactive HTML Canvas Blueprint (`sdlc-design-canvas`)

Read this reference during **Step 5** when rendering `format = html`. Produce a **single self-contained HTML file** with **zero external CDNs**, zero external scripts, zero external stylesheets, and zero external web fonts.

---

## 1. Output Location & Unified Zero-CDN CSS Architecture

| Delivery Context | Output Location |
| :--- | :--- |
| **Standalone Portable *(Default — offline browsers, Git docs, corporate networks)*** | `docs/visuals/<feature>-<inc>-design-canvas.html` (or user-specified path). |
| **Host Side-Pane Preview** | User-facing HTML preview file; automatically inherits host semantic tokens while keeping built-in offline Dark/Light fallback. |

### Unified Offline + Host-Themed Token Sheet
Never overwrite `:root` host tokens (`--background`, `--card`, `--content`, `--foreground`, `--border`, `--primary`), never trap the page inside `height: 100vh` / `overflow: hidden`, and never reference unguaranteed tokens with dark-only fallbacks. Derive soft tints cleanly via `@supports (color: color-mix(...))` with safe RGBA fallbacks:

```css
body {
  /* Built-in offline standalone fallback palette (Dark default) */
  --st-bg: #0b1120;
  --st-canvas: #0f172a;
  --st-surface: #162033;
  --st-border: #334155;
  --st-text: #f1f5f9;
  --st-muted: #94a3b8;
  --st-primary: #38bdf8;
  --st-primary-fg: #082f49;
  --st-design: #22d3ee;     /* Dashed Design contracts */
  --st-eng: #34d399;        /* Solid Engineering plumbing */
  --st-layer-3: #a78bfa;    /* Coordination / Crossbar accent */
  --st-layer-4: #fbbf24;    /* Entry Surface accent */
  --st-danger: #f43f5e;     /* What Breaks Without This? callout */
  --st-code: #7dd3fc;

  /* Automatically inherit host side-pane semantic tokens when present */
  --dc-bg: var(--background, var(--st-bg));
  --dc-canvas: var(--content, var(--st-canvas));
  --dc-surface: var(--card, var(--st-surface));
  --dc-surface-alt: var(--dc-canvas);
  --dc-border: var(--border, var(--st-border));
  --dc-text: var(--foreground, var(--st-text));
  --dc-muted: var(--muted-foreground, var(--st-muted));
  --dc-primary: var(--primary, var(--st-primary));
  --dc-primary-fg: var(--primary-foreground, var(--st-primary-fg));
  --dc-design: var(--chart-1, var(--st-design));
  --dc-eng: var(--chart-2, var(--st-eng));
  --dc-layer-3: var(--chart-3, var(--st-layer-3));
  --dc-layer-4: var(--chart-4, var(--st-layer-4));
  --dc-danger: var(--error, var(--st-danger));
  --dc-code: var(--code-foreground, var(--st-code));

  /* Safe legacy RGBA fallbacks before progressive color-mix() enhancement */
  --dc-primary-soft: rgba(56, 189, 248, 0.14);
  --dc-design-soft: rgba(34, 211, 238, 0.14);
  --dc-eng-soft: rgba(52, 211, 153, 0.14);
  --dc-danger-soft: rgba(244, 63, 94, 0.10);
  --dc-shadow: 0 4px 18px rgba(0, 0, 0, 0.16);
}

@supports (color: color-mix(in srgb, red 50%, blue)) {
  body {
    --dc-surface-alt: color-mix(in srgb, var(--dc-text) 6%, var(--dc-surface));
    --dc-primary-soft: color-mix(in srgb, var(--dc-primary) 14%, transparent);
    --dc-design-soft: color-mix(in srgb, var(--dc-design) 15%, transparent);
    --dc-eng-soft: color-mix(in srgb, var(--dc-eng) 15%, transparent);
    --dc-danger-soft: color-mix(in srgb, var(--dc-danger) 10%, transparent);
  }
}

html[data-host-polarity="light"] body {
  /* High-contrast Light fallback tokens when a Light host omits --chart-* or --code-foreground */
  --st-bg: #eef2f6;
  --st-canvas: #f8fafc;
  --st-surface: #ffffff;
  --st-border: #cbd5e1;
  --st-text: #0f172a;
  --st-muted: #475569;
  --st-primary: #0284c7;
  --st-primary-fg: #ffffff;
  --st-design: #0891b2;
  --st-eng: #059669;
  --st-layer-3: #7c3aed;
  --st-layer-4: #b45309;
  --st-danger: #e11d48;
  --st-code: #0369a1;
}

html[data-theme="light"] body {
  --dc-bg: #eef2f6;
  --dc-canvas: #f8fafc;
  --dc-surface: #ffffff;
  --dc-surface-alt: #eef2f7;
  --dc-border: #cbd5e1;
  --dc-text: #0f172a;
  --dc-muted: #475569;
  --dc-primary: #0284c7;
  --dc-primary-fg: #ffffff;
  --dc-design: #0891b2;
  --dc-eng: #059669;
  --dc-layer-3: #7c3aed;
  --dc-layer-4: #b45309;
  --dc-danger: #e11d48;
  --dc-code: #0369a1;
  --dc-shadow: 0 4px 16px rgba(15, 23, 42, 0.08);
}

html[data-theme="dark"] body {
  --dc-bg: #0b1120;
  --dc-canvas: #0f172a;
  --dc-surface: #162033;
  --dc-surface-alt: #1e293b;
  --dc-border: #334155;
  --dc-text: #f1f5f9;
  --dc-muted: #94a3b8;
  --dc-primary: #38bdf8;
  --dc-primary-fg: #082f49;
  --dc-design: #22d3ee;
  --dc-eng: #34d399;
  --dc-layer-3: #a78bfa;
  --dc-layer-4: #fbbf24;
  --dc-danger: #f43f5e;
  --dc-code: #7dd3fc;
  --dc-shadow: 0 6px 24px rgba(0, 0, 0, 0.28);
}
```

### First-Click Accurate Light/Dark Toggle & Host Polarity Sync
Detect computed background luminance using a `1×1` offscreen `<canvas>` so modern CSS Color 4 tokens (`oklch()`, `color(srgb ...)`) flip cleanly on the very first click. Also sync `data-host-polarity` whenever no manual `data-theme` is pinned so Light hosts that omit `--chart-*` or `--code-foreground` never inherit pale Dark-mode fallback accents:

```js
function detectCurrentTheme() {
  const attr = document.documentElement.getAttribute('data-theme');
  if (attr === 'light' || attr === 'dark') return attr;
  const probe = document.createElement('canvas');
  probe.width = probe.height = 1;
  const ctx = probe.getContext('2d');
  if (!ctx) return 'dark';
  ctx.fillStyle = getComputedStyle(document.body).backgroundColor || '#0b1120';
  ctx.fillRect(0, 0, 1, 1);
  const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
  const lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return lum > 0.55 ? 'light' : 'dark';
}

function syncThemeButton() {
  const current = detectCurrentTheme();
  if (!document.documentElement.getAttribute('data-theme')) {
    document.documentElement.setAttribute('data-host-polarity', current);
  } else {
    document.documentElement.removeAttribute('data-host-polarity');
  }
  const btn = document.getElementById('theme-toggle');
  btn.textContent = current === 'dark' ? '☀ Light' : '☾ Dark';
  btn.setAttribute('aria-pressed', String(current === 'light'));
}

window.addEventListener('themechange', () => {
  document.documentElement.removeAttribute('data-theme');
  syncThemeButton();
  scheduleConnectorDraw();
});
```

---

## 2. Canonical Embedded JSON Data Schema (`<script id="canvas-data" type="application/json">`)

Always store the canvas model in a single `<script id="canvas-data" type="application/json">` element parsed via `JSON.parse(document.getElementById('canvas-data').textContent)`. This prevents JS template-literal interpolation bugs on `${...}` code snippets and enables deterministic verification by `scripts/validate_canvas.py`. Escape any `</` inside JSON strings as `<\/` so HTML parsers never terminate `<script>` prematurely.

```json
{
  "meta": {
    "badge": "F01 / inc-01",
    "stack": "A-Frame · C# / .NET",
    "title": "Design & Engineering Canvas — External Provider Connection & Catalog",
    "subtitle": "Click any card, puzzle-piece seam, or repo file to inspect WHY it exists, WHAT breaks without it, and its projected code.",
    "scope": "spec",
    "architectureStyle": "a-frame",
    "defaultSelectedId": "client-iface"
  },
  "rows": [
    {
      "layout": "full",
      "layers": [
        { "id": "web", "title": "Layer 4 · Entry Surface (App.Web)", "badge": "Thin Host", "subtitle": "UI rendering, HTTP routes & auth gate — zero business rules.", "accent": "var(--dc-layer-4)" }
      ]
    },
    {
      "layout": "full",
      "layers": [
        { "id": "app", "title": "Layer 3 · Coordination Crossbar (App.Application)", "badge": "Crossbar", "subtitle": "Only place where Core rules and Infrastructure I/O meet.", "accent": "var(--dc-layer-3)" }
      ]
    },
    {
      "layout": "split",
      "layers": [
        { "id": "core", "title": "Left Leg · Pure Logic (App.Core)", "badge": "Zero I/O", "subtitle": "Deterministic rules & shapes. References nothing.", "accent": "var(--dc-design)" },
        { "id": "infra", "title": "Right Leg · External I/O (App.Infrastructure)", "badge": "Dumb Plumbing", "subtitle": "Database & external HTTP clients. Zero business decisions.", "accent": "var(--dc-eng)" }
      ]
    }
  ],
  "seams": [
    {
      "afterRow": 0,
      "leadText": "plugs into Application via:",
      "trailText": "(never raw DB entities)",
      "items": [
        { "nodeId": "dto", "label": "CatalogItemSummaryDto" }
      ]
    }
  ],
  "folderGroups": [
    "src/App.Core",
    "src/App.Infrastructure",
    "src/App.Application",
    "src/App.Web"
  ],
  "nodes": [
    {
      "id": "client-iface",
      "title": "IExternalCatalogClient",
      "layer": "infra",
      "layerLabel": "App.Infrastructure (Seam)",
      "kind": "design",
      "kindLabel": "Design · Substitution Seam",
      "status": "projected",
      "file": "src/App.Infrastructure/Integrations/IExternalCatalogClient.cs",
      "folderGroup": "src/App.Infrastructure",
      "shortFile": "Integrations/IExternalCatalogClient.cs",
      "summary": "Minimal interface seam so Live HTTP and Offline Fake clients snap interchangeably.",
      "why": "Exists strictly because two real implementations (Live HTTP + Demo Fake) plug into ProviderClientFactory.",
      "plugsFrom": ["factory"],
      "plugsTo": ["config"],
      "breaks": "Without this interface seam, local development and CI tests crash on missing provider credentials or force DemoMode branches into live HTTP code.",
      "codeLanguage": "csharp",
      "code": "public interface IExternalCatalogClient : IProviderClient\n{\n    ExternalCatalogConfig Config { get; }\n}"
    }
  ],
  "flows": [
    {
      "id": "test-conn",
      "label": "1. Admin Tests Connection",
      "title": "Flow 1: Admin clicks Test connection on /admin/integrations (Zero writes)",
      "order": ["web-ui", "factory", "client-iface"],
      "narrative": [
        "Admin triggers Test connection from /admin/integrations.",
        "ProviderClientFactory resolves the configured provider instance.",
        "Factory snaps into IExternalCatalogClient to pick Live or Fake."
      ]
    }
  ]
}
```

---

## 3. Focused SVG Connector Overlay (Zero-Spaghetti, Obstacle-Aware Routing)

Overlay a toggleable SVG layer over the conceptual canvas using `position: absolute; inset: 0;` (never put the SVG in CSS Grid flow—setting `viewBox` on an in-flow grid item creates a height feedback loop that leaves giant blank gaps when the canvas widens):

```css
.canvas-stage {
  position: relative;
}
.canvas-layers {
  position: relative;
  z-index: 1;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.connector-overlay {
  position: absolute;
  inset: 0;
  z-index: 10;
  width: 100%;
  height: 100%;
  pointer-events: none;
  overflow: visible;
}
```

### Anti-Hairball & Obstacle-Aware Focus Rules
- **Never draw all graph edges at once.** Render connectors strictly for the active mental context:
  - **Node Focus Mode (`activeFlow === 'none'`):** Draw incoming edges (`plugsFrom → selected`, styled subtly with `--dc-layer-3`) and outgoing edges (`selected → plugsTo`, styled crisply with `--dc-primary`).
  - **Flow Trace Mode (`activeFlow !== 'none'`):** Draw only the ordered sequential path (`order[0] → order[1] → ... → order[n-1]`) in `--dc-primary` with directional arrowheads.
- **Obstacle-Aware Candidate Scoring (Zero Card-Text & Seam-Pill Slash-Throughs):** Compute every card's bounds (`[data-node-card]`), every `.seam-strip` vertical band, and every `.seam-pill` rect relative to `.canvas-layers` (`rect.left - stageRect.left`, `rect.top - stageRect.top`). Keep `padding: 2px 14px` on `.seam-strip` so left/right outer gutters stay strictly clear of pills and text at all widths. Generate clean candidate curves between source `a` and target `b`:
  1. **Direct vertical (`bottom → top` / `top → bottom`)** and **direct horizontal (`right → left` / `left → right`)** — when two cards sit in horizontally disjoint columns (e.g., A-Frame Left Leg ↔ Right Leg), the center gap between columns is open; prefer horizontal exit/entry through that channel.
  2. **Seam-bypass corridor routes (`yAbove` / `yBelow` + clear X-gates or same-side outer gutters)** — whenever a wire crosses a `.seam-strip`, merge pill horizontal intervals to find clear X-gates (outside/between pills plus left/right outer gutters), step horizontally in the open flex gap above (`band.top - 6`) and below (`band.bottom + 6`) the strip, and join either the center split channel (`midX`) or the target's same-side outer gutter so Node Focus and Flow modes achieve zero `.seam-pill` crossings.
  3. **Same-side outer-gutter tracks (`left → left` / `right → right`)** kept strictly inside stage padding so curves never bleed into the adjacent Inspector column or shoot horizontally across an opposite split-leg column.
  Sample densely along every rendered segment—including exact quadratic corner fillets `Q`, not sharp polyline vertices—and count intersections against **outward-inflated** (`±3px`) non-endpoint `[data-node-card]` rects (weight `10000`, ignoring only points within `3px` of the wire's own endpoints), all `.seam-pill` rects across the full curve (weight `2000`), and `.seam-text` spans (weight `300`), then render the lowest-cost route.
- **Zero-Lag Responsive Sync:** Attach a `ResizeObserver` to `.canvas-layers` throttled via `requestAnimationFrame` so toggling the Left Folder Scaffold, expanding the Flow banner, or resizing the viewport re-draws wires cleanly. Respect `@media (prefers-reduced-motion: reduce)`.

---

## 4. Safe HTML Escaping & Event Delegation (Mandatory)

1. Escape **every** dynamic field rendered into `innerHTML`—including titles, summaries, file paths, `why`, `breaks`, flow narratives, AND code snippets—never just `code`:
   ```js
   function escapeHtml(value) {
     return String(value ?? '')
       .replace(/&/g, '&amp;')
       .replace(/</g, '&lt;')
       .replace(/>/g, '&gt;')
       .replace(/"/g, '&quot;')
       .replace(/'/g, '&#39;');
   }
   ```
2. Use `data-select-node="..."`, `data-kind="..."`, and `data-flow="..."` with delegated `document.addEventListener('click', ...)` handlers instead of inline `onclick="..."` strings.

---

## 5. Seven Required Interactive Behaviors

1. **Kind Filter:** `All` | `Design Only` | `Engineering Only` with live item counts; softly dims non-matching cards and folder files while preserving spatial memory. **Never dim the currently selected card** (`!isSel && (dimKind || dimFlow)`).
2. **Toggleable Left Repo Folder Scaffold:** Checkbox/button toggling the left disk-tree column; clicking any file highlights its conceptual card and updates the Inspector.
3. **Clickable `🧩` Seam Strips:** Inter-layer contract pills rendered dynamically from `seams` between conceptual rows.
4. **End-to-End Flow Tracer:** `Off` + `1–3` numbered flows with a clickable step ribbon (`1 → 2 → 3`, using concise readable labels like `node.shortTitle || node.title.split(' (')[0]`), Prev/Next buttons, numbered card badges, and active-step narrative in the Inspector.
5. **Contextual Focus + Toggleable SVG Wires:** Outlines the selected card (`--dc-primary`), highlights immediate `plugsFrom` / `plugsTo` neighbors, and draws obstacle-aware SVG connectors when **Show Wires** is on. Pressing `Escape` clears active flow trace.
6. **Sticky Right Deep Inspector:** Kind, Layer, and Status badges (`Projected` / `Added` / `Modified` / `Existing`), monospace file path, **Why This Piece Exists**, clickable **Upstream (`plugsFrom`) / Downstream (`plugsTo`)** pills, highlighted **What Breaks Without This?** card, and HTML-escaped **Code Preview** with a resilient **Copy** button (`navigator.clipboard.writeText` with automatic hidden `<textarea>` + `document.execCommand('copy')` fallback for `file://` URLs and sandboxed frames).
7. **Zero-CDN Offline + Host-Themed Light/Dark Toggle:** Crisp toggle button in the top bar that works offline, syncs `data-host-polarity` for Light hosts missing `--chart-*`, and resets cleanly on host `themechange`.

---

## 6. Responsive 3-Column Grid Layout

- Desktop (`>= 1180px`): `[Left Folder Scaffold: 270px] [Center Conceptual Canvas: minmax(0, 1.35fr)] [Right Sticky Inspector: minmax(340px, 0.95fr)]`. When the Left Folder Scaffold is hidden, collapse smoothly to `[Center: minmax(0, 1.45fr)] [Right: minmax(360px, 1fr)]`.
- Tablet / Narrow (`< 1180px`): Stack cleanly into 1 column using `grid-template-columns: minmax(0, 1fr)` (never bare `1fr`, which defaults to `minmax(auto, 1fr)`) and set `min-width: 0` on `.panel`, `.canvas-stage`, `.folder-col`, `.inspector-col`, and `.insp-stack` plus `max-width: 100%; overflow-x: auto` on `.code-block` so long code snippets scroll internally with zero horizontal page overflow.

---

## 7. Deterministic Verification Gate (Required)

Run after writing the `.html` file (resolving `<skill-dir>` from `sdlc-design-canvas`'s installed directory; use `python3` if `python` is unavailable):

```bash
python <skill-dir>/scripts/validate_canvas.py <path/to/canvas.html> --strict
```

Fix every error or warning (broken IDs, asymmetric `plugsFrom`/`plugsTo`, CDN URLs, unescaped `</script>`, or missing flow narratives) until exit code `0`.
