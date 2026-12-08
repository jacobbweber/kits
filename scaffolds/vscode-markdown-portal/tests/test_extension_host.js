"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const Module = require("node:module");

function createMockVscode(workspaceDir, filesMap) {
  const registeredCommands = new Map();
  const textChangeListeners = [];
  let createdPanel = null;
  let shownEditorCall = null;

  const uris = Object.keys(filesMap).map((rel) => {
    const fsPath = path.join(workspaceDir, rel);
    return { fsPath, scheme: "file", path: fsPath.replace(/\\/g, "/") };
  });

  const mockVscode = {
    ViewColumn: { One: 1, Beside: -2 },
    TextEditorRevealType: { InCenter: 2 },
    Position: class Position {
      constructor(line, character) {
        this.line = line;
        this.character = character;
      }
    },
    Range: class Range {
      constructor(start, end) {
        this.start = start;
        this.end = end;
      }
    },
    Selection: class Selection {
      constructor(anchor, active) {
        this.anchor = anchor;
        this.active = active;
      }
    },
    Uri: {
      file: (p) => ({ fsPath: p, scheme: "file", path: p.replace(/\\/g, "/") }),
    },
    commands: {
      registerCommand: (id, fn) => {
        registeredCommands.set(id, fn);
        return { dispose() {} };
      },
    },
    workspace: {
      workspaceFolders: [
        {
          name: "demo-repo",
          uri: { fsPath: workspaceDir, scheme: "file", path: workspaceDir.replace(/\\/g, "/") },
        },
      ],
      textDocuments: [],
      findFiles: async () => uris,
      fs: {
        readFile: async (uri) => {
          const rel = path.relative(workspaceDir, uri.fsPath).replace(/\\/g, "/");
          const txt = filesMap[rel];
          if (typeof txt !== "string") {
            throw new Error(`Mock file not found: ${rel}`);
          }
          return Buffer.from(txt, "utf8");
        },
      },
      openTextDocument: async (uri) => ({
        uri,
        lineCount: 100,
        getText: () => {
          const rel = path.relative(workspaceDir, uri.fsPath).replace(/\\/g, "/");
          return filesMap[rel] || "";
        },
      }),
      onDidChangeTextDocument: (fn) => {
        textChangeListeners.push(fn);
        return { dispose() {} };
      },
      createFileSystemWatcher: () => ({
        onDidCreate: () => ({ dispose() {} }),
        onDidDelete: () => ({ dispose() {} }),
        onDidChange: () => ({ dispose() {} }),
        dispose() {},
      }),
    },
    window: {
      activeTextEditor: null,
      createWebviewPanel: (viewType, title, showOptions, options) => {
        const postedMessages = [];
        let receiveHandler = null;
        let disposeHandler = null;
        createdPanel = {
          viewType,
          title,
          showOptions,
          options,
          postedMessages,
          revealedWith: null,
          reveal(col) {
            this.revealedWith = col;
          },
          onDidDispose(fn) {
            disposeHandler = fn;
            return { dispose() {} };
          },
          triggerDispose() {
            if (disposeHandler) disposeHandler();
          },
          webview: {
            cspSource: "vscode-webview://test-source",
            html: "",
            postMessage: async (msg) => {
              postedMessages.push(msg);
              return true;
            },
            onDidReceiveMessage: (fn) => {
              receiveHandler = fn;
              return { dispose() {} };
            },
          },
          async simulateWebviewMessage(msg) {
            if (receiveHandler) {
              await receiveHandler(msg);
            }
          },
        };
        return createdPanel;
      },
      showTextDocument: async (doc, opts) => {
        const editor = {
          document: doc,
          opts,
          selection: null,
          revealedRange: null,
          revealRange(range, revealType) {
            this.revealedRange = { range, revealType };
          },
        };
        shownEditorCall = editor;
        return editor;
      },
    },
  };

  return {
    mockVscode,
    registeredCommands,
    getCreatedPanel: () => createdPanel,
    getShownEditorCall: () => shownEditorCall,
    textChangeListeners,
  };
}

test("activates commands, renders CSP-nonced Webview, serves sliced docs, persists theme, and jumps to source lines", async () => {
  const tmpWorkspace = fs.mkdtempSync(path.join(os.tmpdir(), "md-portal-ws-"));
  const filesMap = {
    "README.md": "# Demo Repo\n\nWelcome intro.\n\n## Quick Start\nRun tests.\n\n## Architecture\n```mermaid\nflowchart LR\n  A --> B\n```",
    "docs/guide.md": "# Operations Guide\n\n## Deployment\nDeploy steps.\n\n## Rollback\nRollback steps.",
  };

  const harness = createMockVscode(tmpWorkspace, filesMap);

  const origLoad = Module._load;
  Module._load = function (request, parent, isMain) {
    if (request === "vscode") return harness.mockVscode;
    return origLoad.call(this, request, parent, isMain);
  };

  try {
    delete require.cache[require.resolve("../extension/extension.js")];
    const ext = require("../extension/extension.js");

    const stateStore = new Map();
    const context = {
      extensionPath: path.resolve(__dirname, "../extension"),
      subscriptions: [],
      globalState: {
        get: (k, def) => (stateStore.has(k) ? stateStore.get(k) : def),
        update: async (k, v) => {
          stateStore.set(k, v);
        },
      },
    };

    ext.activate(context);
    assert.ok(harness.registeredCommands.has("markdownPortal.openReader"));
    assert.ok(harness.registeredCommands.has("markdownPortal.openActiveFile"));

    // Open targeting docs/guide.md
    harness.mockVscode.window.activeTextEditor = {
      document: {
        languageId: "markdown",
        uri: { fsPath: path.join(tmpWorkspace, "docs/guide.md"), scheme: "file" },
      },
    };

    await harness.registeredCommands.get("markdownPortal.openActiveFile")();
    const panel = harness.getCreatedPanel();
    assert.ok(panel, "WebviewPanel should be created");
    assert.match(panel.webview.html, /Content-Security-Policy/);
    assert.match(panel.webview.html, /script-src 'nonce-[A-Za-z0-9]+'/);
    assert.doesNotMatch(panel.webview.html, /\sonclick=/i);

    // Webview sends ready -> receives initial state focused on docs/guide.md
    await panel.simulateWebviewMessage({ type: "ready" });
    const initMsg = panel.postedMessages.find((m) => m.type === "state");
    assert.ok(initMsg, "Expected state payload after ready");
    assert.equal(initMsg.activeRelPath, "docs/guide.md");
    assert.equal(initMsg.doc.docTitle, "Operations Guide");
    assert.equal(initMsg.doc.sections.length, 2);
    assert.equal(initMsg.theme, "dark-slate");

    // Persist theme change
    await panel.simulateWebviewMessage({ type: "setTheme", theme: "midnight-blue" });
    assert.equal(stateStore.get("markdownPortal.theme"), "midnight-blue");

    // Switch file to README.md
    panel.postedMessages.length = 0;
    await panel.simulateWebviewMessage({ type: "selectFile", relPath: "README.md" });
    const switchMsg = panel.postedMessages.find((m) => m.type === "state");
    assert.ok(switchMsg);
    assert.equal(switchMsg.activeRelPath, "README.md");
    assert.equal(switchMsg.doc.sections[0].title, "Overview");
    assert.equal(switchMsg.doc.sections[1].title, "Quick Start");

    // Jump to source line (1-based line 8 -> 0-based line 7)
    await panel.simulateWebviewMessage({ type: "openSourceLine", relPath: "docs/guide.md", line: 6 });
    const shown = harness.getShownEditorCall();
    assert.ok(shown, "Expected showTextDocument to be invoked");
    assert.equal(shown.selection.anchor.line, 5);
  } finally {
    Module._load = origLoad;
    fs.rmSync(tmpWorkspace, { recursive: true, force: true });
  }
});
