# Obsidian JSON Canvas 1.0 Specification (`design-canvas`)

Read this reference during **Step 5** when rendering `format = obsidian` (`<name>.canvas`).

---

## 1. JSON Canvas 1.0 Structure
Obsidian `.canvas` files follow the open **JSON Canvas 1.0** format (`nodes` array + `edges` array):

```json
{
  "nodes": [
    {
      "id": "grp-core",
      "type": "group",
      "label": "Left Leg · Pure Logic (Core — Zero I/O)",
      "x": 380,
      "y": 680,
      "width": 520,
      "height": 420,
      "color": "5"
    },
    {
      "id": "node-config",
      "type": "text",
      "text": "### 🧩 [Design] ManagementConfig\n`src/Core/ManagementConfig.cs`\n\nTyped environment config record (no secrets).\n\n**Breaks without it:** Cluster URLs scatter as strings and secrets leak into config files.",
      "x": 405,
      "y": 720,
      "width": 470,
      "height": 170,
      "color": "5"
    }
  ],
  "edges": [
    {
      "id": "edge-svc-config",
      "fromNode": "node-catalog-svc",
      "fromSide": "bottom",
      "toNode": "node-config",
      "toSide": "top",
      "label": "🧩 reads config"
    }
  ]
}
```

---

## 2. Standard Obsidian Color Codes (`"1"`–`"6"`)

Use consistent semantic colors across all `.canvas` exports:

| Obsidian Color | Meaning in `design-canvas` |
| :---: | :--- |
| `"5"` *(Cyan)* | **Design** nodes (Contracts, Interfaces, Records, Pure Rules, Entity Shapes) |
| `"4"` *(Green)* | **Engineering** nodes (Clients, Services, Migrations, UI, Wiring) |
| `"6"` *(Purple)* | **Entry / Web** layer container |
| `"3"` *(Yellow)* | **Application / Coordination** layer container |
| `"1"` *(Red)* | **External Failure / High-Risk Seam** callout (optional) |
| `"2"` *(Orange)* | **Repo Folder Scaffold** reference group (left column) |

---

## 3. Non-Overlapping Spatial Layout Grid
Prevent overlapping boxes by computing deterministic coordinates:

- **Optional Left Column (`Repo Folder Scaffold`):**
  - `x = 0`, `width = 320`, `y = 0..1100` (single compact text card listing the file tree grouped by project/folder).
- **Main Conceptual Canvas (`x = 380` onward):**
  - **Row 1 (`Entry / Web` group):** `x = 380`, `y = 0`, `width = 1080`, `height = 240`. Place component cards side-by-side (`width = 490`, `height = 175`, `gap = 30`).
  - **Row 2 (`Application / Crossbar` group):** `x = 380`, `y = 320`, `width = 1080`, `height = 240`.
  - **Row 3 (Split Bottom Legs — e.g., `Core` left + `Infrastructure` right):**
    - Left Leg group: `x = 380`, `y = 640`, `width = 520`, `height = 60 + (cards * 200)`.
    - Right Leg group: `x = 940`, `y = 640`, `width = 520`, `height = 60 + (cards * 200)`.
- **Padding Rule:** Always leave `>= 25px` inner padding inside group containers and `>= 80px` vertical gap between layer groups so edge labels (`🧩 SummaryDto`, `🧩 IClient`) stay crisp and readable.

---

## 4. Card Formatting & Validation
- Every text card uses 4 tight blocks: **Heading (`[Design]` or `[Eng]`)** → **Monospace file path** → **1-line Why** → **`**Breaks without it:**` 1-line failure mode**.
- Every edge `fromNode` and `toNode` must match an exact node `id` in `nodes`.
- Output valid strict JSON (no trailing commas, no comments).
