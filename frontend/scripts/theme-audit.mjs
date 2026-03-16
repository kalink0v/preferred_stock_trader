import { readFileSync, readdirSync, statSync } from "fs";
import { join, relative, resolve } from "path";

const EXCLUDE_DIRS = new Set([".next", "node_modules", ".venv"]);
const EXCLUDE_FILES = new Set(["design-tokens.css"]);

const HEX_RE = /#[0-9a-fA-F]{3,8}\b/g;
const DARK_RE = /\bdark:[a-z]/g;
const BARE_PALETTE_RE = /\b(bg|text|border)-(slate|gray)-(100|200|300|400|500|600|700|800|900|950)\b/g;

const CWD = process.cwd();
const FRONTEND_ROOT = CWD.endsWith("frontend") ? CWD : resolve(CWD, "frontend");
const SRC_ROOT = resolve(FRONTEND_ROOT, "src");

function walk(dir, results = []) {
  for (const entry of readdirSync(dir)) {
    if (EXCLUDE_DIRS.has(entry)) continue;
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) {
      walk(full, results);
      continue;
    }
    if (/\.(tsx|ts|css)$/.test(entry) && !EXCLUDE_FILES.has(entry)) {
      results.push(full);
    }
  }
  return results;
}

const argFile = process.argv.find((arg) => arg.startsWith("--file="))?.slice(7);
const files = argFile ? [resolve(CWD, argFile)] : walk(SRC_ROOT);

let totalIssues = 0;
for (const file of files) {
  const lines = readFileSync(file, "utf8").split("\n");
  const issues = { hex: [], dark: [], palette: [] };

  lines.forEach((line, i) => {
    const lineNumber = i + 1;
    if ([...line.matchAll(HEX_RE)].length) {
      issues.hex.push(`  L${lineNumber}: ${line.trim()}`);
    }
    if ([...line.matchAll(DARK_RE)].length) {
      issues.dark.push(`  L${lineNumber}: ${line.trim()}`);
    }
    if ([...line.matchAll(BARE_PALETTE_RE)].length && !line.includes("var(--ds-")) {
      issues.palette.push(`  L${lineNumber}: ${line.trim()}`);
    }
  });

  const count = issues.hex.length + issues.dark.length + issues.palette.length;
  if (count === 0) continue;

  totalIssues += count;
  console.log(`\n=== ${relative(CWD, file)} (${count} issues) ===`);
  if (issues.hex.length) {
    console.log("  [HEX COLORS]");
    issues.hex.forEach((line) => console.log(line));
  }
  if (issues.dark.length) {
    console.log("  [DARK: PREFIXES]");
    issues.dark.forEach((line) => console.log(line));
  }
  if (issues.palette.length) {
    console.log("  [BARE PALETTE]");
    issues.palette.forEach((line) => console.log(line));
  }
}

console.log(`\nTotal issues found: ${totalIssues}`);
