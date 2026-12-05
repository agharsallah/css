// Fails the build when web/src styles with literals instead of ui-design-token tokens:
//   colours   hex (#00327d), rgb()/rgba()/hsl()/hsla()/oklch(), named colours (white, black, red, ...)
//   spacing   a non-zero length (px, rem, em) in margin, padding, gap, inset, top/right/bottom/left
// in .css files and in style strings of .ts files. Media queries may use em (custom properties cannot go there).
// Usage: node scripts/check-tokens.mjs [dir]   (default: src)

import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("..", import.meta.url));  // pathname would give /C:/... on Windows
const dir = join(root, process.argv[2] ?? "src");

const COLOR_FN = /\b(?:rgba?|hsla?|oklch|oklab|lab|lch|hwb)\s*\(/i;
const HEX = /#[0-9a-f]{3,8}\b/i;
const NAMED = /:\s*[^;]*\b(?:white|black|red|green|blue|gray|grey|orange|yellow|purple|pink|navy|teal)\b/i;
const SPACING_PROP = /^\s*(?:margin|padding|gap|row-gap|column-gap|inset|top|right|bottom|left|scroll-padding|scroll-margin)(?:-[a-z-]+)?\s*:/i;
const LENGTH = /(?<![\w.-])(?:\d*\.\d+|[1-9]\d*)(?:px|rem|em)\b/;
const TS_STYLE = /(?:style\.(?:setProperty\(|cssText|[a-z]+\s*=)|\.style\b)/i;

function files(d) {
  return readdirSync(d).flatMap((name) => {
    const p = join(d, name);
    if (statSync(p).isDirectory()) return files(p);
    return /\.(css|ts)$/.test(name) ? [p] : [];
  });
}

const problems = [];
for (const file of files(dir)) {
  const css = file.endsWith(".css");
  const lines = readFileSync(file, "utf-8").split("\n");
  let inComment = false;
  lines.forEach((raw, i) => {
    let line = raw;
    if (css) {
      // strip /* comments */ (also across lines)
      if (inComment) {
        const end = line.indexOf("*/");
        if (end < 0) return;
        line = line.slice(end + 2);
        inComment = false;
      }
      line = line.replace(/\/\*.*?\*\//g, "");
      const start = line.indexOf("/*");
      if (start >= 0) {
        line = line.slice(0, start);
        inComment = true;
      }
      if (/^\s*@media/.test(line)) return;
    } else if (!TS_STYLE.test(line)) {
      return;  // in TypeScript only style assignments are checked
    }
    const where = `${relative(root, file)}:${i + 1}`;
    const values = line.replace(/--[\w-]+/g, "--x");  // token names ("--css-color-surface-tint-blue") are fine
    if (COLOR_FN.test(values) || HEX.test(values) || (css && NAMED.test(values))) {
      problems.push(`${where}  colour literal: ${raw.trim()}`);
    }
    if ((css ? SPACING_PROP.test(line) : true) && LENGTH.test(line) && (css || /margin|padding|gap|inset/i.test(line))) {
      problems.push(`${where}  spacing literal: ${raw.trim()}`);
    }
  });
}

if (problems.length) {
  console.error(`Use the ui-design-token custom properties instead of literals (${problems.length}):`);
  for (const p of problems) console.error(`  ${p}`);
  process.exit(1);
}
console.log(`tokens ok: no colour or spacing literals in ${relative(root, dir) || "."}`);
