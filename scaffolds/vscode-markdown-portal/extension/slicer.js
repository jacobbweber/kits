"use strict";

/**
 * Core / Policy: Fence-safe adaptive Markdown header slicer & workspace file grouper.
 * Pure CommonJS with zero external dependencies.
 */

function deriveFallbackTitle(fileName) {
  const norm = String(fileName || "Document").replace(/\\/g, "/");
  const base = norm.split("/").pop() || "Document";
  return base.replace(/\.(md|markdown|mdx)$/i, "") || base;
}

function cleanHeadingTitle(raw) {
  return String(raw || "")
    .replace(/\s+#+\s*$/, "")
    .trim();
}

function extractFrontmatter(lines) {
  if (lines.length < 3 || lines[0].trim() !== "---") {
    return { entries: [], bodyStartIdx: 0 };
  }
  let closeIdx = -1;
  const maxScan = Math.min(lines.length, 65);
  for (let i = 1; i < maxScan; i++) {
    const t = lines[i].trim();
    if (t === "---" || t === "...") {
      closeIdx = i;
      break;
    }
  }
  if (closeIdx === -1) {
    return { entries: [], bodyStartIdx: 0 };
  }

  const entries = [];
  for (let i = 1; i < closeIdx; i++) {
    const m = lines[i].match(/^([A-Za-z0-9_-]+)\s*:\s*(.+)$/);
    if (m) {
      const key = m[1].trim();
      const value = m[2].trim().replace(/^["']|["']$/g, "");
      if (key && value && !value.startsWith("[") && !value.startsWith("{")) {
        entries.push({ key, value });
      }
    }
  }
  return { entries, bodyStartIdx: closeIdx + 1 };
}

function scanFenceSafeHeadings(lines, startIdx) {
  const headings = [];
  let inFence = false;
  let fenceChar = "";
  let fenceLen = 0;

  for (let i = startIdx; i < lines.length; i++) {
    const line = lines[i];
    const fenceMatch = line.match(/^\s{0,3}(`{3,}|~{3,})/);
    if (fenceMatch) {
      const marker = fenceMatch[1];
      const ch = marker[0];
      const len = marker.length;
      if (!inFence) {
        inFence = true;
        fenceChar = ch;
        fenceLen = len;
        continue;
      } else if (ch === fenceChar && len >= fenceLen && /^\s{0,3}[`~]+\s*$/.test(line)) {
        inFence = false;
        fenceChar = "";
        fenceLen = 0;
        continue;
      }
    }

    if (inFence) continue;

    const hMatch = line.match(/^\s{0,3}(#{1,6})\s+(.+?)\s*$/);
    if (hMatch) {
      const level = hMatch[1].length;
      const title = cleanHeadingTitle(hMatch[2]);
      if (title) {
        headings.push({
          level,
          title,
          lineIndex: i,
          line: i + 1, // 1-based line number in original file
        });
      }
    }
  }
  return headings;
}

function sliceMarkdownDocument(rawText, fileName) {
  const normalized = String(rawText ?? "")
    .replace(/^\uFEFF/, "")
    .replace(/\r\n/g, "\n");
  const lines = normalized.split("\n");
  const { entries: frontmatter, bodyStartIdx } = extractFrontmatter(lines);
  const allHeadings = scanFenceSafeHeadings(lines, bodyStartIdx);

  const fmTitle = frontmatter.find((e) => e.key.toLowerCase() === "title")?.value || "";
  const h1List = allHeadings.filter((h) => h.level === 1);
  const h2List = allHeadings.filter((h) => h.level === 2);
  const h3List = allHeadings.filter((h) => h.level === 3);
  const h4List = allHeadings.filter((h) => h.level === 4);

  let splitLevel = 0;
  if (h2List.length > 0) {
    splitLevel = 2;
  } else if (h1List.length >= 2) {
    splitLevel = 1;
  } else if (h3List.length > 0) {
    splitLevel = 3;
  } else if (h4List.length > 0) {
    splitLevel = 4;
  }

  // Determine document title and whether a leading H1 acts as the document banner
  let docTitle = fmTitle;
  let bannerH1 = null;
  if (
    allHeadings.length > 0 &&
    allHeadings[0].level === 1 &&
    (splitLevel !== 1 || h1List.length === 1)
  ) {
    const preH1 = lines.slice(bodyStartIdx, allHeadings[0].lineIndex).join("\n").trim();
    if (!preH1) {
      bannerH1 = allHeadings[0];
      if (!docTitle) {
        docTitle = bannerH1.title;
      }
    }
  }
  if (!docTitle) {
    docTitle = h1List[0]?.title || deriveFallbackTitle(fileName);
  }

  const cleanFullMarkdown = lines.slice(bodyStartIdx).join("\n").trim();
  const sections = [];

  if (splitLevel === 0) {
    const startLineIdx = bannerH1 ? bannerH1.lineIndex + 1 : bodyStartIdx;
    const bodyMd = lines.slice(startLineIdx).join("\n").trim();
    sections.push({
      id: "sec-0",
      title: "Overview",
      level: bannerH1 ? 1 : 0,
      line: bannerH1 ? bannerH1.line : Math.max(1, bodyStartIdx + 1),
      markdown: bodyMd || cleanFullMarkdown,
      subheadings: [],
    });
  } else {
    const splitTargets = allHeadings.filter(
      (h) => h !== bannerH1 && h.level <= splitLevel
    );

    if (splitTargets.length === 0) {
      const startLineIdx = bannerH1 ? bannerH1.lineIndex + 1 : bodyStartIdx;
      sections.push({
        id: "sec-0",
        title: "Overview",
        level: 1,
        line: bannerH1 ? bannerH1.line : Math.max(1, bodyStartIdx + 1),
        markdown: lines.slice(startLineIdx).join("\n").trim(),
        subheadings: [],
      });
    } else {
      const introStartIdx = bannerH1 ? bannerH1.lineIndex + 1 : bodyStartIdx;
      const introEndIdx = splitTargets[0].lineIndex;
      const introMd = lines.slice(introStartIdx, introEndIdx).join("\n").trim();

      if (introMd.length > 0) {
        sections.push({
          id: "sec-overview",
          title: "Overview",
          level: 1,
          line: bannerH1 ? bannerH1.line : Math.max(1, introStartIdx + 1),
          markdown: introMd,
          subheadings: [],
        });
      }

      for (let idx = 0; idx < splitTargets.length; idx++) {
        const cur = splitTargets[idx];
        const next = splitTargets[idx + 1];
        const bodyStart = cur.lineIndex + 1;
        const bodyEnd = next ? next.lineIndex : lines.length;
        const bodyMd = lines.slice(bodyStart, bodyEnd).join("\n").trim();
        const subheadings = allHeadings
          .filter(
            (h) =>
              h.lineIndex > cur.lineIndex &&
              h.lineIndex < bodyEnd &&
              h.level > cur.level
          )
          .map((h) => ({ level: h.level, title: h.title, line: h.line }));

        sections.push({
          id: `sec-${idx + 1}`,
          title: cur.title,
          level: cur.level,
          line: cur.line,
          markdown: bodyMd,
          subheadings,
        });
      }
    }
  }

  return {
    docTitle,
    splitLevel,
    frontmatter,
    headings: allHeadings.map((h) => ({ level: h.level, title: h.title, line: h.line })),
    sections,
    cleanFullMarkdown,
  };
}

const ROOT_PRIORITY = ["readme.md", "agents.md", "claude.md", "architecture.md", "changelog.md"];

function groupWorkspaceFiles(fileEntries) {
  const normalized = (Array.isArray(fileEntries) ? fileEntries : []).map((entry) => {
    const relPath = String(entry.relPath || "").replace(/\\/g, "/").replace(/^\/+/, "");
    const parts = relPath.split("/");
    const name = parts[parts.length - 1] || relPath;
    const folder = parts.length > 1 ? parts.slice(0, -1).join("/") : "Repository Root";
    return {
      ...entry,
      relPath,
      name,
      stem: deriveFallbackTitle(name),
      folder,
    };
  });

  const byFolder = new Map();
  for (const item of normalized) {
    if (!byFolder.has(item.folder)) {
      byFolder.set(item.folder, []);
    }
    byFolder.get(item.folder).push(item);
  }

  const folders = [...byFolder.keys()].sort((a, b) => {
    if (a === "Repository Root") return -1;
    if (b === "Repository Root") return 1;
    return a.localeCompare(b, undefined, { sensitivity: "base" });
  });

  return folders.map((folder) => {
    const files = byFolder.get(folder);
    files.sort((a, b) => {
      if (folder === "Repository Root") {
        const pa = ROOT_PRIORITY.indexOf(a.name.toLowerCase());
        const pb = ROOT_PRIORITY.indexOf(b.name.toLowerCase());
        if (pa !== -1 || pb !== -1) {
          if (pa === -1) return 1;
          if (pb === -1) return -1;
          return pa - pb;
        }
      }
      return a.name.localeCompare(b.name, undefined, { sensitivity: "base", numeric: true });
    });
    return { folder, files };
  });
}

module.exports = {
  sliceMarkdownDocument,
  groupWorkspaceFiles,
  deriveFallbackTitle,
};
