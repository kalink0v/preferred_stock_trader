import type { NextRequest } from "next/server";
import { NextResponse } from "next/server";
import { getToken } from "next-auth/jwt";

const AUTH_REQUIRED_PATHS = [
  "/screener",
  "/security",
  "/stock",
  "/maps",
  "/groups",
  "/news",
  "/sec-filings",
  "/calendar",
  "/etf-holdings",
  "/portfolio",
  "/watchlist",
  "/yield-calculator",
];

export async function middleware(request: NextRequest) {
  const { pathname, search } = request.nextUrl;

  const token = await getToken({
    req: request,
    secret: process.env.NEXTAUTH_SECRET,
  });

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
    "/screener",
    "/security/:path*",
    "/stock/:path*",
    "/maps",
    "/groups",
    "/news",
    "/sec-filings",
    "/calendar",
    "/etf-holdings",
    "/portfolio",
    "/watchlist",
    "/yield-calculator",
  ],
};
