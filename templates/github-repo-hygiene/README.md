# GitHub Repo Hygiene & Collaboration Kit (`github-repo-hygiene`)

A clean, framework-agnostic drop-in pack of **GitHub Issue Forms**, a **PR Review + 2-Minute Human Verification Runbook template**, a **declarative label manifest**, a **polyglot `.gitignore`**, and a **Keep-a-Changelog starter**—ready to bootstrap any greenfield or existing GitHub repository in seconds.

---

## What's Inside

```text
github-repo-hygiene/
├── README.md                                   # Kit overview, copy commands & customization notes (this file)
└── files/                                      # Copy directly into your target repository root
    ├── .gitignore                              # Polyglot .gitignore (Secrets, OS, IDEs, AI scratch, Python, JS/TS, .NET, Go, Rust, IaC)
    ├── CHANGELOG.md                            # Keep-a-Changelog + SemVer starter
    └── .github/
        ├── labels.yml                          # Declarative label manifest (type:*, P0-P3, area:*, ready, blocked, needs-spec, etc.)
        ├── PULL_REQUEST_TEMPLATE.md            # Summary, spec/ADR links, DoD checklist & 2-Minute Human Verification Runbook
        └── ISSUE_TEMPLATE/
            ├── card.yml                        # Autonomous Unit-of-Work Card (capture full intent + guardrails from phone/web/CLI)
            ├── story.yml                       # Vertical-slice User Story with Given/When/Then acceptance criteria
            ├── bug.yml                         # Expected vs. Actual + Minimal Reproduction Steps
            ├── epic.yml                        # Outcome-driven Epic with child slice checklist
            └── config.yml                      # Issue chooser link pointing contributors to docs/
```

---

## Why `card.yml` + `PULL_REQUEST_TEMPLATE.md` Pair So Well With AI Agents

1. **Capture Intent Anywhere (`card.yml`):** When an idea strikes away from your IDE (phone, web, CLI), file a **Card** capturing *Why/Intent*, *What to build*, *Acceptance criteria*, *Constraints*, *Settled decisions*, and *Out of scope*. Once labeled `ready`, you or an AI agent can pick it up in a fresh session with zero guesswork.
2. **Fast Human Sign-Off (`PULL_REQUEST_TEMPLATE.md`):** Every PR ends with a **2-Minute Human Verification Runbook** (`Setup` → `Steps` → `Expected Outcome`) so reviewers verify real behavior immediately instead of reading raw diffs blind.

---

## Usage (10 Seconds)

### 1. Copy Into Target Repository Root
```powershell
Copy-Item -Path ".\templates\github-repo-hygiene\files\*" -Destination "<target-repo>" -Recurse -Force
```
Then update `<owner>/<repo>` inside `<target-repo>/.github/ISSUE_TEMPLATE/config.yml` (or delete `config.yml` if you do not keep specs in `docs/`).

### 2. *(Optional)* Sync Labels to GitHub via GitHub CLI (`gh`)
If you have `gh` and `python` installed, apply `labels.yml` to your remote GitHub repository with a single command:
```powershell
python -c "import subprocess, yaml; [subprocess.run(['gh','label','create',x['name'],'--color',x['color'],'--description',x['description'],'--force']) for x in yaml.safe_load(open('.github/labels.yml'))]"
```
*(Or wire `.github/labels.yml` into a GitHub Action such as `EndBug/label-sync`.)*
