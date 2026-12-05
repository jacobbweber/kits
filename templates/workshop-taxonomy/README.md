# Workshop Workspace Taxonomy Kit (`workshop-taxonomy`)

A portable, cross-platform **single-root workspace scaffold** (`~/workshop` on Linux/macOS, `D:\workshop` on Windows) designed to eliminate home-directory and root-drive sprawl, prevent duplicate reference clones, and remove decision fatigue when retiring or cleaning up projects.

> **Taxonomy vs. Ontology Note:** This kit defines a **taxonomy**—a mutually exclusive hierarchical folder tree (`parent → child` buckets) where every file or repo has one clear home. (An *ontology*, by contrast, defines typed relationships and cross-cutting concepts across buckets, like tags/links in a Knowledge Wiki.)

---

## What's Inside

```text
workshop-taxonomy/
├── README.md                          # Kit overview & cross-platform setup guide (this file)
├── init_workshop.py                   # Idempotent Python 3.10+ bootstrapper (safe on existing workshop roots)
└── files/                             # Verbatim empty folder skeleton + root README.md
    ├── README.md                      # Drop-in guide placed at <workshop>/README.md
    ├── development/.gitkeep           # Active projects & toolkits you author/maintain
    ├── sandbox/.gitkeep               # Personal quick prototypes, spikes & experiments
    ├── scratch/.gitkeep               # Disposable 3rd-party clones, temp extracts & scratchpad
    ├── services/
    │   ├── prod/.gitkeep              # Live daily services & daemon directories
    │   └── qa/.gitkeep                # Staging deployments on test ports
    ├── archive/.gitkeep               # Cold museum of retired/paused personal work
    └── trash/.gitkeep                 # Low-commitment holding pen before permanent delete
```

---

## Usage (10 Seconds — Windows, Linux, or macOS)

### Option 1: Safe Idempotent Bootstrapper *(Recommended when `<workshop>` already has files)*
Creates all missing `workshop/` directories and writes `<workshop>/README.md` (unless `--no-readme` is passed), **without** copying `.gitkeep` files or touching any existing folders already inside `D:\workshop` or `~/workshop`:

```powershell
# Windows (PowerShell) — e.g. from inside D:\workshop\kits or anywhere kits is cloned:
python .\templates\workshop-taxonomy\init_workshop.py --target "D:\workshop"
```

```bash
# Linux / macOS:
python3 ./templates/workshop-taxonomy/init_workshop.py --target "$HOME/workshop"
```

Preview changes first without writing anything:
```powershell
python .\templates\workshop-taxonomy\init_workshop.py --target "D:\workshop" --dry-run
```

### Option 2: Direct Copy *(Fresh Machine Without Python)*

**PowerShell (Windows):**
```powershell
New-Item -ItemType Directory -Force -Path "D:\workshop" | Out-Null
Copy-Item -Path ".\templates\workshop-taxonomy\files\*" -Destination "D:\workshop" -Recurse
```

**Bash (Linux / macOS):**
```bash
mkdir -p "$HOME/workshop"
cp -rn ./templates/workshop-taxonomy/files/* "$HOME/workshop/"
```
