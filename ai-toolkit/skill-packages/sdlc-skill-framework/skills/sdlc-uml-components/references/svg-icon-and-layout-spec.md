# Inline SVG Iconography, Lollipop/Socket Geometry & Layout Spec (`sdlc-uml-components`)

Read this reference during **Step 5** whenever rendering `svg-html`. All SVG iconography is 100% inline (zero external CDNs, zero raster images, crisp at any zoom).

---

## 1. Unified Inline SVG Archetype Icon Set (`24×24`)

Embed these `<symbol>` definitions once inside the diagram's `<svg><defs>` block and instantiate them with `<use href="#ico-<key>" x="..." y="..." width="18" height="18" />`. All icons use `fill="none"`, `stroke="currentColor"`, `stroke-width="1.75"`, `stroke-linecap="round"`, and `stroke-linejoin="round"`.

| Archetype Key | Visual Metaphor | Use For |
| :--- | :--- | :--- |
| `ui-surface` | Browser viewport with split pane | Web pages, SPAs, Blazor/React views, CLI screens |
| `http-port` | API brackets `< / >` | REST/Minimal API endpoints, GraphQL, gRPC ports |
| `auth-gate` | Shield with keyhole | OIDC/JWT auth middleware, route policies, identity extractors |
| `pure-core` | Hexagon prism with inner diamond | Zero-I/O domain rules, pure functions, state machines, value types |
| `service-coordinator` | Orchestration crossbar | Application services, use-case coordinators, query handlers |
| `database-schema` | Multi-ring database cylinder | PostgreSQL/SQL/NoSQL stores, ORM `DbContext`, migrations |
| `secret-store` | Locked safe with dial | External secret managers, KMS, HSM, credential stores |
| `async-worker` | Queue stack with execution pulse | Background workers, durable job servers, event consumers |
| `external-client` | Network globe with outbound arrow | Live HTTP/SDK integration clients, token-caching adapters |
| `fake-simulator` | Lab flask | Offline DemoMode fakes, in-memory simulators, test doubles |
| `factory-router` | Forked switch router | DI factories, strategy routers, provider resolvers |
| `actor` | Minimal geometric user silhouette | External human users or administrators (replaces stick figures) |
| `uml-comp` | Miniature UML 2 component glyph (`16×16`) | Subtle top-right stereotype badge confirming UML 2 compliance |

### Canonical `<defs>` Icon Snippet

```xml
<defs>
  <symbol id="ico-ui-surface" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <rect x="2.5" y="4" width="19" height="16" rx="2.5"/>
    <line x1="2.5" y1="9" x2="21.5" y2="9"/>
    <circle cx="5.5" cy="6.5" r="0.8" fill="currentColor" stroke="none"/>
    <circle cx="8" cy="6.5" r="0.8" fill="currentColor" stroke="none"/>
    <line x1="8.5" y1="9" x2="8.5" y2="20"/>
    <line x1="11.5" y1="13" x2="18.5" y2="13"/>
    <line x1="11.5" y1="16.5" x2="16.5" y2="16.5"/>
  </symbol>

  <symbol id="ico-http-port" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <polyline points="7 7 3 12 7 17"/>
    <polyline points="17 7 21 12 17 17"/>
    <line x1="14" y1="6.5" x2="10" y2="17.5"/>
  </symbol>

  <symbol id="ico-auth-gate" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <path d="M12 3L4.5 6.2V11.5C4.5 16.4 7.7 20.1 12 21.5C16.3 20.1 19.5 16.4 19.5 11.5V6.2L12 3Z"/>
    <circle cx="12" cy="11" r="1.8"/>
    <line x1="12" y1="12.8" x2="12" y2="15.8"/>
  </symbol>

  <symbol id="ico-pure-core" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <polygon points="12 2.5 20.2 7.25 20.2 16.75 12 21.5 3.8 16.75 3.8 7.25"/>
    <polygon points="12 7.5 16 12 12 16.5 8 12"/>
    <circle cx="12" cy="12" r="1.2" fill="currentColor" stroke="none"/>
  </symbol>

  <symbol id="ico-service-coordinator" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <rect x="8.5" y="3" width="7" height="5" rx="1.2"/>
    <rect x="3" y="16" width="6.5" height="5" rx="1.2"/>
    <rect x="14.5" y="16" width="6.5" height="5" rx="1.2"/>
    <path d="M12 8V12M6.25 16V12H17.75V16"/>
  </symbol>

  <symbol id="ico-database-schema" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <ellipse cx="12" cy="6" rx="7.5" ry="2.8"/>
    <path d="M4.5 6V18C4.5 19.55 7.86 20.8 12 20.8C16.14 20.8 19.5 19.55 19.5 18V6"/>
    <path d="M4.5 12C4.5 13.55 7.86 14.8 12 14.8C16.14 14.8 19.5 13.55 19.5 12"/>
  </symbol>

  <symbol id="ico-secret-store" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <rect x="3.5" y="3.5" width="17" height="17" rx="2.5"/>
    <circle cx="12" cy="12" r="4"/>
    <circle cx="12" cy="12" r="1.1" fill="currentColor" stroke="none"/>
    <line x1="12" y1="8" x2="12" y2="9.6"/>
    <line x1="16" y1="12" x2="14.4" y2="12"/>
    <line x1="12" y1="16" x2="12" y2="14.4"/>
    <line x1="8" y1="12" x2="9.6" y2="12"/>
    <line x1="2" y1="8" x2="3.5" y2="8"/>
    <line x1="2" y1="16" x2="3.5" y2="16"/>
  </symbol>

  <symbol id="ico-async-worker" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <rect x="3" y="4.5" width="7" height="3.2" rx="1"/>
    <rect x="3" y="10.4" width="7" height="3.2" rx="1"/>
    <rect x="3" y="16.3" width="7" height="3.2" rx="1"/>
    <line x1="10" y1="12" x2="12.5" y2="12"/>
    <path d="M16.5 5.5L13.5 12H17.5L14.5 18.5"/>
  </symbol>

  <symbol id="ico-external-client" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="10.5" cy="13.5" r="7"/>
    <ellipse cx="10.5" cy="13.5" rx="3.2" ry="7"/>
    <line x1="3.5" y1="13.5" x2="17.5" y2="13.5"/>
    <polyline points="15.5 3.5 20.5 3.5 20.5 8.5"/>
    <line x1="14.5" y1="9.5" x2="20.5" y2="3.5"/>
  </symbol>

  <symbol id="ico-fake-simulator" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <path d="M9.5 3H14.5M10.5 3V8.8L5.2 18.2C4.6 19.3 5.4 20.5 6.6 20.5H17.4C18.6 20.5 19.4 19.3 18.8 18.2L13.5 8.8V3"/>
    <line x1="7.5" y1="15" x2="16.5" y2="15"/>
    <circle cx="10.5" cy="17.8" r="0.8" fill="currentColor" stroke="none"/>
    <circle cx="13.8" cy="17.2" r="0.8" fill="currentColor" stroke="none"/>
  </symbol>

  <symbol id="ico-factory-router" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="5" cy="12" r="2"/>
    <circle cx="19" cy="6.5" r="2"/>
    <circle cx="19" cy="17.5" r="2"/>
    <path d="M7 12H11L15 6.5H17"/>
    <path d="M11 12L15 17.5H17"/>
  </symbol>

  <symbol id="ico-actor" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="12" cy="7.5" r="3.5"/>
    <path d="M4.5 20C4.5 15.8 7.8 13.5 12 13.5C16.2 13.5 19.5 15.8 19.5 20"/>
  </symbol>

  <symbol id="ico-uml-comp" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.3">
    <rect x="4" y="1.5" width="10.5" height="13" rx="1"/>
    <rect x="1.5" y="4" width="4.5" height="2.6" rx="0.5" fill="var(--uml-surface)"/>
    <rect x="1.5" y="9.4" width="4.5" height="2.6" rx="0.5" fill="var(--uml-surface)"/>
  </symbol>
</defs>
```

---

## 2. Exact Lollipop (`—o`) & Socket (`—C`) Geometry Math

Place every Assembly Connector joint at an integer center `(cx, cy)` on an `8px` layout grid.
- **Lollipop Ball (Provider):** `<circle cx="cx" cy="cy" r="7" fill="var(--uml-surface)" stroke-width="2.2" />`
- **Socket Cup (Consumer):** Semicircular SVG arc of radius **`R = 11.5`** centered at `(cx, cy)`, leaving a crisp **`4.5px` air gap** around the ball so the interlocking joint reads clearly at every zoom level.

Use these exact verified SVG screen-coordinate (`+y` down) arc paths for each Consumer → Provider direction:

| Layout Direction | Socket Opens Toward | Exact Socket `<path d="...">` (`R = 11.5`) | Consumer Stem Joins | Provider Stem Joins |
| :--- | :--- | :--- | :--- | :--- |
| **Consumer ABOVE → Provider BELOW** | Down (`∩` arch) | `M (cx-11.5) cy A 11.5 11.5 0 0 1 (cx+11.5) cy` | `(cx, cy - 11.5)` | `(cx, cy + 7)` |
| **Consumer BELOW → Provider ABOVE** | Up (`∪` cup) | `M (cx-11.5) cy A 11.5 11.5 0 0 0 (cx+11.5) cy` | `(cx, cy + 11.5)` | `(cx, cy - 7)` |
| **Consumer LEFT → Provider RIGHT** | Right (`C` cup) | `M cx (cy-11.5) A 11.5 11.5 0 0 0 cx (cy+11.5)` | `(cx - 11.5, cy)` | `(cx + 7, cy)` |
| **Consumer RIGHT → Provider LEFT** | Left (`)` cup) | `M cx (cy-11.5) A 11.5 11.5 0 0 1 cx (cy+11.5)` | `(cx + 11.5, cy)` | `(cx - 7, cy)` |

Never draw an inverted socket cup where the Consumer stem attaches to the open side of the arc. The stem ALWAYS connects to the rounded back apex of the cup. Keep the exact semicircle invariant **`R = half-chord`** (`|end - start| / 2`) everywhere—including miniature legend icons—so the arc center always matches the Lollipop ball center `(cx, cy)` and the Consumer stem meets the apex with `0px` gap.

---

## 3. Interactive Provider Snap-Swap Mechanics (`Live` vs. `Fake / Demo`)

For substitution seams where two providers implement the same interface `IContract`:
1. Render **one shared Socket** at `(cx, cy)` wired to the Consumer (`ClientFactory` or coordinator).
2. Render **two provider arms** (`<g class="provider-arm" data-seam="..." data-mode="live|fake">`) inside `#layer-wires` (**behind** `#layer-cards`), extending each arm's base stem `10px` inside its provider card so standby translation never detaches the wire:
   - **Engaged Provider (`.is-engaged`):** `transform: translate(0px, 0px); opacity: 1;` — Lollipop ball snaps cleanly to `(cx, cy)` inside the Socket cup, stroked in high-contrast active accent (`--uml-primary` for Live, `--uml-sim` for Fake/Demo), plus a subtle animated snap ring (`transform-origin: cx cy`).
   - **Standby Provider (`.is-standby-left` / `.is-standby-right`):** Translates diagonally away from the joint (e.g., `translate(-34px, 18px)` for a lower-left provider, `translate(34px, 18px)` for a lower-right provider), drops to `opacity: 0.40`, switches stem to dashed stroke, and parks its ball visibly **unplugged** outside the Socket cup without colliding with the engaged rail.
3. Mark downstream live-only network wires, egress boundary ports, and live-only access badges with `data-live-only="true"` (or toggle `.live-network-bypassed` on all three together). When `Fake / Demo` mode is active, dim those elements and reveal a crisp **`Zero Network I/O (Bypassed)`** pill. Ensure CSS keeps `.provider-card-dim` and `.live-network-bypassed` at higher specificity than `.has-focus .in-focus` so standby and bypassed elements remain visibly dimmed even while the substitution seam is selected.
4. Always include `@media (prefers-reduced-motion: reduce)` disabling snap transitions and async wire flow animation.

---

## 4. Card Anatomy, Overlays & Orthogonal Routing Guardrails

- **Component Card Dimensions:** Width `208–248px`, height `82–96px`, `rx="10"`, `4px` left semantic accent stripe.
  - Row 1: `18×18` archetype `<use>` icon + `«component»` stereotype + subtle `14×14` `<use href="#ico-uml-comp"/>` in the top-right corner.
  - Row 2: Bold title (`13px`, `font-weight: 700`, max ~26 chars; wrap or size down cleanly—never overflow card border).
  - Row 3: Compact 1-line subtitle (`10.5px`, muted) + compact tag pill (`Pure · 0 I/O`, `RO SQL`, `Token Cache`, `DemoMode Only`).
- **Boundary Ports:** `14×14` square `<rect rx="2">` straddling the subsystem outer border, paired with a monospace route/protocol tag (`GET /api/...`, `/resources`, `PostgreSQL`).
- **Payload Chips on the Seam:** Rounded `<rect rx="11" height="22">` riding directly over the connector midpoint with opaque `--uml-surface` fill, accented border, and `«dto»` / `«record»` monospace label.
- **Access Mode Pills (`RO` / `RW`):** Crisp `26×16` badge (`rx="4"`) attached alongside each operational connector (`RO` emerald/cyan, `RW` amber/coral).
- **Wire Styles:**
  - **Sync Assembly / Call:** Solid `2px` orthogonal path (`M ... L ...`).
  - **Async Durable Job / Queue:** Dashed `2px` path (`stroke-dasharray: 7 5`) with gentle `dashflow` keyframe animation (`@keyframes umlDash { to { stroke-dashoffset: -24; } }`).
  - **Direct `«use»` Dependency:** Dashed `1.6px` path (`stroke-dasharray: 5 4`) with open V-arrowhead marker (`marker-end="url(#arrow-use)"`) ALWAYS pointing **FROM Consumer TO Supplier** (e.g., `Infrastructure - - -> «use» PureCoreConfig`, never outward from Pure Core) with a `≥ 12px` straight approach segment into the target card so the marker never distorts.
  - **Delegation (`«delegate»`):** Solid `1.8px` path with open triangle/V arrow pointing from boundary port to internal component.
  - **Dependency Violation:** High-contrast `2.4px` error-red path with `⚠ VIOLATION` pill.
- **Orthogonal Routing, Text-Width Budgets, Header Clearance & Bridge Jumps:**
  - Route all wires orthogonally on an `8px` grid with clean `6px` rounded bends where turning.
  - Maintain `≥ 24px` gutter between parallel wires and `≥ 14px` padding around every label.
  - Size every `<rect>` behind `<text>` conservatively for cross-OS font stacks (`Segoe UI` / `Inter` / `Menlo` / `Consolas`): estimate `mono_px = chars × fontSize × 0.62`, `caps_bold_px = chars × fontSize × (0.72 + letterSpacingEm)`, and `title_bold_px = chars × fontSize × 0.58`; enforce `rectWidth ≥ estimatedPx + 16px` and `cardInnerWidth ≥ titlePx + 12px`.
  - Place `«subsystem»` and `Tx Halo` header labels strictly in wire-free horizontal slots (verify the **full estimated text width**, not just the pill `<rect>`, clears every vertical wire by `≥ 12px`), and start inner Tx halos `≥ 30px` below their parent subsystem header.
  - Give all wire labels an opaque background `<rect>` matching `--uml-canvas` so wires never strike through text.
  - Whenever a cross-cutting `«use»` or config wire must cross a vertical I/O wire, insert a clean `8px` semicircular circuit bridge jump (`L (x-8) y A 8 8 0 0 1 (x+8) y`, or `sweep=0` when routing right-to-left so the arch hops cleanly upward!) so crossings never look like junctions.
- **Overlay Toggle Layers:** Wrap gray-area visuals in dedicated `<g>` groups (`#layer-trust`, `#layer-tx`, `#layer-payloads`, `#layer-access`) so toolbar checkboxes toggle each lens cleanly via CSS classes without shifting layout coordinates.
