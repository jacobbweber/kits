# UML 2.5 Component Diagram Render Blueprints (`sdlc-uml-components`)

Read this reference during **Step 5** to render clean, verified output in `svg-html` *(default)*, `plantuml`, or `markdown`.

---

## Renderer 1: Interactive Zero-CDN SVG + HTML (`svg-html` — Default)

Produce a **single self-contained HTML file** with **zero external CDNs**, zero external fonts, and zero external icon packs.

| Delivery Context | Output Location |
| :--- | :--- |
| **Standalone Portable *(Default — offline browsers, Git docs, corporate networks)*** | `docs/visuals/<feature>-<inc>-uml2-components.html` (or user-specified path). |
| **Tool Side-Pane / Preview Artifact *(when supported)*** | Output path requested by your AI tool's side-pane preview; inherits host theme automatically while keeping built-in offline fallback. |

### 1.1 Unified Offline + Host-Themed CSS Token Architecture
Never overwrite `:root` host tokens (`--background`, `--card`, `--content`, `--foreground`, `--border`, `--primary`) and never trap the page inside `height: 100vh` / `overflow: hidden` containers. Never reference unguaranteed host tokens like `--secondary` with a dark fallback (which creates dark-on-dark surfaces in a Light host theme). Instead, derive `--uml-surface-alt` and `--uml-*-soft` tints cleanly from inherited `--uml-*` tokens:

```css
/* Built-in standalone fallback tokens (Dark default, Light via [data-theme="light"]) */
body {
  --st-bg: #0b1120;
  --st-canvas: #0f172a;
  --st-surface: #162033;
  --st-border: #334155;
  --st-text: #f1f5f9;
  --st-muted: #94a3b8;
  --st-primary: #38bdf8;
  --st-core: #22d3ee;
  --st-sim: #a78bfa;       /* Fake / Demo provider & async accent */
  --st-ro: #34d399;        /* Read-Only badge & DB query halo */
  --st-rw: #fb923c;        /* Read-Write / Mutating badge */
  --st-trust: #f43f5e;     /* Trust perimeter & blocked-secret wall */
  --st-tx: #fbbf24;        /* Out-of-Tx external I/O halo */
  --st-code: #7dd3fc;

  /* Automatically inherit host side-pane semantic tokens when present */
  --uml-bg: var(--background, var(--st-bg));
  --uml-canvas: var(--content, var(--st-canvas));
  --uml-surface: var(--card, var(--st-surface));
  --uml-surface-alt: var(--uml-canvas);
  --uml-border: var(--border, var(--st-border));
  --uml-text: var(--foreground, var(--st-text));
  --uml-muted: var(--muted-foreground, var(--st-muted));
  --uml-primary: var(--primary, var(--st-primary));
  --uml-core: var(--chart-1, var(--st-core));
  --uml-sim: var(--chart-3, var(--st-sim));
  --uml-ro: var(--chart-2, var(--st-ro));
  --uml-rw: var(--accent, var(--st-rw));
  --uml-trust: var(--error, var(--st-trust));
  --uml-tx: var(--chart-4, var(--st-tx));
  --uml-code: var(--code-foreground, var(--st-code));

  /* Safe legacy RGBA fallbacks before progressive color-mix() enhancement */
  --uml-primary-soft: rgba(56, 189, 248, 0.14);
  --uml-sim-soft: rgba(167, 139, 250, 0.14);
  --uml-ro-soft: rgba(52, 211, 153, 0.13);
  --uml-rw-soft: rgba(251, 146, 60, 0.14);
  --uml-trust-soft: rgba(244, 63, 94, 0.11);
  --uml-tx-soft: rgba(251, 191, 36, 0.11);
}

@supports (color: color-mix(in srgb, red 50%, blue)) {
  body {
    /* Adapts cleanly to BOTH Light and Dark host themes automatically */
    --uml-surface-alt: color-mix(in srgb, var(--uml-text) 7%, var(--uml-surface));
    --uml-primary-soft: color-mix(in srgb, var(--uml-primary) 13%, transparent);
    --uml-sim-soft: color-mix(in srgb, var(--uml-sim) 13%, transparent);
    --uml-ro-soft: color-mix(in srgb, var(--uml-ro) 13%, transparent);
    --uml-rw-soft: color-mix(in srgb, var(--uml-rw) 14%, transparent);
    --uml-trust-soft: color-mix(in srgb, var(--uml-trust) 11%, transparent);
    --uml-tx-soft: color-mix(in srgb, var(--uml-tx) 11%, transparent);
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
  --st-core: #0891b2;
  --st-sim: #7c3aed;
  --st-ro: #059669;
  --st-rw: #d97706;
  --st-trust: #e11d48;
  --st-tx: #b45309;
  --st-code: #0369a1;
}

/* Explicit standalone Light override when the user clicks the Theme Toggle */
html[data-theme="light"] body {
  --uml-bg: #eef2f6;
  --uml-canvas: #f8fafc;
  --uml-surface: #ffffff;
  --uml-surface-alt: #eef2f7;
  --uml-border: #cbd5e1;
  --uml-text: #0f172a;
  --uml-muted: #475569;
  --uml-primary: #0284c7;
  --uml-core: #0891b2;
  --uml-sim: #7c3aed;
  --uml-ro: #059669;
  --uml-rw: #d97706;
  --uml-trust: #e11d48;
  --uml-tx: #b45309;
  --uml-code: #0369a1;
}

/* Explicit standalone Dark override when user toggles back manually */
html[data-theme="dark"] body {
  --uml-bg: #0b1120;
  --uml-canvas: #0f172a;
  --uml-surface: #162033;
  --uml-surface-alt: #1e293b;
  --uml-border: #334155;
  --uml-text: #f1f5f9;
  --uml-muted: #94a3b8;
  --uml-primary: #38bdf8;
  --uml-core: #22d3ee;
  --uml-sim: #a78bfa;
  --uml-ro: #34d399;
  --uml-rw: #fb923c;
  --uml-trust: #f43f5e;
  --uml-tx: #fbbf24;
  --uml-code: #7dd3fc;
}
```

Listen for `window.addEventListener('themechange', () => { document.documentElement.removeAttribute('data-theme'); syncThemeButton(); })` so host side-pane theme switches re-sync automatically while the built-in Light/Dark button works offline anywhere. Detect current computed luminance via a `1×1` offscreen `<canvas>` (`ctx.fillStyle = getComputedStyle(document.body).backgroundColor; ctx.fillRect(0,0,1,1); ctx.getImageData(0,0,1,1).data`) instead of regex digit matching so modern CSS Color 4 host tokens (`oklch()`, `color(srgb ...)`) always flip cleanly on the very first click.

### 1.2 Canonical Inline Inspector Model (`INSPECTABLES`)
Store inspection metadata in a typed JS dictionary keyed by stable kebab-case IDs matching every SVG `data-id="..."` element. Always declare `role` (`'seam' | 'component' | 'payload' | 'port' | 'boundary' | 'actor'`) so the Inspector renders **polarity-accurate UML headings** without inverting provider vs. consumer semantics:
- On **`seam` / `payload`:** `provides` = concrete providers implementing/emitting it (**"Provided By (Lollipop —o)"**); `requires` = consumers requiring it (**"Required By (Socket —C)"**).
- On **`component` / `port` / `actor`:** `provides` = interfaces provided (`—o`) or upstream callers (**"Provides (Lollipop —o) / Called By"**); `requires` = sockets required (`—C`) or downstream `«use»` dependencies (**"Requires (Socket —C) / Uses"**).

```js
const INSPECTABLES = {
  'seam-secret-client': {
    role: 'seam',
    kind: 'Assembly Seam (○☾)',
    archetype: 'factory-router',
    title: 'ISecretProviderClient',
    subtitle: 'Substitution Seam · Live vs. Fake/Demo',
    accessMode: 'RO',              // 'RO' | 'RW' | 'Pure'
    callMode: 'Sync (Outside DB Tx)',
    trustZone: 'External I/O Perimeter — Sanitized Errors Only',
    txScope: 'Strictly outside database transactions',
    provides: ['live-client', 'fake-client'],
    requires: ['client-factory'],
    guardrail: 'DemoMode=true rejected at startup outside Development.',
    breaksIfBypassed: 'If ClientFactory constructs LiveProviderClient directly, local Demo mode and CI tests attempt live network calls or fail without production credentials.',
    signature: `public interface ISecretProviderClient : IIntegrationClient\n{\n    Task<ConnectionTestResult> TestConnectionAsync(ProviderConfig cfg, CancellationToken ct);\n}`
  },
  'live-client': {
    role: 'component',
    kind: '«component» External Client (Live)',
    archetype: 'external-client',
    title: 'LiveProviderClient',
    subtitle: 'Infrastructure · DemoMode = false',
    accessMode: 'RO',
    callMode: 'Sync HTTPS (Out-of-Tx)',
    trustZone: 'Dedicated Per-Env Identity — Sanitized Errors Only',
    txScope: 'Strictly outside database transactions',
    provides: ['seam-secret-client'],            // Interfaces THIS component provides (—o)
    requires: ['provider-cfg', 'ext-secret-store'], // Dependencies THIS component requires/uses
    guardrail: 'Caches short-lived token in memory; evicts on 401/403.',
    breaksIfBypassed: 'Returning raw provider error bodies leaks credentials in admin diagnostics.',
    signature: `public sealed class LiveProviderClient : ISecretProviderClient { ... }`
  }
};
```

### 1.3 Six Required Interactive Behaviors (`svg-html`)
1. **Provider Snap-Swap Toggle (`Live` | `Fake / Demo`):** Prominent segmented control when substitution seams exist. Mechanically snaps the active provider's Lollipop (`—o`) into the Socket (`—C`), unplugs/dims the standby provider, and dims bypassed live-network wires with a `Zero Network I/O` status badge.
2. **Gray-Area Overlay Toggles:** Crisp toolbar toggles for **`Trust & Secrets`**, **`Tx & Process`**, **`Payload Chips`**, and **`RO / RW Badges`** so reviewers can inspect any operational layer independently or all together.
3. **Sticky Right-Hand Contract Inspector:** Clicking any component, Lollipop/Socket seam, payload chip, boundary port, or trust/tx boundary displays its UML element type, archetype icon, clickable Provided (`—o`) and Required (`—C`) references, operational badges (`RO`/`RW`, `Sync`/`Async`, Trust Zone, Tx Scope), HTML-escaped code signature, and highlighted **What Breaks If Bypassed?** warning card.
4. **Circuit Focus Highlighting:** Clicking a component or seam highlights its connected wires/joints and softly dims unrelated nodes; pressing `Escape` or clicking empty canvas clears focus.
5. **Embedded Notation Legend Strip:** One compact footer/header legend explaining Lollipop (`—o`), Socket (`—C`), Assembly (`—o(—`), Direct `«use»`, Solid Sync vs. Animated Async, `RO`/`RW`, Trust Wall, and Tx Halo.
6. **Zero-CDN Offline + Host-Themed Light/Dark Toggle:** Theme toggle works offline and re-syncs on host `themechange`.

---

## Renderer 2: Authentic UML 2.5 PlantUML (`plantuml` — `.puml`)

Use native UML 2.5 PlantUML notation (`skinparam componentStyle uml2`, `interface` + `-` provider stem + `-(` consumer socket, `portin`/`portout` inside `component <<subsystem>>`, and `..>` for concrete `«use»` or `«async»` hops). Keep cross-subsystem connectors outside container blocks so PlantUML never creates duplicate shadow components:

```plantuml
@startuml
skinparam componentStyle uml2
skinparam shadowing false
skinparam linetype ortho

frame "Untrusted Ingress (Browser / API Caller)" #FFF5F5 {
  actor "Signed-In User" as user
  actor "Administrator" as admin
}

component "Entry Surface (Web)" <<subsystem>> {
  portin "/resources" as pUi
  portin "GET /api/resources" as pApi
  portin "/admin/integrations" as pAdmin
  component "AuthPolicyGate" <<auth-gate>> as auth
  component "ResourceListUI" <<ui-surface>> as ui
  component "ResourceEndpoints" <<http-port>> as api
}

component "Coordination (Application)" <<subsystem>> {
  interface "ICatalogService" as iCatalog
  component "CatalogService" <<service-coordinator>> as svc
  svc -up- iCatalog
}

component "Pure Logic (Core — Zero I/O)" <<subsystem>> {
  component "PathRules" <<pure-core>> as rules
  component "ProviderConfig" <<record>> as cfg
}

component "External I/O (Infrastructure)" <<subsystem>> {
  frame "DB Read Scope (PostgreSQL)" #ECFDF5 {
    component "AppDbContext" <<database-schema>> as db
  }

  frame "Out-of-Tx External I/O (Sanitized Errors Only)" #FFFBEB {
    interface "ISecretProviderClient" as iClient
    component "ClientFactory" <<factory-router>> as factory
    component "LiveProviderClient" <<external-client>> as liveClient
    component "FakeProviderClient" <<fake-simulator>> as fakeClient

    factory -down-( iClient
    liveClient -up- iClient : Live (DemoMode=false)
    fakeClient -up- iClient : Offline Fake (DemoMode=true)
  }
}

frame "Background Worker Process" #F5F3FF {
  component "CatalogSyncWorker" <<async-worker>> as worker
}

' Ingress & Delegation
user --> pUi : OIDC Cookie [RO]
user --> pApi : JWT Bearer [RO]
admin --> pAdmin : Admin Policy [RO]
pUi --> auth : <<delegate>>
pApi --> auth : <<delegate>>
auth --> ui : GetUserId()
auth --> api : GetUserId()

' Cross-Subsystem Assemblies & Honest Concrete <<use>> Dependencies
ui -down-( iCatalog : <<dto>> ResourceSummaryDto [RO]
api -down-( iCatalog : <<dto>> ResourceSummaryDto [RO]
svc ..> rules : <<use>> pure static
svc ..> cfg : <<use>> <<config>>
svc ..> db : <<use>> EF SQL [RO · Sync]
pAdmin --> factory : TestConnection [RO]
liveClient ..> cfg : <<use>> <<config>>
worker ..> db : <<async>> durable sync job [RW]

note bottom of liveClient
  Secret Barrier: Secret values blocked;
  errors scrubbed before returning to UI.
end note

@enduml
```

---

## Renderer 3: Git-Native Markdown (`markdown` — `.md`)

Use when PlantUML and HTML viewers are unavailable (e.g., inline PR reviews or Git wikis). Always emit **all three sections**:

### 3.1 Provided & Required Interface Matrix

| Contract / Interface | Seam Kind | Providers (`—o` Lollipop) | Consumers (`—C` Socket) | Seam Payload | Access | Call Mode | Swappable? |
| :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: |
| `ISecretProviderClient` | Assembly (`○☾`) | `LiveProviderClient`, `FakeProviderClient` | `ClientFactory` | `«record» ConnectionTestResult` | `RO` | Sync (Out-of-Tx) | Yes (`Live` / `Fake`) |
| `ICatalogService` | Assembly (`○☾`) | `CatalogService` | `ResourceListUI`, `ResourceEndpoints` | `«dto» ResourceSummaryDto` | `RO` | Sync (DB Read) | Optional |
| `PathRules` | Direct `«use»` | *(Pure static rules)* | `CatalogService` | `string` / `Uri` | `Pure` | In-Process | No |
| `CatalogSyncJob` | Async Worker Seam | `CatalogSyncWorker` | `AppDbContext` | `«event» SyncCheckpoint` | `RW` | Durable `«async»` | N/A |

### 3.2 Gray-Area Operational & Failure Matrix

| Boundary / Seam | Trust / Secret Rule | Transaction / Process Scope | What Breaks If Bypassed? |
| :--- | :--- | :--- | :--- |
| `AuthPolicyGate` | Enforces fallback auth policy & extracts caller subject (`sub`). | Web Request Pipeline | Unauthenticated callers read catalog metadata or view another user's private resources. |
| `ISecretProviderClient` | Blocks reading secret values; scrubs tokens from error strings. | Strictly outside DB transactions | Local Demo mode hits live clusters; raw tokens leak into admin UI error banners. |
| `AppDbContext` | Reads local catalog tables only—never calls external cluster on page load. | Server-paged SQL `RO` query | One external API outage takes down every user catalog page. |
| `CatalogSyncWorker` | Runs under dedicated worker identity; never executes inside Web requests. | Separate Worker Process (`«async»`) | External provider latency starves Web request threads and drops scheduled sync retries. |

### 3.3 Structural Mermaid Approximation

```mermaid
flowchart TD
    subgraph Entry["Entry Surface (Web)"]
        UI["ResourceListUI"]
        API["ResourceEndpoints"]
    end
    subgraph App["Coordination (Application)"]
        SVC["CatalogService"]
    end
    subgraph Core["Pure Logic (Core)"]
        RULES["PathRules"]
    end
    subgraph Infra["External I/O (Infrastructure)"]
        DB[("AppDbContext")]
        FAC["ClientFactory"]
        LIVE["LiveProviderClient"]
        FAKE["FakeProviderClient"]
    end
    subgraph Worker["Worker Process (Async)"]
        SYNC["CatalogSyncWorker"]
    end
    UI -->|"requires (RO · ResourceSummaryDto)"| SVC
    API -->|"requires (RO · ResourceSummaryDto)"| SVC
    SVC -.->|"<<use>> pure"| RULES
    SVC -.->|"<<use>> RO SQL"| DB
    FAC -->|"requires ISecretProviderClient"| LIVE
    FAC -.->|"swappable DemoMode=true"| FAKE
    SYNC -.->|"<<async>> durable job"| DB
```

*(Note: Mermaid approximates UML 2 contracts with labeled arrows. Use `svg-html` or `plantuml` when exact geometric Lollipop `—o` and Socket `—C` notation is required.)*
