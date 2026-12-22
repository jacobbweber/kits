/**
 * Pure zero-dependency Architecture Brief generator (Markdown + valid Mermaid C4 Flowchart).
 * Safe for both browser BlueprintModal and Node CLI/MCP usage.
 */

function sanitizeMermaidId(raw) {
  const clean = String(raw || 'node').replace(/[^A-Za-z0-9_]/g, '_');
  return /^[0-9]/.test(clean) ? `n_${clean}` : clean;
}

function escapeMermaidLabel(raw) {
  return String(raw || '').replace(/"/g, "'").replace(/[\r\n]+/g, ' ').trim();
}

/**
 * Generate a portable PR/ADR-ready Markdown Architecture Brief from a CodeSpaceBlueprint.
 * @param {any} blueprint
 * @returns {string}
 */
export function generateArchitectureBriefMarkdown(blueprint) {
  const bp = blueprint || {};
  const clusters = Array.isArray(bp.clusters) ? bp.clusters : [];
  const macroEdges = Array.isArray(bp.macroEdges) ? bp.macroEdges : [];
  const mesoNodes = Array.isArray(bp.mesoNodes) ? bp.mesoNodes : [];
  const fileEdges = Array.isArray(bp.fileEdges) ? bp.fileEdges : [];
  const seam = bp.seamSummary || null;

  const langCounts = {};
  let errCount = 0;
  let graphCount = 0;
  let lintCount = 0;
  for (const n of mesoNodes) {
    const lang = n?.contractJson?.language || 'unknown';
    langCounts[lang] = (langCounts[lang] ?? 0) + 1;
    for (const d of n?.lintDiagnostics ?? []) {
      if (d?.severity === 'error') errCount += 1;
      else if (d?.category === 'anomaly' || String(d?.rule || '').startsWith('graph/')) {
        graphCount += 1;
      } else {
        lintCount += 1;
      }
    }
  }
  const langSummary = Object.entries(langCounts)
    .sort((a, b) => b[1] - a[1])
    .map(([k, v]) => `${k}: ${v}`)
    .join(', ');

  const lines = [
    `# Architecture Brief — ${bp.project || 'WORKSPACE'}`,
    '',
    `> Generated deterministically by CodeSpace 2050 (schema v${bp.schemaVersion || '2050.4'}) · ${bp.exportedAt || new Date().toISOString()}`,
    '',
    '## Overview',
    `- **Clusters:** ${clusters.length}`,
    `- **Macro Edges:** ${macroEdges.length}`,
    `- **Modules:** ${mesoNodes.length}`,
    `- **File-Level Edges:** ${fileEdges.length}`,
    `- **Diagnostics:** ${errCount} ERR · ${graphCount} GRAPH · ${lintCount} LINT`,
    `- **Languages:** ${langSummary || 'none'}`,
    '',
    '## C4 Subsystem & Context Map',
    '```mermaid',
    'flowchart LR',
  ];

  // Subsystem nodes
  for (const c of clusters) {
    const id = sanitizeMermaidId(c.id);
    const label = escapeMermaidLabel(`${c.name} (${c.moduleCount} files)`);
    lines.push(`  ${id}["${label}"]`);
  }

  // Macro conduits (distinguishing HTTP Bridge & Event Bus)
  for (const e of macroEdges.slice(0, 60)) {
    const src = sanitizeMermaidId(e.source);
    const dst = sanitizeMermaidId(e.target);
    if (e.isBridge) {
      lines.push(`  ${src} -. "HTTP Bridge" .-> ${dst}`);
    } else if (e.isEvent) {
      lines.push(`  ${src} -. "Event Bus" .-> ${dst}`);
    } else {
      lines.push(`  ${src} --> ${dst}`);
    }
  }

  // Outer external systems (C4 Context)
  const ioMeta = {
    db: 'External DB / Store',
    http: 'External HTTP APIs',
    fs: 'Local Filesystem',
    process: 'OS Subprocess',
    auth: 'Auth / Secret Vault',
  };
  if (seam?.externalIoCounts) {
    for (const [sysKey, metaLabel] of Object.entries(ioMeta)) {
      if (!(seam.externalIoCounts[sysKey] > 0)) continue;
      const extId = `ext_${sysKey}`;
      lines.push(`  ${extId}["${metaLabel}"]`);
      const touching = clusters.filter((c) =>
        mesoNodes.some((n) => n.clusterId === c.id && (n.externalIo ?? []).includes(sysKey))
      );
      for (const c of touching.slice(0, 8)) {
        lines.push(`  ${sanitizeMermaidId(c.id)} -.-> ${extId}`);
      }
    }
  }
  lines.push('```');

  // Conditional Sections
  if (seam?.bridges?.length) {
    lines.push('', `## Full-Stack HTTP Wire Bridges (${seam.bridges.length})`);
    for (const b of seam.bridges.slice(0, 15)) {
      lines.push(`- \`${b.endpoint}\` — \`${b.sourceClusterId}\` → \`${b.targetClusterId}\``);
    }
  }

  if (seam?.events?.totalEventLinks) {
    lines.push('', `## Event Bus / Pub-Sub Links (${seam.events.totalEventLinks})`);
    for (const ev of seam.events.links.slice(0, 15)) {
      lines.push(`- \`${ev.eventName}\` — \`${ev.sourceClusterId}\` → \`${ev.targetClusterId}\``);
    }
  }

  if (seam?.database) {
    lines.push(
      '',
      `## Database & Persistence (${seam.database.totalDbNodes} modules)`,
      `- **Breakdown:** ${seam.database.schemaCount} schema · ${seam.database.migrationCount} migration · ${seam.database.queryOwnerCount} query owner`
    );
    if (seam.database.tables?.length) {
      lines.push(`- **Tables:** ${seam.database.tables.map((t) => `\`${t}\``).join(', ')}`);
    }
  }

  if (seam?.auth) {
    lines.push(
      '',
      `## Auth & Trust Boundaries (${seam.auth.totalAuthNodes} modules)`,
      `- **Breakdown:** ${seam.auth.guardCount} guard · ${seam.auth.tokenSessionCount} token/session · ${seam.auth.rbacCount} rbac · ${seam.auth.secretVaultCount} vault`
    );
    for (const b of (seam.auth.boundaries ?? []).slice(0, 8)) {
      lines.push(`- \`${b.filePath}\` — ${b.roles.join(', ')}`);
    }
  }

  if (seam?.interfaceSummary) {
    lines.push(
      '',
      '## Interface Lollipop & Socket Summary',
      `- **Contracts Satisfied:** ${seam.interfaceSummary.satisfiedContracts} / ${seam.interfaceSummary.totalContracts} (${seam.interfaceSummary.implementationLinks} implementation links)`
    );
  }

  if (seam && seam.totalProdFiles > 0) {
    lines.push(
      '',
      '## Test Coverage & Untested Foundations',
      `- **Prod Modules Reached:** ${seam.testedProdFiles} / ${seam.totalProdFiles} (${seam.directlyTestedProdFiles} direct, ${seam.totalTestFiles} test files)`
    );
    for (const f of (seam.untestedFoundations ?? []).slice(0, 8)) {
      lines.push(`- \`${f.filePath}\` — ${f.prodInDegree} production callers, 0 test edges`);
    }
  }

  if (seam?.hotspots?.totalHotspots) {
    lines.push(
      '',
      `## Git Churn × Complexity Hotspots (${seam.hotspots.windowDays}d)`
    );
    for (const h of seam.hotspots.items.slice(0, 8)) {
      lines.push(
        `- \`${h.filePath}\` — score **${h.score}/100** (${h.level}) · ${h.commits90d} commits · ${h.linesChanged90d} lines changed${h.untested ? ' · *untested*' : ''}`
      );
    }
  }

  if (seam?.smells?.totalSmellNodes) {
    lines.push(
      '',
      `## Architectural Smells (${seam.smells.totalSmellNodes} modules)`,
      `- **Counts:** ${seam.smells.godModuleCount} god module · ${seam.smells.passThroughCount} pass-through · ${seam.smells.boundaryLeakCount} boundary leak`
    );
    for (const s of (seam.smells.items ?? []).slice(0, 8)) {
      lines.push(`- \`${s.filePath}\` — ${s.smells.join(', ')} (${s.lineCount} LOC, deg ${s.degree})`);
    }
  }

  lines.push('');
  return lines.join('\n');
}
