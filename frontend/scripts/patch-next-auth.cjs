#!/usr/bin/env node
// Patches next-auth/next/index.js to fix compatibility with Next.js 15+.
// next-auth v4's App Router handler calls `await cookies()` and `await headers()`
// from "next/headers", which hangs indefinitely in Next.js 15+ (dynamic-IO change).
// This patch replaces those calls with direct reads from the Web Request object.
//
// Patch 1 (NextAuthRouteHandler): replaces next/headers calls with Web Request parsing.
//   Cookie values are URL-decoded to prevent INVALID_CALLBACK_URL_ERROR when next-auth
//   writes a URL-encoded value into the next-auth.callback-url cookie.
//
// Patch 2 (getServerSession RSC path): replaces next/headers calls with a no-op stub.
//   getServerSession() is not used by this app in RSC mode, but we patch it to prevent
//   it from hanging if it is ever called.
const fs = require("fs");
const path = require("path");

const target = path.join(__dirname, "../node_modules/next-auth/next/index.js");

if (!fs.existsSync(target)) {
  console.log("patch-next-auth: next-auth/next/index.js not found, skipping.");
  process.exit(0);
}

let src = fs.readFileSync(target, "utf8");

// ---------------------------------------------------------------------------
// Patch 1: NextAuthRouteHandler — replace next/headers with Web Request reads
// ---------------------------------------------------------------------------

const BROKEN_1 = `  const {
    headers,
    cookies
  } = require("next/headers");
  const nextauth = (_await$context$params = await context.params) === null || _await$context$params === void 0 ? void 0 : _await$context$params.nextauth;
  const query = Object.fromEntries(req.nextUrl.searchParams);
  const body = await (0, _utils.getBody)(req);
  const internalResponse = await (0, _core.AuthHandler)({
    req: {
      body,
      query,
      cookies: Object.fromEntries((await cookies()).getAll().map(c => [c.name, c.value])),
      headers: Object.fromEntries(await headers()),
      method: req.method,`;

// Already-patched v1 (without decodeURIComponent) — detect so we can upgrade it
const FIXED_1_V1 = `  // PATCHED: read cookies/headers directly from the Web Request object instead of
  // calling await cookies()/await headers() from "next/headers", which hangs in Next.js 15+.
  const nextauth = (_await$context$params = await context.params) === null || _await$context$params === void 0 ? void 0 : _await$context$params.nextauth;
  const query = Object.fromEntries(req.nextUrl.searchParams);
  const body = await (0, _utils.getBody)(req);
  const _parsedCookies = Object.fromEntries((req.headers.get("cookie") || "").split(";").filter(Boolean).map(p => { const i = p.indexOf("="); return i > 0 ? [p.slice(0,i).trim(), p.slice(i+1).trim()] : null; }).filter(Boolean));
  const _parsedHeaders = Object.fromEntries(req.headers.entries());
  const internalResponse = await (0, _core.AuthHandler)({
    req: {
      body,
      query,
      cookies: _parsedCookies,
      headers: _parsedHeaders,
      method: req.method,`;

// PATCHED: read cookies/headers directly from the Web Request object instead of
// calling await cookies()/await headers() from "next/headers", which hangs in Next.js 15+.
// Cookie values are URL-decoded to prevent INVALID_CALLBACK_URL_ERROR.
const FIXED_1 = `  // PATCHED: read cookies/headers directly from the Web Request object instead of
  // calling await cookies()/await headers() from "next/headers", which hangs in Next.js 15+.
  // Cookie values are URL-decoded to prevent INVALID_CALLBACK_URL_ERROR.
  const nextauth = (_await$context$params = await context.params) === null || _await$context$params === void 0 ? void 0 : _await$context$params.nextauth;
  const query = Object.fromEntries(req.nextUrl.searchParams);
  const body = await (0, _utils.getBody)(req);
  const _parsedCookies = Object.fromEntries((req.headers.get("cookie") || "").split(";").filter(Boolean).map(p => { const i = p.indexOf("="); if (i <= 0) return null; const n = p.slice(0, i).trim(); let v = p.slice(i + 1).trim(); try { v = decodeURIComponent(v); } catch {} return [n, v]; }).filter(Boolean));
  const _parsedHeaders = Object.fromEntries(req.headers.entries());
  const internalResponse = await (0, _core.AuthHandler)({
    req: {
      body,
      query,
      cookies: _parsedCookies,
      headers: _parsedHeaders,
      method: req.method,`;

// ---------------------------------------------------------------------------
// Patch 2: getServerSession RSC path — replace next/headers with a stub
// ---------------------------------------------------------------------------

const BROKEN_2 = `    const {
      headers,
      cookies
    } = require("next/headers");
    req = {
      headers: Object.fromEntries(await headers()),
      cookies: Object.fromEntries((await cookies()).getAll().map(c => [c.name, c.value]))
    };`;

const FIXED_2 = `    // PATCHED: stub out next/headers for Next.js 15+ compatibility.
    // getServerSession() RSC mode is not used by this app; this prevents hangs.
    req = {
      headers: {},
      cookies: {}
    };`;

// ---------------------------------------------------------------------------
// Apply patches
// ---------------------------------------------------------------------------

let dirty = false;

// Patch 1: upgrade v1 if present, otherwise apply fresh
if (src.includes(FIXED_1)) {
  console.log("patch-next-auth: Patch 1 (NextAuthRouteHandler) already at latest version, skipping.");
} else if (src.includes(FIXED_1_V1)) {
  console.log("patch-next-auth: Upgrading Patch 1 (NextAuthRouteHandler) to add decodeURIComponent...");
  src = src.replace(FIXED_1_V1, FIXED_1);
  dirty = true;
} else if (src.includes(BROKEN_1)) {
  console.log("patch-next-auth: Applying Patch 1 (NextAuthRouteHandler)...");
  src = src.replace(BROKEN_1, FIXED_1);
  dirty = true;
} else {
  console.log("patch-next-auth: Patch 1 pattern not found — next-auth may have been updated. Skipping Patch 1.");
}

// Patch 2: getServerSession RSC path
if (src.includes(FIXED_2)) {
  console.log("patch-next-auth: Patch 2 (getServerSession) already applied, skipping.");
} else if (src.includes(BROKEN_2)) {
  console.log("patch-next-auth: Applying Patch 2 (getServerSession RSC stub)...");
  src = src.replace(BROKEN_2, FIXED_2);
  dirty = true;
} else {
  console.log("patch-next-auth: Patch 2 pattern not found — next-auth may have been updated. Skipping Patch 2.");
}

if (dirty) {
  fs.writeFileSync(target, src, "utf8");
  console.log("patch-next-auth: patched next-auth/next/index.js successfully.");
} else {
  console.log("patch-next-auth: no changes needed.");
}
