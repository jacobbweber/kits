# VS Code Markdown Portal (`vscode-markdown-portal`)

Calm, strictly **read-only**, zero-dependency **Visual Studio Code extension** (`v1.0.0`) that auto-discovers every `.md` file in any open repository and slices documents dynamically by their heading hierarchy (`#` / `##` / `###`)—with zero MCP server, zero AI/Copilot/Canvas requirement, zero `npm install` or TypeScript compile step, and zero external CDN requests.

Built for locked-down corporate VS Code setups and personal machines alike where you simply want to **read dense Markdown in clean, bite-sized sections** while editing files normally in VS Code or your AI chat.

---

## Features

- **Repo-Wide `.md` Auto-Discovery:** Collapsible/pinnable left drawer lists every `.md` / `.markdown` file in the open workspace grouped by folder (auto-ignoring `node_modules`, `.git`, `bin`, `obj`, `dist`, `build`, `.venv`, etc.), with an instant filename filter box and live auto-reload whenever files change in the editor or on disk.
- **Fence-Safe Adaptive Header Slicing (`slicer.js`):**
  - Never splits on `#` comments inside `` ``` `` or `~~~` fenced code blocks.
  - Parses YAML frontmatter into quiet header badges while preserving exact 1-based source line numbers.
  - Slices primary horizontal tabs by `##` (`H2`) while keeping `###` / `####` subsections formatted together inside that tab (with quick `"On this tab"` jump pills when multiple subsections exist), and automatically adapts to `#`-only, `###`-only, or headerless `.md` files.
- **Zero-CDN GFM & Mermaid SVG Renderer:** Renders GitHub Flavored Markdown tables, task lists, GitHub alerts (`> [!NOTE]`, `> [!WARNING]`, `> [!TIP]`, `> [!IMPORTANT]`, `> [!CAUTION]`), copyable code blocks, relative `.md` cross-doc links, and layered Mermaid `flowchart` / `graph` SVG diagrams completely offline.
- **3 Persisted Themes:** Instant `0ms` header dropdown pill switching between **`Dark Slate`**, **`Midnight Blue`**, and **`Paper on Dark`** (unlined cotton-ivory grainy paper floating on dark black), saved in VS Code `globalState`.
- **1-Click Jump to Source Line:** Click **`Source :Line ↗`** in the top-right header to open the raw `.md` file in VS Code at that exact section heading's line number.

---

## Package Layout

```text
vscode-markdown-portal/
├── README.md                                  # Installation & usage guide
├── build_vsix.py                              # Pure-Python 3.11+ OPC .vsix packager & local installer
├── dist/
│   └── vscode-markdown-portal-1.0.0.vsix      # Ready-to-install pre-built VSIX (0 Python/Node needed on target PC)
├── extension/                                 # Plain CommonJS VS Code extension (0 npm dependencies)
│   ├── package.json                           # Commands, editor/title book icon & explorer context menu
│   ├── extension.js                           # Coordinator & VS Code workspace/watcher/editor adapters
│   ├── slicer.js                              # Core / Policy: fence-safe adaptive Markdown slicer
│   ├── README.md                              # Extension marketplace details pane
│   └── media/
│       ├── reader.css                         # Grounded Minimalist layout & 3 theme palettes
│       └── reader.js                          # CSP-nonced delegated Webview UI, GFM & Mermaid SVG engine
└── tests/
    ├── test_slicer.js                         # Node unit tests for adaptive header slicing & folder grouping
    ├── test_extension_host.js                 # Node integration test with mocked vscode Webview/Workspace API
    └── test_vsix_packaging.py                 # Python OPC VSIX + real VS Code CLI install verification
```

---

## Installation

### Option A — 2-Click `.vsix` Install *(Best for Work Laptops — No Python, Node, or Git Needed)*
1. Download or copy [`dist/vscode-markdown-portal-1.0.0.vsix`](./dist/vscode-markdown-portal-1.0.0.vsix).
2. In VS Code, open the **Extensions** sidebar (`Ctrl+Shift+X`), click the **`...`** menu at the top-right -> **`Install from VSIX...`**, and select `vscode-markdown-portal-1.0.0.vsix` *(or run `code --install-extension dist/vscode-markdown-portal-1.0.0.vsix`)*.

### Option B — Re-build `.vsix` & Install Directly from `kits/`
```powershell
# Windows (PowerShell)
python .\scaffolds\vscode-markdown-portal\build_vsix.py --install

# Linux / macOS
python3 scaffolds/vscode-markdown-portal/build_vsix.py --install
```
Then run **`Developer: Reload Window`** (`Ctrl+Shift+P`) in VS Code.

---

## How to Open in VS Code

1. **From any open `.md` file:** Click the **Book icon** (`Markdown Portal: Open File in Section Reader`) in the top-right Editor Title bar—it opens the Portal in a split column right beside your editor, focused on that file.
2. **From the File Explorer:** Right-click any `.md` file -> **`Markdown Portal: Open File in Section Reader`**.
3. **From anywhere (even with zero files open):** Press `Ctrl+Shift+P` (`Cmd+Shift+P` on macOS) -> **`Markdown Portal: Open Repo Reader`**.
