# Workshop Workspace Taxonomy Kit (`workshop-taxonomy`)

A portable, cross-platform **single-root workspace scaffold** (`~/workshop` on Linux/macOS, `D:\workshop` on Windows) designed to eliminate home-directory and root-drive sprawl, prevent duplicate reference clones, and remove decision fatigue when retiring or cleaning up projects.

> **Taxonomy vs. Ontology Note:** This kit defines a **taxonomy**—a mutually exclusive hierarchical folder tree (`parent → child` buckets) where every file or repo has one clear home. (An *ontology*, by contrast, defines typed relationships and cross-cutting concepts across buckets, like tags/links in a Knowledge Wiki.)

---

## What's Inside

```text
workshop-taxonomy/
├── README.md                          # Kit overview & cross-platform setup guide (this file)
├── init_workshop.py                   # Idempotent Python 3.10+ bootstrapper (safe on existing workshop roots)
└── workshop/                          # Ready-to-copy workshop/ folder skeleton + root README.md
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
# Windows (PowerShell) — e.g. from inside D:\workshop\development\kits or anywhere kits is cloned:
python .\scaffolds\workshop-taxonomy\init_workshop.py --target "D:\workshop"
```

```bash
# Linux / macOS:
python3 ./scaffolds/workshop-taxonomy/init_workshop.py --target "$HOME/workshop"
```

Preview changes first without writing anything:
```powershell
python .\scaffolds\workshop-taxonomy\init_workshop.py --target "D:\workshop" --dry-run
```

### Option 2: Direct Copy *(Fresh Machine Without Python)*

- **File Explorer / Finder:** Copy and paste `scaffolds/workshop-taxonomy/workshop` directly into `D:\` (creating `D:\workshop`) or your home folder `~/` (creating `~/workshop`). *(Each empty subfolder includes a 0-byte `.gitkeep` so Git preserves the folders on clone.)*

**PowerShell (Windows):**
```powershell
# Copy the whole workshop/ folder onto D:\ (or merge contents into an existing D:\workshop):
Copy-Item -Path ".\scaffolds\workshop-taxonomy\workshop" -Destination "D:\" -Recurse
```

**Bash (Linux / macOS):**
```bash
# Copy workshop/ directly into $HOME (safe no-clobber if ~/workshop already exists):
cp -rn ./scaffolds/workshop-taxonomy/workshop "$HOME/"
```
