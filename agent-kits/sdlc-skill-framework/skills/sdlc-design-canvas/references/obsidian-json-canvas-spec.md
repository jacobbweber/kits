# Obsidian JSON Canvas 1.0 Specification (`sdlc-design-canvas`)

Read this reference during **Step 5** when rendering `format = obsidian` (`docs/visuals/<feature>-<inc>-design-canvas.canvas`).

---

## 1. Strict JSON Canvas 1.0 Compliance Rules

A `.canvas` file is a single UTF-8 JSON object with `"nodes"` and `"edges"` arrays matching the open **JSON Canvas 1.0** standard (`jsoncanvas.org/spec/1.0/`):

| Element | Required Fields | Allowed Optional Fields & Constraints |
| :--- | :--- | :--- |
| **Any Node** | `id` *(unique str)*, `type` *(`"text" \| "file" \| "link" \| "group"`)*, `x`, `y` *(integers)*, `width`, `height` *(positive integers)* | `color`: preset string `"1"`–`"6"` OR 6-digit CSS hex `"#RRGGBB"` (never `#RGB` or raw integer `5`). |
| **`group` Node** | Same as Any Node | `label` *(str)*, `background` *(str)*, `backgroundStyle` *(`"cover" \| "ratio" \| "repeat"`)*. |
| **`text` Node** | Same as Any Node + `text` *(non-empty Markdown str)* | Escape newlines as `\n` and quotes as `\"`. |
| **`file` Node** | Same as Any Node + `file` *(vault path str)* | `subpath` *(must start with `#`)*. |
| **`link` Node** | Same as Any Node + `url` *(URL str)* | — |
| **Edge** | `id` *(globally unique str)*, `fromNode` *(valid node ID)*, `toNode` *(valid node ID, `!= fromNode`)* | `fromSide`, `toSide` *(`"top" \| "right" \| "bottom" \| "left"`)*; `fromEnd`, `toEnd` *(`"none" \| "arrow"`; defaults `"none"` / `"arrow"`)*; `color` *(canvasColor)*; `label` *(concise str `<= 42` chars)*. |

### Five Non-Negotiable Obsidian Stability Laws
1. **Global ID Uniqueness:** Every `id` across BOTH `nodes` and `edges` combined must be unique.
2. **Z-Index Array Order (Groups FIRST):** JSON Canvas renders `nodes[]` from index `0` (bottom) to `n-1` (top). Always emit **ALL `type: "group"` objects BEFORE ALL `type: "text"` cards**. Emitting a group after its child card obscures the card and breaks click selection in Obsidian.
3. **Zero Group-to-Group Overlap:** Groups use implicit geometric containment (no parent IDs). Two overlapping groups trigger Obsidian drag/hit-test corruption. Keep `>= 60px` horizontal and `>= 100px` vertical separation between sibling groups.
4. **Zero Card-to-Card Overlap & Strict Containment:** Every card placed inside a group must sit **100% inside** the group's bounding box with safe inner clearance: `PAD_TOP >= 56px` (clears group header label) and `PAD_X = PAD_BOTTOM >= 28px`.
5. **Integer Coordinates Only:** Never emit floating-point numbers (`420.5`) or booleans for `x`, `y`, `width`, or `height`.

---

## 2. Semantic Obsidian Preset Colors (`"1"`–`"6"`)

| Preset | Theme Hue | Semantic Assignment |
| :---: | :--- | :--- |
| `"5"` | Cyan | **Design** cards (Contracts, Interfaces, Records, Pure Rules, Entities) & `Pure Core` group |
| `"4"` | Green | **Engineering** cards (Clients, Services, DB Context/Migrations, Fakes, UI, Wiring) & `Infrastructure / Adapters Out` group |
| `"6"` | Purple | `Entry / Web / CLI` layer group |
| `"3"` | Yellow | `Application / Coordination / Use Cases` layer group |
| `"2"` | Orange | Left Reference Column (`Repo Folder Scaffold` group) |
| `"1"` | Red | Optional `End-to-End Flow Traces` or high-risk breakage callout group |

---

## 3. Deterministic Non-Overlapping Coordinate Math (`6–18` Nodes)

Use these exact layout constants and integer formulas so `6–18` component cards never collide, clip text, or crush edge labels across any architecture style:

### Shared Constants
```text
LEFT_X      = 0        LEFT_W      = 440     # Reference column (Folders + Flow Traces; card_w = 384)
MAIN_X      = 520      MAIN_W      = 1200    # Base conceptual canvas (widen MAIN_X >= 760 if left->left bypass edges run beside Left Column)
PAD_X       = 28       PAD_TOP     = 56      PAD_BOTTOM  = 28
GAP_X       = 48       GAP_Y       = 48      ROW_GAP_Y   = 100    # Use GAP_X >= 140 on horizontal labeled edges
SPLIT_GAP_X = 60       LEG_W       = 570     # Use SPLIT_GAP_X >= 150 when labeled edges cross between legs
```

### Wrapped-Line Card Height & Group Packing Formulas
1. **Wrapped-Line Card Height (`H` — Prevents Obsidian Scrollbar Clipping):**
   - Obsidian cards use `~48px` horizontal padding (`inner_w = card_w - 48`), `~8.3px`/char proportional body text (`cpl = floor(inner_w / 8.3)`), `~10.5px`/char H3 headings, and `~24px` line height.
   - Never estimate height from raw `\n` count alone—compute wrapped lines per paragraph (`ceil(len(line) / cpl)`), plus `12px` per blank paragraph break, plus `40px` vertical card padding, and round up to a clean multiple of `20px`.
   - Typical non-clipping component card heights: **`320–340px`** at `card_w >= 500`, **`400–440px`** at `card_w = 350–390`.
2. **Full-Width Band (`MAIN_W = 1200`) holding `N` cards:**
   - Choose columns: `cols = 1` if `N == 1`, `cols = 2` if `N in (2, 3, 4)`, `cols = 3` if `N >= 5`.
   - `card_w = floor((MAIN_W - 2 * PAD_X - (cols - 1) * GAP_X) / cols)` → `1144` (1 col), `548` (2 cols), or `349` (3 cols).
   - `rows = ceil(N / cols)`
   - `group_h = PAD_TOP + rows * H + max(0, rows - 1) * GAP_Y + PAD_BOTTOM`
   - Card `i` (`0`-based): `r = i // cols`, `c = i % cols`
     - `x = MAIN_X + PAD_X + c * (card_w + GAP_X)`
     - `y = group_y + PAD_TOP + r * (H + GAP_Y)`
3. **Split-Leg Band (`Left Leg` | `Right Leg`) holding `N_L` and `N_R` cards:**
   - **Standard (`N_L <= 4` and `N_R <= 5`):** Both legs use `cols = 1`, `w = 570`, `card_w = 514`.
     - Left Leg: `x = 520`, `w = 570`, `card_x = 548`.
     - Right Leg: `x = 1150`, `w = 570`, `card_x = 1178`.
   - **Dense Right Leg (`N_R >= 6`, up to `18` total cards):** Keep Left Leg `x = 520, w = 570` (`1 col`, `card_w = 514`), and expand Right Leg to `x = 1150, w = 840` with `cols = 2`, `card_w = 368`, `GAP_X = 48` so total canvas height stays compact and every card + edge label breathes cleanly.
   - Compute each leg's height independently with the same `group_h` formula (or equalize `max(h_L, h_R)` for visual symmetry).
4. **Row Vertical Stacking:**
   - `band[0].y = 0`
   - `band[k].y = band[k-1].y + band[k-1].height + ROW_GAP_Y`
5. **Left Reference Column (`x = 0, w = 440`, `card_x = 28, card_w = 384`):**
   - Group 1 (`y = 0`): `📁 Repo Folder Scaffold` containing 1 Markdown tree card listing every file grouped by folder (`h_card` sized with the wrapped-line formula at `card_w = 384`; `h_group = PAD_TOP + h_card + PAD_BOTTOM`).
   - Group 2 (`y = h_group_1 + ROW_GAP_Y`): `🧭 End-to-End Flow Traces` containing 1 Markdown card summarizing the `1–3` numbered flows (`h_card` sized with the wrapped-line formula at `card_w = 384`).

### Layout Recipes Across All Four Architecture Styles

| Architecture Style | Band 0 (`y = 0`) | Band 1 (`y = b0.bottom + 100`) | Band 2 (`y = b1.bottom + 100`) | Band 3 *(Optional)* |
| :--- | :--- | :--- | :--- | :--- |
| **A-Frame** | Full (`x=520, w=1200`): `Entry / Web` (`color: "6"`) | Full (`x=520, w=1200`): `Application / Crossbar` (`color: "3"`) | **Split:** Left (`x=520, w=570`) `Core / Pure Logic` (`"5"`) \| Right (`x=1150, w=570/840`) `Infrastructure / I/O` (`"4"`) | — |
| **Clean / Hexagonal** | Full (`x=520, w=1200`): `Adapters In (HTTP/CLI)` (`"6"`) | Full (`x=520, w=1200`): `Use Cases` (`"3"`) | Full (`x=520, w=1200`): `Domain Core (Pure)` (`"5"`) | Full (`x=520, w=1200`): `Adapters Out (DB/API)` (`"4"`) |
| **Layered / MVC** | Full (`x=520, w=1200`): `UI / Routes / Controllers` (`"6"`) | Full (`x=520, w=1200`): `Services / Business Logic` (`"3"`) | Full (`x=520, w=1200`): `Data Access / External Clients` (`"4"`) | — |
| **Automation / Scripts** | Full (`x=520, w=1200`): `Entrypoint / CLI` (`"6"`) | Full (`x=520, w=1200`): `Public Orchestrators` (`"3"`) | **Split:** Left (`x=520, w=570`) `Pure Evaluators & Contracts` (`"5"`) \| Right (`x=1150, w=570/840`) `Private Adapters & Targets` (`"4"`) | — |

---

## 4. Card Markdown Template & Edge Anchor Discipline

### Scannable Component Card Body
```markdown
### 🧩 [Design] ProviderConnectionConfig
`src/App.Core/Integrations/ProviderConnectionConfig.cs` *(Projected)*

Typed per-environment provider config without secrets.

**Why:** Shares base URL, tenant scope, and DemoMode cleanly across layers.
**Breaks without it:** Endpoint URLs scatter as raw strings and secrets leak into config files.
```

### Edge Anchor Selection (Avoid Back-Wrapping Arrows & Label Overlaps)
- Upper band → Lower band: `fromSide: "bottom"`, `toSide: "top"`
- Left Leg → Right Leg: `fromSide: "right"`, `toSide: "left"`
- Right Leg → Left Leg: `fromSide: "left"`, `toSide: "right"`
- Same-band left → right: `fromSide: "right"`, `toSide: "left"`
- Vertical stack inside one leg: `fromSide: "bottom"`, `toSide: "top"` (requires `GAP_Y >= 48` when labeled; avoid diagonal corner-to-corner edges in a 2×2 sub-grid where Obsidian's cubic Bézier handle pulls into an adjacent sibling card—instead, span a shared substitution-seam card full-width above side-by-side implementations with `GAP_Y >= 80` so both implementations plug cleanly `"top"` → `"bottom"`, and keep a `>= 320px` left corridor (`MAIN_X >= 760`) when routing labeled `left` → `left` edges past stacked core cards so neither curves nor labels collide with the Left Reference Column)
- Order sibling cards across adjacent bands planarly so inter-band edges do not form symmetric X-crossings whose midpoints stack edge labels on top of each other.
- Focus edges on primary contracts and flow hops (`8–20` edges total) with short labels (`<= 32` chars, e.g., `🧩 CatalogItemSummaryDto`, `reads config`, `implements`).

---

## 5. Minimal Valid Skeleton & Deterministic Validation

```json
{
  "nodes": [
    { "id": "grp-folders", "type": "group", "label": "Repo Folder Scaffold (WHERE)", "x": 0, "y": 0, "width": 440, "height": 340, "color": "2" },
    { "id": "grp-entry", "type": "group", "label": "Entry Surface", "x": 520, "y": 0, "width": 1200, "height": 384, "color": "6" },
    { "id": "grp-core", "type": "group", "label": "Pure Logic (Zero I/O)", "x": 520, "y": 484, "width": 570, "height": 384, "color": "5" },
    { "id": "card-folders", "type": "text", "text": "**src/Core/**\n- `Rules.cs`", "x": 28, "y": 56, "width": 384, "height": 256, "color": "2" },
    { "id": "node-ui", "type": "text", "text": "### ⚙ [Eng] MainView\n`src/Web/MainView.tsx`\n\nRenders list view.\n\n**Breaks without it:** Users have no screen to browse items.", "x": 548, "y": 56, "width": 548, "height": 300, "color": "4" },
    { "id": "node-rules", "type": "text", "text": "### 🧩 [Design] PathRules\n`src/Core/PathRules.cs`\n\nPure URL builder.\n\n**Breaks without it:** Stored links break after DNS changes.", "x": 548, "y": 540, "width": 514, "height": 300, "color": "5" }
  ],
  "edges": [
    { "id": "edge-ui-rules", "fromNode": "node-ui", "fromSide": "bottom", "toNode": "node-rules", "toSide": "top", "label": "calls rules" }
  ]
}
```

### Mandatory Validation Gate
Always run after writing any `.canvas` file (resolving `<skill-dir>` from `sdlc-design-canvas`'s installed directory; use `python3` if `python` is unavailable):

```bash
python <skill-dir>/scripts/validate_canvas.py <path/to/output.canvas> --strict
```

Fix every schema, z-index, overlap, containment, text-overflow, edge-clearance, or edge-ID error until exit code `0`.
