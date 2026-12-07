import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { buildSync } from "esbuild";

const uiDir = path.dirname(fileURLToPath(import.meta.url));
const templatePath = path.join(uiDir, "src", "template.html");
const cssPath = path.join(uiDir, "src", "dashboard.css");
const entryTsPath = path.join(uiDir, "src", "dashboard.ts");
const distDir = path.join(uiDir, "dist");
const outPath = path.join(distDir, "dashboard.html");

const res = buildSync({
  entryPoints: [entryTsPath],
  bundle: true,
  format: "iife",
  minify: true,
  target: ["es2022"],
  write: false,
});

const bundledJs = res.outputFiles[0].text;
const css = fs.readFileSync(cssPath, "utf8");
const template = fs.readFileSync(templatePath, "utf8");

const finalHtml = template
  .replace("/*__INLINE_CSS__*/", () => css)
  .replace("/*__INLINE_JS__*/", () => bundledJs);

fs.mkdirSync(distDir, { recursive: true });
fs.writeFileSync(outPath, finalHtml, "utf8");
console.log(`Built self-contained MCP App HTML: ${outPath} (${Buffer.byteLength(finalHtml, "utf8")} bytes)`);
