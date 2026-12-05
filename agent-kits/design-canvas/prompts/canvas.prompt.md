---
name: canvas
description: Generate an interactive visual Design & Engineering canvas (self-contained HTML or Obsidian .canvas JSON) mapping conceptual layers, puzzle-piece contract seams, Design vs. Engineering pieces, end-to-end flows, breakage failure modes, and a toggleable Repo Folder Scaffold column.
argument-hint: "[Optional format: 'html' | 'obsidian'] [Optional scope: 'spec' | 'diff' | 'code'] <target feature, increment doc, PR diff, or folder>"
agent: agent
---

Read and follow [`SKILL.md`](../SKILL.md) to run **`design-canvas`**.

1. Inspect the target spec, PR diff, or existing feature read-only—never modify application source code.
2. Separate **Conceptual Layers (WHY)** from **Repo Folder Scaffold (WHERE)**, classify every component cleanly as **`Design` (contract/rule/shape)** or **`Engineering` (plumbing/I/O/UI)**, expose the key `🧩` puzzle-piece seams, include a concrete **"What Breaks Without This?"** failure mode per node, and wire 1–3 real **End-to-End Flow Traces**.
3. Render the requested format (`html` standalone interactive file by default, or `obsidian` valid JSON Canvas 1.0 `.canvas` file) and verify that every node ID, flow step, seam link, and code snippet is valid before sharing the output link.
