"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { signOut, useSession } from "next-auth/react";
import GlobalSearch from "@/components/GlobalSearch";
import NavDropdown from "@/components/NavDropdown";
import MobileMenu from "@/components/MobileMenu";
import { useSubscription } from "@/hooks/useSubscription";

type Theme = "light" | "dark";

function applyTheme(theme: Theme): void {
  document.documentElement.classList.toggle("dark", theme === "dark");
  localStorage.setItem("theme", theme);
}

function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(() => {
    if (typeof window === "undefined") return "dark";
    const stored = localStorage.getItem("theme");
    return stored === "light" ? "light" : "dark";
  });

  const toggle = () => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    applyTheme(next);
    setTheme(next);
  };

  return [theme, toggle];
}

export type NavSubItem = { href: string; label: string };
export type NavItem = {
  href: string;
  label: string;
  subItems?: NavSubItem[];
  adminOnly?: boolean;
  requiredTier?: "pro";
  hideForPro?: boolean;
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
  { href: "/etf-holdings", label: "ETF Holdings", requiredTier: "pro" },
  { href: "/news", label: "News", requiredTier: "pro" },
  { href: "/sec-filings", label: "SEC Filings", requiredTier: "pro" },
  { href: "/stocksorters", label: "Stocksorters", requiredTier: "pro" },
  { href: "/calendar", label: "Calendars" },
  {
    href: "/portfolio",
    label: "Portfolio",
    requiredTier: "pro",
    subItems: [
      { href: "/portfolio", label: "Portfolio" },
      { href: "/watchlist", label: "Watchlist" },
      { href: "/yield-calculator", label: "Yield Calculator" },
    ],
  },
  { href: "/pricing", label: "Pricing", hideForPro: true },
];

function LockIconSmall() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 16 16"
      fill="currentColor"
      className="h-3 w-3 shrink-0"
      aria-hidden="true"
    >
      <path
        fillRule="evenodd"
        d="M8 1a3.5 3.5 0 00-3.5 3.5V6H4a2 2 0 00-2 2v4.5A2 2 0 004 14.5h8a2 2 0 002-2V8a2 2 0 00-2-2h-.5V4.5A3.5 3.5 0 008 1zm2.5 5V4.5a2.5 2.5 0 00-5 0V6h5z"
        clipRule="evenodd"
      />
    </svg>
  );
}

export default function Header() {
  const pathname = usePathname();
  const { data: session, status } = useSession();
  const { isPro, isAuthenticated } = useSubscription();
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const [theme, toggleTheme] = useTheme();

  const visibleLinks = NAV_CONFIG.filter(
    (link) =>
      (!link.adminOnly || session?.user?.isAdmin) &&
      (!link.hideForPro || !isPro),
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
    "/watchlist": "/portfolio",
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

  // Body scroll lock while mobile menu is open
  useEffect(() => {
    if (mobileMenuOpen) {
      document.body.style.overflow = "hidden";
    } else {
      document.body.style.overflow = "";
    }
    return () => {
      document.body.style.overflow = "";
    };
  }, [mobileMenuOpen]);

  return (
    <>
      <header className="border-b border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)]">
        <div className="flex w-full items-center justify-between gap-4 px-4 py-3 lg:px-6">
          {/* Logo — always visible */}
          <div className="shrink-0">
            <span className="text-lg font-semibold tracking-tight text-[var(--ds-text-primary)]">
              Preferred Stock Trader
            </span>
          </div>

          {/* Desktop nav + search — hidden below lg */}
          <div className="hidden lg:flex lg:flex-1 lg:items-center lg:gap-4">
            {/* Nav zone */}
            <nav aria-label="Primary navigation" className="flex shrink-0 items-center gap-x-5 text-sm">
              <ul className="flex items-center gap-x-5">
                {visibleLinks.map((link) => {
                  const isLocked = isAuthenticated && !isPro && link.requiredTier === "pro";
                  return (
                  <li key={link.href}>
                    {isLocked ? (
                      <span
                        className="group relative flex cursor-not-allowed items-center gap-1 opacity-50"
                        title="Pro feature — Upgrade to unlock"
                      >
                        <LockIconSmall />
                        <span className="text-[var(--ds-text-secondary)]">{link.label}</span>
                        <span className="pointer-events-none absolute left-1/2 top-full z-50 mt-1 hidden -translate-x-1/2 whitespace-nowrap rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] px-3 py-1.5 text-xs text-[var(--ds-text-secondary)] shadow-lg group-hover:block">
                          Pro feature —{" "}
                          <a href="/pricing" className="text-blue-400 hover:underline" onClick={(e) => e.stopPropagation()}>
                            View pricing
                          </a>
                        </span>
                      </span>
                    ) : link.subItems ? (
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
                            ? "font-semibold text-[var(--ds-text-primary)] underline underline-offset-4"
                            : "text-[var(--ds-text-secondary)] hover:text-[var(--ds-text-primary)]"
                        }`}
                        aria-current={isLinkActive(link.href) ? "page" : undefined}
                      >
                        {link.label}
                      </Link>
                    )}
                  </li>
                  );
                })}
              </ul>
            </nav>
            {/* Search zone */}
            <div className="flex min-w-[320px] flex-1 justify-center">
              <GlobalSearch />
            </div>
          </div>

          {/* Controls zone */}
          <div className="flex shrink-0 items-center gap-2">
            {/* Auth buttons hidden on mobile — available in hamburger menu */}
            <div className="hidden lg:flex lg:items-center lg:gap-2">
              {status === "authenticated" ? (
                <div className="relative flex items-center text-sm" ref={dropdownRef}>
                  <button
                    type="button"
                    onClick={() => setDropdownOpen((o) => !o)}
                    className={`flex items-center gap-1.5 rounded-full border px-3 py-1 text-[var(--ds-text-secondary)] transition-colors hover:border-[var(--ds-border-strong)] hover:text-[var(--ds-text-primary)] ${
                      dropdownOpen
                        ? "border-[var(--ds-border-strong)]"
                        : "border-[var(--ds-border-default)]"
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
                    <div className="absolute right-0 top-full z-50 mt-2 w-44 overflow-hidden rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] shadow-lg">
                      {session?.user?.isAdmin && (
                        <>
                          <Link
                            href="/admin"
                            className="flex items-center gap-2 px-4 py-2.5 text-sm text-[var(--ds-text-secondary)] transition-colors hover:bg-[var(--ds-bg-card-elevated)]"
                            onClick={() => setDropdownOpen(false)}
                          >
                            <svg className="h-4 w-4 opacity-60" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                              <path strokeLinecap="round" strokeLinejoin="round" d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 12c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                            </svg>
                            Admin
                          </Link>
                          <div className="border-t border-[var(--ds-border-muted)]" />
                        </>
                      )}
                      <Link
                        href="/profile"
                        className={`flex items-center gap-2 px-4 py-2.5 text-sm transition-colors hover:bg-[var(--ds-bg-card-elevated)] ${
                          isLinkActive("/profile")
                            ? "font-semibold text-[var(--ds-text-primary)]"
                            : "text-[var(--ds-text-secondary)]"
                        }`}
                        onClick={() => setDropdownOpen(false)}
                      >
                        <svg className="h-4 w-4 opacity-60" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                          <path strokeLinecap="round" strokeLinejoin="round" d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                        </svg>
                        Profile
                      </Link>
                      <div className="border-t border-[var(--ds-border-muted)]" />
                      <button
                        type="button"
                        onClick={toggleTheme}
                        className="flex w-full items-center gap-2 px-4 py-2.5 text-sm text-[var(--ds-text-secondary)] transition-colors hover:bg-[var(--ds-bg-card-elevated)]"
                      >
                        {theme === "dark" ? (
                          <svg className="h-4 w-4 opacity-60" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                            <path strokeLinecap="round" strokeLinejoin="round" d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364-6.364l-.707.707M6.343 17.657l-.707.707M17.657 17.657l-.707-.707M6.343 6.343l-.707-.707M12 7a5 5 0 100 10A5 5 0 0012 7z" />
                          </svg>
                        ) : (
                          <svg className="h-4 w-4 opacity-60" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                            <path strokeLinecap="round" strokeLinejoin="round" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z" />
                          </svg>
                        )}
                        {theme === "dark" ? "Light Mode" : "Dark Mode"}
                      </button>
                      <div className="border-t border-[var(--ds-border-muted)]" />
                      <button
                        type="button"
                        onClick={() => void signOut({ callbackUrl: "/" })}
                        className="flex w-full items-center gap-2 px-4 py-2.5 text-sm text-[var(--ds-text-secondary)] transition-colors hover:bg-[var(--ds-bg-card-elevated)]"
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
                    className="rounded-lg border border-[var(--ds-border-default)] px-3 py-1.5 font-medium text-[var(--ds-text-secondary)] hover:border-[var(--ds-border-strong)] hover:text-[var(--ds-text-primary)]"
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

            {/* Hamburger — only on mobile/tablet */}
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="flex items-center justify-center rounded-lg p-2 min-w-[44px] min-h-[44px] text-[var(--ds-text-secondary)] hover:text-[var(--ds-text-primary)] hover:bg-[var(--ds-bg-card-elevated)] lg:hidden"
              aria-label="Open navigation menu"
              aria-expanded={mobileMenuOpen}
            >
              <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
              </svg>
            </button>
          </div>
        </div>
      </header>

      {mobileMenuOpen && (
        <MobileMenu isOpen={mobileMenuOpen} onClose={() => setMobileMenuOpen(false)} />
      )}
    </>
  );
}
