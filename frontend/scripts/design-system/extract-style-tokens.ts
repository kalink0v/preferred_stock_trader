/* eslint-disable @typescript-eslint/no-require-imports */
const fs = require("node:fs");
const path = require("node:path");

const REPO_ROOT = path.resolve(__dirname, "../../..");
const TARGET_FILES = [
  "frontend/src/app/page.tsx",
  "frontend/src/app/screener/page.tsx",
  "frontend/src/app/security/[symbol]/page.tsx",
  "frontend/src/app/news/page.tsx",
  "frontend/src/app/calendar/page.tsx",
  "frontend/src/app/portfolio/page.tsx",
  "frontend/src/app/admin/page.tsx",
  "frontend/src/app/login/page.tsx",
  "frontend/src/app/profile/page.tsx",
];

type CategoryKey = "colors" | "spacing" | "radius" | "shadows" | "fontSize" | "fontWeight";

const categories: Record<CategoryKey, Set<string>> = {
  colors: new Set<string>(),
  spacing: new Set<string>(),
  radius: new Set<string>(),
  shadows: new Set<string>(),
  fontSize: new Set<string>(),
  fontWeight: new Set<string>(),
};

function cleanToken(rawToken: string): string {
  return rawToken
    .trim()
    .replace(/^[{(,;]+/, "")
    .replace(/[)},;]+$/, "")
    .replace(/^className=/, "");
}

function stripVariantPrefix(token: string): string {
  const parts = token.split(":");
  const base = parts[parts.length - 1];
  return base.startsWith("!") ? base.slice(1) : base;
}

function isFontSize(baseToken: string): boolean {
  return /^text-(?:xs|sm|base|lg|xl|[2-9]xl|\[[^\]]+\])$/.test(baseToken);
}

function isFontWeight(baseToken: string): boolean {
  return /^font-(?:thin|extralight|light|normal|medium|semibold|bold|extrabold|black|[1-9]00|\[[^\]]+\])$/.test(
    baseToken,
  );
}

function isRadius(baseToken: string): boolean {
  return /^rounded(?:-[trblxyse]{1,2})?(?:-[\w.[\]/%-]+)?$/.test(baseToken);
}

function isShadow(baseToken: string): boolean {
  return /^shadow(?:-[\w.[\]/%-]+)?$/.test(baseToken);
}

function isSpacing(baseToken: string): boolean {
  return /^(?:p|m)(?:[trblxyse])?-[\w.[\]/%-]+$/.test(baseToken)
    || /^(?:gap|space-[xy]|inset(?:-[xy])?|top|right|bottom|left)-[\w.[\]/%-]+$/.test(baseToken);
}

function isColor(baseToken: string): boolean {
  if (/^bg-gradient-/.test(baseToken)) {
    return false;
  }

  if (/^text-(?:left|right|center|justify|start|end)$/.test(baseToken)) {
    return false;
  }

  if (/^border-(?:\d+|[trblxyse](?:-\d+)?)$/.test(baseToken)) {
    return false;
  }

  if (/^border-(?:collapse|separate|solid|dashed|dotted|double|hidden|none)$/.test(baseToken)) {
    return false;
  }

  if (/^ring-\d+$/.test(baseToken)) {
    return false;
  }

  if (/^outline-none$/.test(baseToken)) {
    return false;
  }

  if (/^decoration-(?:none|solid|double|dotted|dashed|wavy)$/.test(baseToken)) {
    return false;
  }

  return /^(?:bg|text|border|ring|outline|placeholder|caret|accent|fill|stroke|from|via|to|decoration)-[\w.[\]/%-]+$/.test(baseToken);
}

function classifyToken(token: string): CategoryKey | null {
  if (!token || token.length > 140) {
    return null;
  }

  const baseToken = stripVariantPrefix(token);

  if (isFontSize(baseToken)) {
    return "fontSize";
  }
  if (isFontWeight(baseToken)) {
    return "fontWeight";
  }
  if (isRadius(baseToken)) {
    return "radius";
  }
  if (isShadow(baseToken)) {
    return "shadows";
  }
  if (isSpacing(baseToken)) {
    return "spacing";
  }
  if (isColor(baseToken)) {
    return "colors";
  }

  return null;
}

function extractTokensFromContent(content: string): string[] {
  const stringLiteralRegex = /(["'`])((?:\\.|(?!\1)[\s\S])*)\1/g;
  const matches: string[] = [];
  let match: RegExpExecArray | null;

  while ((match = stringLiteralRegex.exec(content)) !== null) {
    const literal = match[2];
    if (!literal || !literal.includes("-")) {
      continue;
    }
    matches.push(literal);
  }

  const rawTokens: string[] = [];
  for (const literal of matches) {
    const deInterpolated = literal.replace(/\$\{[^}]*\}/g, " ");
    const chunks = deInterpolated.split(/\s+/);
    for (const chunk of chunks) {
      const cleaned = cleanToken(chunk);
      if (!cleaned) {
        continue;
      }
      if (!/^[!a-zA-Z0-9:_./\-[\]%]+$/.test(cleaned)) {
        continue;
      }
      rawTokens.push(cleaned);
    }
  }

  return rawTokens;
}

for (const relativePath of TARGET_FILES) {
  const absolutePath = path.resolve(REPO_ROOT, relativePath);
  if (!fs.existsSync(absolutePath)) {
    throw new Error(`Target file not found: ${relativePath}`);
  }

  const fileContent = fs.readFileSync(absolutePath, "utf8");
  const tokens = extractTokensFromContent(fileContent);

  for (const token of tokens) {
    const category = classifyToken(token);
    if (category) {
      categories[category].add(token);
    }
  }
}

const result = {
  targetFiles: [...TARGET_FILES],
  categories: {
    colors: [...categories.colors].sort(),
    spacing: [...categories.spacing].sort(),
    radius: [...categories.radius].sort(),
    shadows: [...categories.shadows].sort(),
    fontSize: [...categories.fontSize].sort(),
    fontWeight: [...categories.fontWeight].sort(),
  },
};

console.log(JSON.stringify(result, null, 2));
