"""Plain Data Models and governed `##` section schemas for the Guided SDLC Doc Portal (`sdlc-portal`)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

SCHEMA_VERSION = "1.2"
VALID_CARD_TYPES = frozenset({"draft", "review", "spike_fact"})
VALID_WRITE_MODES = frozenset({"replace", "append"})


@dataclass(frozen=True)
class SectionSchema:
    heading: str
    purpose: str
    example: str
    starter: str

    def to_dict(self) -> dict[str, str]:
        return {
            "heading": self.heading,
            "purpose": self.purpose,
            "example": self.example,
            "starter": self.starter,
        }


SECTION_SCHEMAS: dict[str, tuple[SectionSchema, ...]] = {
    "agents": (
        SectionSchema(
            heading="Project Summary & Stack",
            purpose="2-4 bullets stating what this repo builds, language/runtime version, and test runner.",
            example=(
                "- **Project:** `InventorySync` (Nightly asset sync worker)\n"
                "- **Language / Runtime:** .NET 10 / C# 14 (or PowerShell 7.4+)\n"
                "- **Test Framework:** xUnit (or Pester 5.7+)"
            ),
            starter="- **Project:** ``\n- **Language / Runtime:** \n- **Test Framework:** ",
        ),
        SectionSchema(
            heading="Architecture & Dependency Rules",
            purpose="Hard dependency boundaries AI coding agents must never violate when creating or editing code.",
            example=(
                "- **Macro Pattern:** A-Frame (`Coordinator -> Core / Policy & Adapter`, 0 interfaces in Core).\n"
                "- **`Core / Policy`:** Pure deterministic rules on plain `Data Models`. Zero I/O, zero vendor SDKs.\n"
                "- **`Adapter`:** Thin external wrappers; zero business thresholds."
            ),
            starter="- **Macro Pattern:** A-Frame Architecture\n- **`Core / Policy`:** \n- **`Adapter`:** \n- **`Coordinator`:** ",
        ),
        SectionSchema(
            heading="Doc & Source Map",
            purpose="Single lookup table telling teammates and AI where specs, code layers, and tests live.",
            example=(
                "| Artifact | Path |\n"
                "| :--- | :--- |\n"
                "| Product scope | `docs/product.md` |\n"
                "| System architecture | `docs/architecture.md` |\n"
                "| Backlog | `docs/features/00-backlog.md` |"
            ),
            starter=(
                "| Artifact | Path |\n"
                "| :--- | :--- |\n"
                "| Product scope | `docs/product.md` |\n"
                "| Architecture | `docs/architecture.md` |\n"
                "| Backlog | `docs/features/00-backlog.md` |"
            ),
        ),
        SectionSchema(
            heading="Working Style for Coding Agents",
            purpose="Slice size, stage gates, and test verification rules AI must follow before claiming completion.",
            example=(
                "- Keep Stages 1-3 free of file paths and vendor SDK details.\n"
                "- Lock Stage 4 Inside-Out (`Core -> Models -> Adapters -> Coordinator`) before coding.\n"
                "- Run unit tests and confirm 0 failures before claiming done."
            ),
            starter=(
                "- Never generate implementation code until Stage 4 (`engineering-design.md`) is locked.\n"
                "- Build one small vertical slice at a time and verify with tests."
            ),
        ),
    ),
    "product": (
        SectionSchema(
            heading="Goal & Target Users",
            purpose="State in 2-3 plain sentences WHO uses this software and WHAT outcome it gives them (zero code terms).",
            example=(
                "Provide storage and virtualization engineers with a safe CLI to decommission retired SAN datastores "
                "so migrations finish cleanly with an automatic CSV audit trail."
            ),
            starter="Provide <target users> with <tool/system> to <core job> so that <primary benefit>.",
        ),
        SectionSchema(
            heading="Problem Statement",
            purpose="List 2-4 concrete pain points happening today without this tool.",
            example=(
                "- **Manual Guesswork:** Operators eyeball VM counts and miss hidden templates.\n"
                "- **No Audit Trail:** Completed removals are pasted manually into tickets and often lost."
            ),
            starter="- **Pain 1:** \n- **Pain 2:** ",
        ),
        SectionSchema(
            heading="Scope Boundaries (In Scope vs. Out of Scope)",
            purpose="Prevent scope creep by explicitly listing both what v1 WILL do and what v1 WILL NOT do.",
            example=(
                "### In Scope\n"
                "- Check zero workloads, enter Maintenance Mode, confirm state, remove, and export CSV.\n\n"
                "### Out of Scope\n"
                "- Automatic Storage vMotion evacuation of running VMs.\n"
                "- Web dashboard UI."
            ),
            starter="### In Scope\n- \n\n### Out of Scope\n- ",
        ),
        SectionSchema(
            heading="Success Measures",
            purpose="2-4 observable truths that prove the product solved the Problem Statement.",
            example=(
                "- 0 datastores containing active VMs or templates are ever removed.\n"
                "- Every run produces a timestamped CSV report recording Removed, Skipped, and Aborted items."
            ),
            starter="- \n- ",
        ),
    ),
    "architecture": (
        SectionSchema(
            heading="Macro Architecture & Layer Rules",
            purpose="Visual A-Frame dependency diagram + rules defining what each of the 4 fixed building blocks owns.",
            example=(
                "```mermaid\n"
                "flowchart TD\n"
                '  subgraph APP["Coordinator"]\n'
                '    c["Workflow Service\\nLoad -> Decide -> Act"]\n'
                "  end\n"
                '  subgraph CORE["Core / Policy"]\n'
                '    p["Pure Rules (0 I/O)"]\n'
                '    m["Plain Data Models"]\n'
                "  end\n"
                '  subgraph INFRA["Adapters"]\n'
                '    a["External API / DB Wrappers"]\n'
                "  end\n"
                "  c --> p\n"
                "  c --> a\n"
                "  p --> m\n"
                '  a -. "maps vendor -> plain" .-> m\n'
                "```"
            ),
            starter=(
                "```mermaid\n"
                "flowchart TD\n"
                '  subgraph APP["Coordinator"]\n'
                '    coord["Coordinator\\nLoad -> Decide -> Act"]\n'
                "  end\n"
                '  subgraph CORE["Core / Policy & Data Models"]\n'
                '    rules["Pure Rules (0 I/O)"]\n'
                '    dm["Plain Data Models"]\n'
                "  end\n"
                '  subgraph INFRA["Adapters"]\n'
                '    ext["External API / DB Adapters"]\n'
                "  end\n"
                "  coord --> rules\n"
                "  coord --> ext\n"
                "  rules --> dm\n"
                '  ext -. "maps vendor -> plain" .-> dm\n'
                "```"
            ),
        ),
        SectionSchema(
            heading="Project Folder & Boundary Map",
            purpose="Map the 4 building blocks onto concrete folders/projects in your chosen language.",
            example=(
                "```text\n"
                "src/\n"
                "  App.Core/            # Core / Policy + shared Data Models\n"
                "  App.Infrastructure/  # External Adapters (+ selective Interfaces/Fakes)\n"
                "  App.Application/     # Coordinators\n"
                "```"
            ),
            starter=(
                "```text\n"
                "<project-root>/\n"
                "├── <coordinator-dir>/\n"
                "├── <core-dir>/\n"
                "├── <adapters-dir>/\n"
                "└── <tests-dir>/\n"
                "```"
            ),
        ),
        SectionSchema(
            heading="Abstraction & Testing Strategy",
            purpose="State where interfaces/fakes are used vs. direct concrete calls so AI never invents unnecessary files.",
            example=(
                "- **`Core / Policy`:** Tested directly with plain Data Models (0 mocks/fakes).\n"
                "- **Selective Interfaces:** Add an interface + Fake ONLY on external third-party servers. "
                "Call local files or test DbContext directly."
            ),
            starter="- **`Core / Policy` Tests:** Zero mocks/fakes.\n- **Selective Interface Rule:** ",
        ),
        SectionSchema(
            heading="Error Handling & Observability",
            purpose="Cross-cutting error codes, retry rules, secret scrubbing, and structured logging format.",
            example=(
                "- Policy rejections return bracketed codes (`[WildcardNotAllowed]`) and log `WARN`.\n"
                "- Never log secret tokens or raw external provider error payloads."
            ),
            starter="- \n- ",
        ),
        SectionSchema(
            heading="Verified External System Facts",
            purpose="Record proven vendor API, cmdlet, or DB quirks from quick spikes so Adapters never rely on assumptions.",
            example=(
                "- Vault AppRole tokens expire after `lease_duration` seconds; refresh when remaining TTL <= min(30s, 10% of lease).\n"
                "- Hyper-V `VMSnapshot` uses `.CreationTime`, not `.CreateTime`."
            ),
            starter="- ",
        ),
    ),
    "backlog": (
        SectionSchema(
            heading="Feature Slice Order (Risk-Ordered)",
            purpose="Visual risk progression + table ordering features from read-only discovery to irreversible writes/deletes.",
            example=(
                "```mermaid\n"
                "flowchart LR\n"
                '  f1["F01: Health & List\\n1st — Read-Only"] --> f2["F02: Create\\n2nd — Write"] --> f3["F03: Delete\\n3rd — Destructive"]\n'
                "```"
            ),
            starter=(
                "```mermaid\n"
                "flowchart LR\n"
                '  f1["F01: Read-Only Discovery"] --> f2["F02: Controlled Write"] --> f3["F03: Destructive Action"]\n'
                "```\n\n"
                "| ID | Feature | Risk Profile | Order | Rationale |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                "| `F01` | | Read-only | 1st | |"
            ),
        ),
        SectionSchema(
            heading="Core Use Cases",
            purpose="Concrete actor-to-outcome scenarios showing how operators use the features end-to-end.",
            example=(
                "| ID | Actor & Goal | Feature | Trigger | Expected Outcome |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                "| `UC-01` | Admin verifies connection | `F01` | Test Connection | Reports Healthy + latency without exposing secrets |"
            ),
            starter=(
                "| ID | Actor & Goal | Feature | Trigger / Input | Expected Outcome |\n"
                "| :--- | :--- | :--- | :--- | :--- |\n"
                "| `UC-01` | | `F01` | | |"
            ),
        ),
        SectionSchema(
            heading="Locked Global Product Rules",
            purpose="Cross-feature business thresholds, naming conventions, or taxonomies shared across features.",
            example=(
                "| Rule | Locked Value | Date |\n"
                "| :--- | :--- | :--- |\n"
                "| Stale threshold | `7` days (`>= 30` days = ready-to-delete) | 2026-12-07 |"
            ),
            starter=(
                "| Rule / Decision | Locked Value | Date |\n"
                "| :--- | :--- | :--- |\n"
                "| | | |"
            ),
        ),
    ),
    "overview": (
        SectionSchema(
            heading="User Story & Intent",
            purpose="Architecture-agnostic statement of WHO needs WHAT capability and WHY (zero file paths or class names!).",
            example=(
                "As a **DBA**, I want **to list VM snapshots with a computed lifecycle status (`active`, `stale`, `ready-to-delete`)**, "
                "so that **I can spot forgotten checkpoints without inspecting raw timestamps by hand**."
            ),
            starter="As a **<persona>**, I want **<capability>**, so that **<outcome>**.",
        ),
        SectionSchema(
            heading="Acceptance Criteria (Given / When / Then)",
            purpose='Testable behavioral rules in plain domain terms. Avoid vague words like "gracefully" — state exact outcomes.',
            example=(
                "| # | Given | When | Then |\n"
                "| :--- | :--- | :--- | :--- |\n"
                "| 1 | A snapshot is 10 days old | I list snapshots | Status is `stale` |\n"
                "| 2 | Target VM does not exist | I list snapshots for that VM | Terminating error names the missing VM |"
            ),
            starter=(
                "| # | Given | When | Then |\n"
                "| :--- | :--- | :--- | :--- |\n"
                "| 1 | | | |\n"
                "| 2 | | | |"
            ),
        ),
        SectionSchema(
            heading="Feature Scope & Guardrails",
            purpose="Keep this feature thin by naming what is included NOW vs. deferred to later features.",
            example=(
                "- **Included in F01:** Read-only listing, `-Status` filter, unmanaged name fallback.\n"
                "- **Deferred:** Creating or deleting snapshots (`F02`, `F03`)."
            ),
            starter="- **Included:** \n- **Deferred / Out of Scope:** ",
        ),
        SectionSchema(
            heading="Open Questions & Locked Decisions",
            purpose="Park unresolved stakeholder questions openly as [OPEN] (so AI never guesses!) and flip to [LOCKED] once answered.",
            example=(
                "- **[LOCKED]** Should manual checkpoints fail parsing? -> No, mark `IsManaged = false`.\n"
                "- **[OPEN]** Should same-second duplicate snapshot names append `-2` or fail loudly?"
            ),
            starter="- **[OPEN]** \n- **[LOCKED]** ",
        ),
    ),
    "design": (
        SectionSchema(
            heading="Component Blueprint",
            purpose="Visual A-Frame diagram showing how this feature's Coordinator, Core / Policy, Data Models, and Adapters wire together.",
            example=(
                "```mermaid\n"
                "flowchart TD\n"
                '  subgraph APP["Coordinator"]\n'
                '    coord["Command / Service\\nLoad -> Decide -> Act"]\n'
                "  end\n"
                '  subgraph CORE["Core / Policy & Data Models"]\n'
                '    rule["Pure Rule Gate (0 I/O)"]\n'
                '    dm["Plain Data Model"]\n'
                "  end\n"
                '  subgraph INFRA["Adapters"]\n'
                '    ext["External API / SDK Wrapper"]\n'
                "  end\n"
                "  coord --> rule\n"
                "  coord --> ext\n"
                "  rule --> dm\n"
                '  ext -. "translates to" .-> dm\n'
                "```"
            ),
            starter=(
                "```mermaid\n"
                "flowchart TD\n"
                '  subgraph APP["Coordinator"]\n'
                '    coord["<CoordinatorName>\\nLoad -> Decide -> Act"]\n'
                "  end\n"
                '  subgraph CORE["Core / Policy & Data Models"]\n'
                '    policy["<PurePolicyRule>"]\n'
                '    dm["<PlainDataModel>"]\n'
                "  end\n"
                '  subgraph INFRA["Adapters"]\n'
                '    read["<ReadAdapter>"]\n'
                '    act["<WriteAdapter>"]\n'
                "  end\n"
                "  coord --> read\n"
                "  coord --> policy\n"
                "  coord --> act\n"
                "  policy --> dm\n"
                '  read -. "maps vendor -> plain" .-> dm\n'
                "```"
            ),
        ),
        SectionSchema(
            heading="1. Core / Policy Rules",
            purpose="(Inside-Out Step 1) Pure deterministic validations, formulas, and decision gates — ZERO I/O, ZERO vendor SDK types.",
            example=(
                "- `Test-SmsDeleteSafety`: 1) Reject blank inputs; 2) Reject wildcards (`[WildcardNotAllowed]`); "
                "3) Require exact match; 4) Block parent snapshots with children; 5) Block `active` unless `-Force`."
            ),
            starter="- `<PureRuleFunction>`: ",
        ),
        SectionSchema(
            heading="2. Data Models",
            purpose="(Inside-Out Step 2) Plain input, decision, and output records crossing between Adapter, Core, and Coordinator.",
            example=(
                "| Model | Fields & Types | Notes |\n"
                "| :--- | :--- | :--- |\n"
                "| `DeleteSafetyResult` | `Allowed (bool)`, `Status`, `Violations`, `Warnings` | Plain object; zero vendor types |"
            ),
            starter=(
                "| Model / Record | Fields & Types | Notes |\n"
                "| :--- | :--- | :--- |\n"
                "| | | |"
            ),
        ),
        SectionSchema(
            heading="3. Adapters & External Contracts",
            purpose="(Inside-Out Step 3) External API/SDK/DB calls, vendor-to-Data-Model translation, and selective Interface + Fake choice.",
            example=(
                "- **External Call:** `Hyper-V\\Remove-VMSnapshot -Confirm:$false` + `Write-SmsLog`.\n"
                "- **Selective Interface Needed?** `No` in PowerShell (Pester Mock); `Yes` in C# for external HTTP APIs (`IVaultClient` + `FakeVaultClient`)."
            ),
            starter="- **External System Call:** \n- **Selective Interface Needed?** \n- **Translation & Quirks:** ",
        ),
        SectionSchema(
            heading="4. Coordinator & File Plan",
            purpose="(Inside-Out Step 4) Chronological runtime flow (Load -> Decide -> Act) and exact files to create/edit.",
            example=(
                "1. **Load (`Adapter`):** Fetch existing snapshots as plain `SnapshotRecord[]`.\n"
                "2. **Decide (`Core`):** Run `Test-SmsDeleteSafety`; throw on violation.\n"
                "3. **Act (`Adapter`):** Remove snapshot & log `INFO`."
            ),
            starter=(
                "### Runtime Sequence\n"
                "1. **Load (`Adapter`):** \n"
                "2. **Decide (`Core / Policy`):** \n"
                "3. **Act (`Adapter`):** \n\n"
                "### Exact File Plan\n"
                "- "
            ),
        ),
        SectionSchema(
            heading="5. Error Taxonomy & Verification Gate",
            purpose="Map expected failures to their owning layer and define the offline tests required before Stage 5 is complete.",
            example=(
                "- `[WildcardNotAllowed]` (`Core / Policy`) -> blocks before Adapter runs.\n"
                "- [x] `Core.Policy.Tests.ps1` passes offline with 0 mocks."
            ),
            starter=(
                "| Failure Case | Owning Layer | Code / Behavior |\n"
                "| :--- | :--- | :--- |\n"
                "| | `Core / Policy` | |\n\n"
                "### Verification Checklist\n"
                "- [ ] "
            ),
        ),
    ),
}

FOUNDATION_DOC_SPECS: tuple[dict[str, str], ...] = (
    {
        "id": "agents",
        "group": "Guardrails",
        "stage_badge": "Guardrails",
        "title": "AGENTS.md",
        "rel_path": "AGENTS.md",
        "schema": "agents",
    },
    {
        "id": "product",
        "group": "Foundation",
        "stage_badge": "Stage 1",
        "title": "Product Vision & Scope",
        "rel_path": "docs/product.md",
        "schema": "product",
    },
    {
        "id": "arch",
        "group": "Foundation",
        "stage_badge": "Stage 2",
        "title": "System Architecture",
        "rel_path": "docs/architecture.md",
        "schema": "architecture",
    },
    {
        "id": "backlog",
        "group": "Foundation",
        "stage_badge": "Stage 2",
        "title": "Feature Backlog & Rules",
        "rel_path": "docs/features/00-backlog.md",
        "schema": "backlog",
    },
)


def serialize_schemas() -> dict[str, list[dict[str, str]]]:
    """Serialize all governed section schemas for the MCP App UI."""
    return {key: [sec.to_dict() for sec in secs] for key, secs in SECTION_SCHEMAS.items()}


def find_section_index(schema_key: str, section_heading: str) -> int:
    """Locate a governed `##` section index by exact or normalized heading name."""
    target = (section_heading or "").strip().lstrip("#").strip().lower()
    if not target:
        return 0
    schemas = SECTION_SCHEMAS.get(schema_key, ())
    for idx, sec in enumerate(schemas):
        if sec.heading.lower() == target:
            return idx
    for idx, sec in enumerate(schemas):
        if target in sec.heading.lower() or sec.heading.lower() in target:
            return idx
    return 0


def format_feature_group_title(feature_folder_name: str) -> tuple[str, str]:
    """Derive `(feature_code, group_label)` from a folder like `F01-vault-health` -> `('F01', 'F01: Vault Health')`."""
    raw = feature_folder_name.strip()
    if "-" in raw:
        prefix, rest = raw.split("-", 1)
        code = prefix.upper()
        human = " ".join(part.capitalize() for part in rest.replace("_", "-").split("-") if part)
        return code, f"{code}: {human}" if human else code
    code = raw.upper()
    return code, code
