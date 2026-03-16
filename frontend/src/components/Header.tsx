"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { signOut, useSession } from "next-auth/react";
import ThemeToggle from "@/components/ThemeToggle";
import GlobalSearch from "@/components/GlobalSearch";
import NavDropdown from "@/components/NavDropdown";

export type NavSubItem = { href: string; label: string };
export type NavItem = {
  href: string;
  label: string;
  subItems?: NavSubItem[];
  adminOnly?: boolean;
};

export const NAV_CONFIG: NavItem[] = [
  { href: "/", label: "Home" },
  {
    href: "/screener",
    label: "Screener",
    subItems: [
      { href: "/screener", label: "Screener" },
      { href: "/maps", label: "Maps" },
      { href: "/groups", label: "Groups" },
    ],
  },
  { href: "/etf-holdings", label: "ETF Holdings" },
  { href: "/news", label: "News" },
  { href: "/sec-filings", label: "SEC Filings" },
  { href: "/calendar", label: "Calendar" },
  {
    href: "/portfolio",
    label: "Portfolio",
    subItems: [
      { href: "/portfolio", label: "Portfolio" },
      { href: "/yield-calculator", label: "Yield Calculator" },
    ],
  },
];

export default function Header() {
  const pathname = usePathname();
  const { data: session, status } = useSession();
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  const visibleLinks = NAV_CONFIG.filter(
    (link) => !link.adminOnly || session?.user?.isAdmin,
  );

  const userLabel =
    session?.user?.displayName?.trim() ||
    session?.user?.name?.trim() ||
    session?.user?.email?.split("@", 1)[0] ||
    "Account";

  const SECONDARY_PAGE_PARENTS: Record<string, string> = {
    "/maps": "/screener",
    "/groups": "/screener",
    "/yield-calculator": "/portfolio",
  };

  const isLinkActive = (href: string): boolean => {
    if (href === "/") return pathname === "/";
    if (pathname === href || pathname.startsWith(`${href}/`)) return true;
    const parent = SECONDARY_PAGE_PARENTS[pathname];
    if (parent && parent === href) return true;
    return false;
  };

  // Close dropdown when clicking outside
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (dropdownRef.current && !dropdownRef.current.contains(e.target as Node)) {
        setDropdownOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  // Close dropdown on route change
  useEffect(() => {
    setDropdownOpen(false);
  }, [pathname]);

  return (
    <header className="border-b border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900">
      <div className="flex w-full flex-col gap-2 px-6 py-3">
        {/* Row 1: Logo only */}
        <div className="shrink-0">
          <span className="text-lg font-semibold tracking-tight text-slate-900 dark:text-slate-100">
            Preferred Stock Trader
          </span>
        </div>
        {/* Row 2: Nav, search, controls */}
        <div className="flex w-full items-center gap-4">
          {/* Nav zone */}
          <nav aria-label="Primary navigation" className="flex shrink-0 items-center gap-x-5 text-sm">
          <ul className="flex items-center gap-x-5">
            {visibleLinks.map((link) => (
              <li key={link.href}>
                {link.subItems ? (
                  <NavDropdown
                    label={link.label}
                    href={link.href}
                    subItems={link.subItems}
                    isActive={isLinkActive(link.href)}
                  />
                ) : (
                  <Link
                    href={link.href}
                    className={`transition-colors ${
                      isLinkActive(link.href)
                        ? "font-semibold text-slate-950 underline underline-offset-4 dark:text-slate-50"
                        : "text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-slate-100"
                    }`}
                    aria-current={isLinkActive(link.href) ? "page" : undefined}
                  >
                    {link.label}
                  </Link>
                )}
              </li>
            ))}
          </ul>
        </nav>
        {/* Search zone */}
        <div className="flex min-w-[320px] flex-1 justify-center">
          <GlobalSearch />
        </div>
        {/* Controls zone */}
        <div className="flex shrink-0 items-center gap-2">
          <ThemeToggle />
          {status === "authenticated" ? (
            <div className="relative flex items-center text-sm" ref={dropdownRef}>
              <button
                type="button"
                onClick={() => setDropdownOpen((o) => !o)}
                className={`flex items-center gap-1.5 rounded-full border px-3 py-1 text-slate-700 transition-colors hover:border-slate-400 hover:text-slate-900 dark:text-slate-200 dark:hover:border-slate-500 dark:hover:text-slate-50 ${
                  dropdownOpen
                    ? "border-slate-400 dark:border-slate-500"
                    : "border-slate-300 dark:border-slate-700"
                }`}
                aria-expanded={dropdownOpen}
                aria-haspopup="true"
              >
                {userLabel}
                <svg
                  className={`h-3 w-3 transition-transform ${dropdownOpen ? "rotate-180" : ""}`}
                  fill="none"
                  viewBox="0 0 24 24"
                  stroke="currentColor"
                  strokeWidth={2.5}
                >
                  <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
                </svg>
              </button>
              {dropdownOpen && (
                <div className="absolute right-0 top-full z-50 mt-2 w-44 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lg dark:border-slate-700 dark:bg-slate-900">
                  {session?.user?.isAdmin && (
                    <>
                      <Link
                        href="/admin"
                        className="flex items-center gap-2 px-4 py-2.5 text-sm transition-colors hover:bg-slate-50 dark:hover:bg-slate-800 text-slate-700 dark:text-slate-300"
                        onClick={() => setDropdownOpen(false)}
                      >
                        <svg className="h-4 w-4 opacity-60" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 12c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                        </svg>
                        Admin
                      </Link>
                      <div className="border-t border-slate-100 dark:border-slate-800" />
                    </>
                  )}
                  <Link
                    href="/profile"
                    className={`flex items-center gap-2 px-4 py-2.5 text-sm transition-colors hover:bg-slate-50 dark:hover:bg-slate-800 ${
                      isLinkActive("/profile")
                        ? "font-semibold text-slate-900 dark:text-slate-100"
                        : "text-slate-700 dark:text-slate-300"
                    }`}
                    onClick={() => setDropdownOpen(false)}
                  >
                    <svg className="h-4 w-4 opacity-60" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                    </svg>
                    Profile
                  </Link>
                  <div className="border-t border-slate-100 dark:border-slate-800" />
                  <button
                    type="button"
                    onClick={() => void signOut({ callbackUrl: "/" })}
                    className="flex w-full items-center gap-2 px-4 py-2.5 text-sm text-slate-700 transition-colors hover:bg-slate-50 dark:text-slate-300 dark:hover:bg-slate-800"
                  >
                    <svg className="h-4 w-4 opacity-60" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
                    </svg>
                    Logout
                  </button>
                </div>
              )}
            </div>
          ) : (
            <div className="flex items-center gap-2 text-sm">
              <Link
                href="/login"
                className="rounded-lg border border-slate-300 px-3 py-1.5 font-medium text-slate-700 hover:border-slate-400 hover:text-slate-900 dark:border-slate-700 dark:text-slate-200 dark:hover:border-slate-500 dark:hover:text-slate-50"
              >
                Login
              </Link>
              <Link
                href="/register"
                className="rounded-lg bg-blue-600 px-3 py-1.5 font-medium text-white hover:bg-blue-500"
              >
                Register
              </Link>
            </div>
          )}
        </div>
        </div>
      </div>
    </header>
  );
}
