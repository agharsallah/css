// Every examples/*.json must pass the validator the UI uses (Node runs the .ts directly: type stripping).
// Usage: node scripts/check-examples.mjs [file.json ...]   (default: ../examples/*.json)
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { validateVisual } from "../src/validate.ts";

const dir = fileURLToPath(new URL("../../examples/", import.meta.url));
const files = process.argv.length > 2
  ? process.argv.slice(2)
  : readdirSync(dir).filter((f) => f.endsWith(".json")).map((f) => join(dir, f));

let bad = 0;
for (const f of files) {
  const r = validateVisual(JSON.parse(readFileSync(f, "utf-8")));
  if (r.ok) console.log(`ok   ${f}`);
  else {
    bad += 1;
    console.log(`FAIL ${f}\n  ${r.errors.join("\n  ")}`);
  }
}
process.exit(bad ? 1 : 0);
