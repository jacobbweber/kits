"use strict";

const vscode = require("vscode");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { sliceMarkdownDocument, groupWorkspaceFiles } = require("./slicer.js");

const VIEW_TYPE = "markdownPortal.reader";
const THEME_KEY = "markdownPortal.theme";
const PIN_KEY = "markdownPortal.drawerPinned";
const VALID_THEMES = new Set(["dark-slate", "midnight-blue", "paper-on-dark"]);
const EXCLUDE_GLOB =
  "**/{node_modules,.git,bin,obj,dist,build,out,target,.venv,venv,__pycache__,.next,.nuxt,coverage,.tox,.pytest_cache}/**";

function createNonce() {
  return crypto.randomBytes(18).toString("base64").replace(/[^A-Za-z0-9]/g, "");
}

function escapeInlineClose(src, tag) {
  const re = new RegExp(`</(${tag})`, "gi");
  return String(src || "").replace(re, "<\\/$1");
}

function normalizePosix(p) {
  return String(p || "").replace(/\\/g, "/");
}

class MarkdownPortalCoordinator {
  constructor(context) {
    this.context = context;
    this.panel = null;
    this.webviewReady = false;
    this.filesByRel = new Map(); // relPath -> { relPath, uri, rootName }
    this.groups = [];
    this.workspaceName = "Workspace";
    this.activeRelPath = "";
    this.pendingAnchor = "";
    this.debounceTimer = null;
    this.disposables = [];
  }

  getTheme() {
    const raw = String(this.context.globalState.get(THEME_KEY, "dark-slate") || "dark-slate");
    return VALID_THEMES.has(raw) ? raw : "dark-slate";
  }

  getDrawerPinned() {
    return Boolean(this.context.globalState.get(PIN_KEY, false));
  }

  resolveTargetRelPath(targetUri) {
    if (!targetUri || !targetUri.fsPath) return "";
    const targetNorm = path.resolve(targetUri.fsPath);
    for (const [rel, entry] of this.filesByRel.entries()) {
      if (path.resolve(entry.uri.fsPath) === targetNorm) {
        return rel;
      }
    }
    const folders = vscode.workspace.workspaceFolders || [];
    for (const wf of folders) {
      const rootPath = path.resolve(wf.uri.fsPath);
      if (targetNorm.startsWith(rootPath + path.sep)) {
        const rel = normalizePosix(path.relative(rootPath, targetNorm));
        const key = folders.length > 1 ? `${wf.name}/${rel}` : rel;
        this.filesByRel.set(key, { relPath: key, uri: targetUri, rootName: wf.name });
        return key;
      }
    }
    // Standalone external .md file outside workspace folder
    const extKey = `External/${path.basename(targetNorm)}`;
    this.filesByRel.set(extKey, { relPath: extKey, uri: targetUri, rootName: "External" });
    return extKey;
  }

  async scanWorkspaceFiles() {
    const folders = vscode.workspace.workspaceFolders || [];
    const nextMap = new Map();

    if (folders.length > 0) {
      this.workspaceName = folders.map((f) => f.name).join(" + ");
      const foundUris = await vscode.workspace.findFiles("**/*.{md,markdown}", EXCLUDE_GLOB, 1500);
      for (const uri of foundUris) {
        const abs = path.resolve(uri.fsPath);
        let matchedFolder = folders[0];
        for (const wf of folders) {
          const r = path.resolve(wf.uri.fsPath);
          if (abs === r || abs.startsWith(r + path.sep)) {
            matchedFolder = wf;
            break;
          }
        }
        const relInside = normalizePosix(path.relative(path.resolve(matchedFolder.uri.fsPath), abs));
        const relKey = folders.length > 1 ? `${matchedFolder.name}/${relInside}` : relInside;
        nextMap.set(relKey, { relPath: relKey, uri, rootName: matchedFolder.name });
      }
    } else {
      this.workspaceName = "Open Markdown Files";
    }

    // Also include any currently open unsaved/standalone markdown editors
    for (const doc of vscode.workspace.textDocuments || []) {
      if (doc && doc.languageId === "markdown" && doc.uri && doc.uri.fsPath) {
        const abs = path.resolve(doc.uri.fsPath);
        const already = [...nextMap.values()].some((e) => path.resolve(e.uri.fsPath) === abs);
        if (!already) {
          const extKey = folders.length > 0 ? `External/${path.basename(abs)}` : path.basename(abs);
          nextMap.set(extKey, { relPath: extKey, uri: doc.uri, rootName: "External" });
        }
      }
    }

    this.filesByRel = nextMap;
    const entries = [...this.filesByRel.values()].map((e) => ({ relPath: e.relPath }));
    this.groups = groupWorkspaceFiles(entries);
  }

  pickDefaultRelPath() {
    if (this.activeRelPath && this.filesByRel.has(this.activeRelPath)) {
      return this.activeRelPath;
    }
    for (const group of this.groups) {
      if (group.files.length > 0) {
        return group.files[0].relPath;
      }
    }
    return "";
  }

  async readMarkdownText(uri) {
    const targetAbs = path.resolve(uri.fsPath);
    const openDoc = (vscode.workspace.textDocuments || []).find(
      (d) => d && d.uri && d.uri.fsPath && path.resolve(d.uri.fsPath) === targetAbs
    );
    if (openDoc && typeof openDoc.getText === "function") {
      return openDoc.getText();
    }
    const bytes = await vscode.workspace.fs.readFile(uri);
    return Buffer.from(bytes).toString("utf8");
  }

  async pushState(options = {}) {
    if (!this.panel || !this.webviewReady) return;
    if (options.rescan || this.filesByRel.size === 0) {
      await this.scanWorkspaceFiles();
    }

    if (options.targetUri) {
      const resolved = this.resolveTargetRelPath(options.targetUri);
      if (resolved) {
        this.activeRelPath = resolved;
        this.groups = groupWorkspaceFiles([...this.filesByRel.values()].map((e) => ({ relPath: e.relPath })));
      }
    }

    this.activeRelPath = this.pickDefaultRelPath();
    let slicedDoc = null;
    let readError = "";

    if (this.activeRelPath && this.filesByRel.has(this.activeRelPath)) {
      const entry = this.filesByRel.get(this.activeRelPath);
      try {
        const rawText = await this.readMarkdownText(entry.uri);
        slicedDoc = sliceMarkdownDocument(rawText, entry.relPath);
      } catch (err) {
        readError = `Unable to read ${entry.relPath}: ${err && err.message ? err.message : String(err)}`;
      }
    }

    const anchor = options.anchor || this.pendingAnchor || "";
    this.pendingAnchor = "";

    await this.panel.webview.postMessage({
      type: "state",
      workspaceName: this.workspaceName,
      totalFiles: this.filesByRel.size,
      groups: this.groups,
      activeRelPath: this.activeRelPath,
      doc: slicedDoc,
      error: readError,
      theme: this.getTheme(),
      drawerPinned: this.getDrawerPinned(),
      preserveSection: Boolean(options.preserveSection),
      anchor,
    });
  }

  buildWebviewHtml(webview) {
    const nonce = createNonce();
    const mediaDir = path.join(this.context.extensionPath, "media");
    const cssRaw = escapeInlineClose(fs.readFileSync(path.join(mediaDir, "reader.css"), "utf8"), "style");
    const jsRaw = escapeInlineClose(fs.readFileSync(path.join(mediaDir, "reader.js"), "utf8"), "script");
    const theme = this.getTheme();

    return [
      "<!doctype html>",
      `<html lang="en" data-portal-theme="${theme}">`,
      "<head>",
      '  <meta charset="utf-8" />',
      '  <meta name="viewport" content="width=device-width, initial-scale=1" />',
      `  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src ${webview.cspSource} data: https:; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';" />`,
      "  <title>Markdown Section Portal</title>",
      "  <style>",
      cssRaw,
      "  </style>",
      "</head>",
      "<body>",
      '  <div id="app"></div>',
      `  <script nonce="${nonce}">`,
      jsRaw,
      "  </script>",
      "</body>",
      "</html>",
    ].join("\n");
  }

  async openPanel(options = {}) {
    const column = options.beside ? vscode.ViewColumn.Beside : vscode.ViewColumn.One;

    if (this.panel) {
      this.panel.reveal(column);
      await this.pushState({ rescan: true, targetUri: options.targetUri });
      return;
    }

    this.webviewReady = false;
    await this.scanWorkspaceFiles();
    if (options.targetUri) {
      const resolved = this.resolveTargetRelPath(options.targetUri);
      if (resolved) {
        this.activeRelPath = resolved;
        this.groups = groupWorkspaceFiles([...this.filesByRel.values()].map((e) => ({ relPath: e.relPath })));
      }
    }

    this.panel = vscode.window.createWebviewPanel(
      VIEW_TYPE,
      "Markdown Portal",
      column,
      {
        enableScripts: true,
        retainContextWhenHidden: true,
      }
    );

    this.panel.webview.html = this.buildWebviewHtml(this.panel.webview);

    const msgSub = this.panel.webview.onDidReceiveMessage(async (msg) => {
      await this.handleWebviewMessage(msg);
    });

    const changeSub = vscode.workspace.onDidChangeTextDocument((ev) => {
      if (!this.panel || !ev || !ev.document || !ev.document.uri) return;
      const activeEntry = this.filesByRel.get(this.activeRelPath);
      if (!activeEntry) return;
      if (path.resolve(ev.document.uri.fsPath) === path.resolve(activeEntry.uri.fsPath)) {
        if (this.debounceTimer) clearTimeout(this.debounceTimer);
        this.debounceTimer = setTimeout(() => {
          this.pushState({ preserveSection: true });
        }, 220);
      }
    });

    const watcher = vscode.workspace.createFileSystemWatcher("**/*.{md,markdown}");
    const refreshTree = () => {
      if (!this.panel) return;
      if (this.debounceTimer) clearTimeout(this.debounceTimer);
      this.debounceTimer = setTimeout(() => {
        this.pushState({ rescan: true, preserveSection: true });
      }, 260);
    };
    const wCreate = watcher.onDidCreate(refreshTree);
    const wDelete = watcher.onDidDelete(refreshTree);
    const wChange = watcher.onDidChange(refreshTree);

    this.disposables.push(msgSub, changeSub, watcher, wCreate, wDelete, wChange);

    this.panel.onDidDispose(() => {
      if (this.debounceTimer) clearTimeout(this.debounceTimer);
      while (this.disposables.length > 0) {
        const d = this.disposables.pop();
        if (d && typeof d.dispose === "function") d.dispose();
      }
      this.panel = null;
      this.webviewReady = false;
    });
  }

  async handleWebviewMessage(msg) {
    if (!msg || typeof msg !== "object") return;

    if (msg.type === "ready") {
      this.webviewReady = true;
      await this.pushState({ rescan: this.filesByRel.size === 0 });
      return;
    }

    if (msg.type === "selectFile" && typeof msg.relPath === "string") {
      if (this.filesByRel.has(msg.relPath)) {
        this.activeRelPath = msg.relPath;
        await this.pushState({ anchor: msg.anchor || "" });
      }
      return;
    }

    if (msg.type === "refreshRepo") {
      await this.pushState({ rescan: true, preserveSection: true });
      return;
    }

    if (msg.type === "setTheme" && typeof msg.theme === "string") {
      const chosen = VALID_THEMES.has(msg.theme) ? msg.theme : "dark-slate";
      await this.context.globalState.update(THEME_KEY, chosen);
      return;
    }

    if (msg.type === "setDrawerPinned") {
      await this.context.globalState.update(PIN_KEY, Boolean(msg.pinned));
      return;
    }

    if (msg.type === "openSourceLine") {
      const rel = msg.relPath || this.activeRelPath;
      const entry = this.filesByRel.get(rel);
      if (!entry) return;
      const doc = await vscode.workspace.openTextDocument(entry.uri);
      const editor = await vscode.window.showTextDocument(doc, {
        viewColumn: vscode.ViewColumn.One,
        preserveFocus: false,
      });
      const zeroLine = Math.max(0, Number(msg.line || 1) - 1);
      const pos = new vscode.Position(zeroLine, 0);
      editor.selection = new vscode.Selection(pos, pos);
      editor.revealRange(new vscode.Range(pos, pos), vscode.TextEditorRevealType.InCenter);
      return;
    }

    if (msg.type === "openLink" && typeof msg.href === "string") {
      const rawHref = msg.href.trim();
      if (!rawHref) return;
      if (/^https?:\/\//i.test(rawHref) && vscode.env && typeof vscode.env.openExternal === "function") {
        await vscode.env.openExternal(vscode.Uri.parse(rawHref));
        return;
      }
      if (rawHref.startsWith("#")) {
        await this.pushState({ preserveSection: false, anchor: rawHref.slice(1) });
        return;
      }
      // Resolve relative link against current active markdown file
      const curEntry = this.filesByRel.get(this.activeRelPath);
      if (!curEntry) return;
      const [relPart, hashPart] = rawHref.split("#");
      const targetFsPath = path.resolve(path.dirname(curEntry.uri.fsPath), relPart);
      for (const [candRel, candEntry] of this.filesByRel.entries()) {
        if (path.resolve(candEntry.uri.fsPath) === targetFsPath) {
          this.activeRelPath = candRel;
          await this.pushState({ anchor: hashPart || "" });
          return;
        }
      }
      if (fs.existsSync(targetFsPath)) {
        const doc = await vscode.workspace.openTextDocument(vscode.Uri.file(targetFsPath));
        await vscode.window.showTextDocument(doc, { viewColumn: vscode.ViewColumn.One });
      }
    }
  }
}

function activate(context) {
  const coordinator = new MarkdownPortalCoordinator(context);

  const openRepoCmd = vscode.commands.registerCommand("markdownPortal.openReader", async () => {
    const activeDoc = vscode.window.activeTextEditor && vscode.window.activeTextEditor.document;
    const activeMdUri = activeDoc && activeDoc.languageId === "markdown" ? activeDoc.uri : null;
    await coordinator.openPanel({ targetUri: activeMdUri, beside: Boolean(activeMdUri) });
  });

  const openFileCmd = vscode.commands.registerCommand("markdownPortal.openActiveFile", async (clickedUri) => {
    let targetUri = clickedUri && clickedUri.fsPath ? clickedUri : null;
    if (!targetUri && vscode.window.activeTextEditor && vscode.window.activeTextEditor.document) {
      targetUri = vscode.window.activeTextEditor.document.uri;
    }
    await coordinator.openPanel({ targetUri, beside: true });
  });

  context.subscriptions.push(openRepoCmd, openFileCmd);
}

function deactivate() {}

module.exports = {
  activate,
  deactivate,
};
