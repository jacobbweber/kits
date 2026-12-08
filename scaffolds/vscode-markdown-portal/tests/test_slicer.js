"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const { sliceMarkdownDocument, groupWorkspaceFiles } = require("../extension/slicer.js");

test("slices standard H1 + intro + H2 sections while keeping H3 subsections inside H2", () => {
  const md = [
    "# Service Runbook",
    "",
    "Intro paragraph explaining service ownership.",
    "",
    "## Architecture",
    "Top-level architecture notes.",
    "",
    "### Data Flow",
    "Nested subsection stays inside Architecture.",
    "",
    "## Operations",
    "Restart and health check steps.",
  ].join("\n");

  const res = sliceMarkdownDocument(md, "docs/runbook.md");
  assert.equal(res.docTitle, "Service Runbook");
  assert.equal(res.splitLevel, 2);
  assert.equal(res.sections.length, 3);

  assert.equal(res.sections[0].title, "Overview");
  assert.equal(res.sections[0].line, 1);
  assert.match(res.sections[0].markdown, /Intro paragraph/);

  assert.equal(res.sections[1].title, "Architecture");
  assert.equal(res.sections[1].line, 5);
  assert.match(res.sections[1].markdown, /### Data Flow/);
  assert.equal(res.sections[1].subheadings.length, 1);
  assert.equal(res.sections[1].subheadings[0].title, "Data Flow");
  assert.equal(res.sections[1].subheadings[0].line, 8);

  assert.equal(res.sections[2].title, "Operations");
  assert.equal(res.sections[2].line, 11);
});

test("omits Overview tab when H1 is immediately followed by H2 without intro prose", () => {
  const md = [
    "# System Design",
    "",
    "## First Section",
    "Body A",
    "",
    "## Second Section",
    "Body B",
  ].join("\n");

  const res = sliceMarkdownDocument(md, "design.md");
  assert.equal(res.docTitle, "System Design");
  assert.equal(res.sections.length, 2);
  assert.equal(res.sections[0].title, "First Section");
  assert.equal(res.sections[1].title, "Second Section");
});

test("never splits on # comments inside backtick or tilde fenced code blocks", () => {
  const md = [
    "# CLI Guide",
    "",
    "## Setup",
    "Run the script:",
    "```bash",
    "# Not an H1",
    "## Not an H2",
    "echo 'ok'",
    "```",
    "",
    "~~~~python",
    "### Also not a heading",
    "x = 1",
    "~~~~",
    "",
    "## Verification",
    "Check output.",
  ].join("\n");

  const res = sliceMarkdownDocument(md, "cli.md");
  assert.equal(res.sections.length, 2);
  assert.equal(res.sections[0].title, "Setup");
  assert.match(res.sections[0].markdown, /## Not an H2/);
  assert.match(res.sections[0].markdown, /### Also not a heading/);
  assert.equal(res.sections[1].title, "Verification");
});

test("parses YAML frontmatter cleanly and preserves accurate 1-based source line numbers", () => {
  const md = [
    "---",
    "title: ADR-042 Token Caching",
    "status: Accepted",
    "owner: Platform Team",
    "---",
    "",
    "## Context",
    "Tokens expire every 60m.",
    "",
    "## Decision",
    "Cache in memory with 5m refresh buffer.",
  ].join("\n");

  const res = sliceMarkdownDocument(md, "docs/adr/042.md");
  assert.equal(res.docTitle, "ADR-042 Token Caching");
  assert.equal(res.frontmatter.length, 3);
  assert.deepEqual(res.frontmatter[1], { key: "status", value: "Accepted" });
  assert.equal(res.sections.length, 2);
  assert.equal(res.sections[0].title, "Context");
  assert.equal(res.sections[0].line, 7);
  assert.equal(res.sections[1].title, "Decision");
  assert.equal(res.sections[1].line, 10);
});

test("adapts gracefully to H1-only, H3-only, and headerless Markdown documents", () => {
  const h1Only = "# Part One\nAlpha\n\n# Part Two\nBeta";
  const r1 = sliceMarkdownDocument(h1Only, "parts.md");
  assert.equal(r1.splitLevel, 1);
  assert.equal(r1.sections.length, 2);
  assert.equal(r1.sections[0].title, "Part One");
  assert.equal(r1.sections[1].title, "Part Two");

  const h3Only = "# Changelog\n\n### Added\n- Feature X\n\n### Fixed\n- Bug Y";
  const r3 = sliceMarkdownDocument(h3Only, "CHANGELOG.md");
  assert.equal(r3.splitLevel, 3);
  assert.equal(r3.sections.length, 2);
  assert.equal(r3.sections[0].title, "Added");
  assert.equal(r3.sections[1].title, "Fixed");

  const noHeaders = "Just plain notes.\n\n- Bullet 1\n- Bullet 2";
  const r0 = sliceMarkdownDocument(noHeaders, "notes/todo.md");
  assert.equal(r0.docTitle, "todo");
  assert.equal(r0.splitLevel, 0);
  assert.equal(r0.sections.length, 1);
  assert.equal(r0.sections[0].title, "Overview");
  assert.match(r0.sections[0].markdown, /Bullet 1/);
});

test("groups Windows and POSIX workspace paths cleanly with README prioritized in root", () => {
  const groups = groupWorkspaceFiles([
    { relPath: "docs\\api\\endpoints.md" },
    { relPath: "CHANGELOG.md" },
    { relPath: "README.md" },
    { relPath: "docs/overview.md" },
    { relPath: "AGENTS.md" },
  ]);

  assert.equal(groups[0].folder, "Repository Root");
  assert.deepEqual(
    groups[0].files.map((f) => f.relPath),
    ["README.md", "AGENTS.md", "CHANGELOG.md"]
  );
  assert.equal(groups[1].folder, "docs");
  assert.equal(groups[2].folder, "docs/api");
});
