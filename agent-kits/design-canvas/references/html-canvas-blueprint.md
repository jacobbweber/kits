# Interactive HTML Canvas Blueprint (`design-canvas`)

Read this reference during **Step 5** when rendering `format = html`.

---

## 1. Choosing Standalone Offline vs. Host-Themed Mode

| Environment | CSS Strategy | Where to Save |
| :--- | :--- | :--- |
| **Standalone Portable *(Default for VS Code, local repos, corporate laptops, offline Chrome/Edge)*** | **Zero external CDNs.** Embed ~90 lines of clean vanilla CSS inside `<style>` with built-in Light & Dark CSS variables (`[data-theme="dark"]` / `[data-theme="light"]`) plus a header **Theme Toggle** button. Works 100% offline on any OS. | Save to `docs/visuals/<feature>-<increment>-canvas.html` (or user-requested path). |
| **Antigravity Artifact (`generative_ui` side pane)** | Include ONLY the allowlisted gstatic Tailwind script (`https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js`) and use Antigravity's injected semantic variables (`--background`, `--card`, `--content`, `--border`, `--foreground`, `--muted-foreground`, `--primary`, `--accent`, `--error`, `--chart-1..4`, `--code-foreground`) with `window.addEventListener('themechange', renderAll)`. Never declare `:root` color overrides or `h-screen`/`100vh`. | Save in the conversation artifact directory with `UserFacing: true`, `RequestFeedback: false` (standalone side-pane link, no `<agent-embed>`). |

---

## 2. Canonical Inline Data Schema (`NODES` + `FLOWS`)

Structure the inline JavaScript around two clean, declarative data objects so the canvas is trivial to inspect, extend, or debug:

```js
const NODES = [
  {
    id: 'short-kebab-id',             // Unique key referenced by plugsFrom, plugsTo, FLOWS
    title: 'ComponentOrTypeName',     // Exact symbol or concise component name
    layer: 'web|app|core|infra',      // Matches one container ID on the canvas
    layerLabel: 'Layer Display Name',
    kind: 'design|engineering',       // Controls dashed vs. solid border & Kind Filter
    kindLabel: 'Design · Seam Contract',
    file: 'src/Path/To/File.ext',     // Real or projected repo path
    folderGroup: 'src/ProjectFolder', // Groups items in left Repo Folder Scaffold column
    shortFile: 'Subfolder/File.ext',
    isProjected: false,               // Optional: true for pre-code specs (shows "Projected" badge)
    summary: '1 crisp sentence explaining what this piece does.',
    why: '1–2 sentences explaining WHY it lives in this layer.',
    plugsFrom: ['caller-node-id'],    // Upstream node IDs (must exist in NODES!)
    plugsTo: ['dependency-node-id'],  // Downstream node IDs (must exist in NODES!)
    breaks: 'Concrete failure that occurs if this piece is skipped or deleted.',
    code: `// 8–22 lines of real or projected code showing the exact contract or implementation`
  }
];

const FLOWS = {
  'flow-key': {
    title: 'Flow 1: Actor performs concrete action (Key constraint)',
    order: ['node-1', 'node-2', 'node-3'],         // Every ID must exist in NODES!
    narrative: [
      'Step 1 narrative explaining what happens to the packet here',
      'Step 2 narrative...',
      'Step 3 narrative...'
    ]
  }
};
```

---

## 3. Required Interactive Capabilities (6-Point Checklist)

Every rendered HTML canvas must include these six interactive behaviors:
1. **Kind Filter Pills:** `All Pieces (N)` | `Design Only (D)` | `Engineering Only (E)` — dims non-matching cards (`opacity: 0.28`) while preserving spatial layout so the user sees where contracts sit relative to plumbing.
2. **Toggleable Left Repo Folder Scaffold:** Checkbox (`Show Repo Folder Scaffold (Left)`). Clicking any file on the left selects the matching conceptual card on the center canvas and opens it in the right inspector; unchecking hides the folder tree and expands the conceptual canvas cleanly.
3. **Clickable `🧩` Inter-Layer Seam Strip(s):** Dedicated pill buttons sitting visually *between* layer containers highlighting the key shared contracts/interfaces.
4. **End-to-End Flow Tracer:** Buttons for `Off` + `1–3` concrete flows. Activating a flow dims unrelated nodes, renders numbered step badges (`1`, `2`, `3`...) on participating cards, and displays a clickable horizontal step bar + step-specific note in the inspector.
5. **Visual Connection Highlighting:** Selecting any node outlines it with `--primary` and subtly highlights its immediate `plugsFrom` + `plugsTo` neighbors so callers and dependencies jump out visually.
6. **Sticky Right Inspector Panel:** Shows Kind & Layer badges, File path, Active Trace step (if tracing), **Why It Exists**, clickable **Upstream / Downstream** puzzle-piece pills, a highlighted **What Breaks If You Skip or Remove This?** alert box, and a syntax-safe escaped **Code Preview** (`<pre><code>`).

---

## 4. Integrity Self-Checks Before Finishing
- Escape `<`, `>`, and `&` before injecting code snippets into `innerHTML` (`escapeHtml`).
- Verify every ID inside `plugsFrom`, `plugsTo`, `FLOWS[k].order`, and seam buttons exists in `NODES`.
- Confirm minimum readable typography (`12px` minimum) and responsive stacking on narrower viewports.
