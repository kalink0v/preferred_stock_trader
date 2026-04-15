"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { signOut, useSession } from "next-auth/react";
import ThemeToggle from "@/components/ThemeToggle";
import GlobalSearch from "@/components/GlobalSearch";
import { NAV_CONFIG } from "@/components/Header";
import { useSubscription } from "@/hooks/useSubscription";

interface MobileMenuProps {
  isOpen: boolean;
  onClose: () => void;
}

export default function MobileMenu({ isOpen, onClose }: MobileMenuProps) {
  const pathname = usePathname();
  const { data: session, status } = useSession();
  const { isPro } = useSubscription();

  // Store the pathname at mount time so we can detect actual navigation
  const openedAtPathname = useRef(pathname);
  // Keep a stable ref to onClose so effects don't re-run when the parent re-renders
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  });

  const userLabel =
    session?.user?.displayName?.trim() ||
    session?.user?.name?.trim() ||
    session?.user?.email?.split("@", 1)[0] ||
    "Account";

  // Close when the user navigates to a different route (not on initial mount)
  useEffect(() => {
    if (pathname !== openedAtPathname.current) {
      onCloseRef.current();
    }
  }, [pathname]);

  // Close on Escape key
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onCloseRef.current();
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [isOpen]);

  if (!isOpen) return null;

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 z-40 bg-black/40"
        aria-hidden="true"
        onClick={onClose}
      />

      {/* Slide-in panel */}
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Navigation menu"
        className="fixed inset-y-0 left-0 z-50 flex w-72 max-w-[85vw] flex-col overflow-y-auto border-r border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)]"
      >
        {/* Header row */}
        <div className="flex items-center justify-between border-b border-[var(--ds-border-muted)] px-4 py-3">
          <span className="text-base font-semibold tracking-tight text-[var(--ds-text-primary)]">
            Preferred Stock Trader
          </span>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="flex min-h-[44px] min-w-[44px] items-center justify-center rounded-lg text-[var(--ds-text-secondary)] hover:bg-[var(--ds-bg-card-elevated)] hover:text-[var(--ds-text-primary)]"
          >
            <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Nav links */}
        <nav className="flex flex-col px-2 py-2">
          {NAV_CONFIG.filter((item) => !item.hideForPro || !isPro).map((item) => {
            if (item.subItems) {
              return (
                <div key={item.href} className="mb-1">
                  <span className="block px-3 py-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--ds-text-tertiary)]">
                    {item.label}
                  </span>
                  {item.subItems.map((sub) => (
                    <Link
                      key={sub.href}
                      href={sub.href}
                      onClick={onClose}
                      className="flex items-center py-3 pl-6 pr-3 text-sm text-[var(--ds-text-secondary)] hover:bg-[var(--ds-bg-card-elevated)] hover:text-[var(--ds-text-primary)] rounded-lg"
                    >
                      {sub.label}
                    </Link>
                  ))}
                </div>
              );
            }
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={onClose}
                className="flex items-center rounded-lg px-3 py-3 text-sm text-[var(--ds-text-secondary)] hover:bg-[var(--ds-bg-card-elevated)] hover:text-[var(--ds-text-primary)]"
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        {/* Divider */}
        <div className="border-t border-[var(--ds-border-muted)]" />

        {/* Search */}
        <div className="w-full px-4 py-3">
          <GlobalSearch />
        </div>

        {/* Divider */}
        <div className="border-t border-[var(--ds-border-muted)]" />

        {/* Theme toggle */}
        <div className="flex items-center justify-between px-4 py-3">
          <span className="text-sm text-[var(--ds-text-secondary)]">Theme</span>
          <ThemeToggle />
        </div>

        {/* Utility links */}
        <div className="px-4 py-3">
          <Link
            href="/contact"
            onClick={onClose}
            className="flex min-h-[44px] items-center rounded-lg px-3 text-sm text-[var(--ds-text-secondary)] hover:bg-[var(--ds-bg-card-elevated)] hover:text-[var(--ds-text-primary)]"
          >
            Contact Us
          </Link>
        </div>

        {/* Divider */}
        <div className="border-t border-[var(--ds-border-muted)]" />

        {/* Auth controls */}
        <div className="px-4 py-3">
          {status === "authenticated" ? (
            <div className="flex flex-col gap-1">
              <span className="px-1 py-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--ds-text-tertiary)]">
                {userLabel}
              </span>
              <Link
                href="/profile"
                onClick={onClose}
                className="flex min-h-[44px] items-center rounded-lg px-3 text-sm text-[var(--ds-text-secondary)] hover:bg-[var(--ds-bg-card-elevated)] hover:text-[var(--ds-text-primary)]"
              >
                Profile
              </Link>
              {session?.user?.isAdmin && (
                <Link
                  href="/admin"
                  onClick={onClose}
                  className="flex min-h-[44px] items-center rounded-lg px-3 text-sm text-[var(--ds-text-secondary)] hover:bg-[var(--ds-bg-card-elevated)] hover:text-[var(--ds-text-primary)]"
                >
                  Admin
                </Link>
              )}
              <button
                type="button"
                onClick={() => void signOut({ callbackUrl: "/" })}
                className="flex min-h-[44px] items-center rounded-lg px-3 text-sm text-[var(--ds-text-secondary)] hover:bg-[var(--ds-bg-card-elevated)] hover:text-[var(--ds-text-primary)]"
              >
                Logout
              </button>
            </div>
          ) : (
            <div className="flex flex-col gap-2">
              <Link
                href="/login"
                onClick={onClose}
                className="flex min-h-[44px] items-center justify-center rounded-lg border border-[var(--ds-border-default)] text-sm font-medium text-[var(--ds-text-secondary)] hover:border-[var(--ds-border-strong)] hover:text-[var(--ds-text-primary)]"
              >
                Login
              </Link>
              <Link
                href="/register"
                onClick={onClose}
                className="flex min-h-[44px] items-center justify-center rounded-lg bg-blue-600 text-sm font-medium text-white hover:bg-blue-500"
              >
                Register
              </Link>
            </div>
          )}
        </div>
      </div>
    </>
  );
}
