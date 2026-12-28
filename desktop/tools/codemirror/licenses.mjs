// Every package bundled into src/vendor/codemirror.js, with its version and licence text.
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { join } from "node:path";
const lock = JSON.parse(readFileSync("package-lock.json", "utf8"));
const names = Object.keys(lock.packages)
  .filter(p => /^node_modules\/(codemirror|@codemirror\/|@lezer\/|style-mod|w3c-keyname|crelt|@marijn\/)/.test(p))
  .sort();
let out = "Bubs Desktop's code editor (src/vendor/codemirror.js) is built from these packages.\n";
const seen = new Set();
for (const p of names) {
  const meta = lock.packages[p];
  const name = p.replace(/^node_modules\//, "");
  if (name.includes("node_modules/")) continue;
  out += `\n${"=".repeat(72)}\n${name} ${meta.version} (${meta.license})\n${"=".repeat(72)}\n`;
  const dir = p;
  const lic = existsSync(dir) ? readdirSync(dir).find(f => /^licen[cs]e/i.test(f)) : null;
  const text = lic ? readFileSync(join(dir, lic), "utf8").trim() : "";
  if (!lic) throw new Error(`no licence file in ${name}`);
  if (meta.license !== "MIT") throw new Error(`${name} is ${meta.license}, not MIT: check before bundling`);
  out += (seen.has(text) ? "(Same MIT licence text as above, copyright as named in the package.)\n" + text.split("\n").find(l => /copyright/i.test(l)) : text) + "\n";
  seen.add(text);
}
process.stdout.write(out);
