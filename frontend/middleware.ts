import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import { getToken } from "next-auth/jwt";

const AUTH_REQUIRED_PATHS = [
  "/stock",
  "/news",
  "/sec-filings",
  "/etf-holdings",
  "/portfolio",
  "/watchlist",
  "/yield-calculator",
  "/stocksorters",
];

export async function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  const token = await getToken({
    req: request,
    secret: process.env.NEXTAUTH_SECRET,
  });

  // Public shareable detail pages — bypass auth check
  if (/^\/news\/\d+/.test(pathname) || /^\/sec\/\d+/.test(pathname)) {
    return NextResponse.next();
  }

  if (pathname.startsWith("/admin")) {
    if (!token) {
      const loginUrl = new URL("/login", request.url);
      loginUrl.searchParams.set("callbackUrl", `${pathname}${search}`);
      return NextResponse.redirect(loginUrl);
    }
    if (!token.isAdmin) {
      return NextResponse.redirect(new URL("/", request.url));
    }
    return NextResponse.next();
  }

  const requiresAuth = AUTH_REQUIRED_PATHS.some(
    (p) => pathname === p || pathname.startsWith(`${p}/`),
  );

  if (requiresAuth && !token) {
    const loginUrl = new URL("/login", request.url);
    loginUrl.searchParams.set("callbackUrl", `${pathname}${search}`);
    return NextResponse.redirect(loginUrl);
  }

  return NextResponse.next();
}

export const config = {
  matcher: [
    "/admin/:path*",
    "/stock/:path*",
    "/news",
    "/news/:path*",
    "/sec-filings",
    "/sec/:path*",
    "/calendar",
    "/etf-holdings",
    "/portfolio",
    "/watchlist",
    "/yield-calculator",
    "/stocksorters",
    "/stocksorters/:path*",
  ],
};
