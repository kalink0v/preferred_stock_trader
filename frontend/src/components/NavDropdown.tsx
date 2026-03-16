"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";

export type NavSubItem = { href: string; label: string };

export interface NavDropdownProps {
  label: string;
  href: string;
  subItems: NavSubItem[];
  isActive: boolean;
}

export default function NavDropdown({ label, href, subItems, isActive }: NavDropdownProps) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const pathname = usePathname();

  // Close on click outside
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  // Close on Escape
  useEffect(() => {
    function handleEscape(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("keydown", handleEscape);
    return () => document.removeEventListener("keydown", handleEscape);
  }, []);

  // Close on route change
  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  return (
    <div ref={containerRef} className="relative flex items-center">
      <Link
        href={href}
        className={`transition-colors ${
          isActive
            ? "font-semibold text-[var(--ds-text-primary)] underline underline-offset-4"
            : "text-[var(--ds-text-secondary)] hover:text-[var(--ds-text-primary)]"
        }`}
        aria-current={isActive ? "page" : undefined}
      >
        {label}
      </Link>
      <button
        type="button"
        onClick={(e) => {
          e.preventDefault();
          setOpen((o) => !o);
        }}
        className="ml-0.5 flex min-h-[24px] min-w-[24px] items-center justify-center rounded p-0.5 text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)]"
        aria-expanded={open}
        aria-haspopup="true"
        aria-label={`${label} menu`}
      >
        <svg
          className={`h-3 w-3 transition-transform ${open ? "rotate-180" : ""}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2.5}
        >
          <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
        </svg>
      </button>
      {open && (
        <div
          className="absolute left-0 top-full z-50 mt-1 min-w-[10rem] overflow-hidden rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] shadow-lg"
          role="menu"
        >
          {subItems.map((sub) => {
            const subActive = pathname === sub.href || pathname.startsWith(`${sub.href}/`);
            return (
              <Link
                key={sub.href}
                href={sub.href}
                role="menuitem"
                className={`flex items-center gap-2 px-4 py-2.5 text-sm transition-colors hover:bg-[var(--ds-bg-card-elevated)] ${
                  subActive
                    ? "font-semibold text-[var(--ds-text-primary)]"
                    : "text-[var(--ds-text-secondary)]"
                }`}
              >
                {sub.label}
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}
