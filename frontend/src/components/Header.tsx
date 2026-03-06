"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import ThemeToggle from "@/components/ThemeToggle";

const navigationLinks = [
  { href: "/", label: "Home" },
  { href: "/screener", label: "Screener" },
  { href: "/etf-holdings", label: "ETF Holdings" },
  { href: "/news", label: "News" },
  { href: "/sec-filings", label: "SEC Filings" },
  { href: "/calendar", label: "Calendar" },
  { href: "/maps", label: "Maps" },
  { href: "/groups", label: "Groups" },
  { href: "/yield-calculator", label: "Yield Calculator" },
  { href: "/portfolio", label: "Portfolio" },
  { href: "/admin", label: "Admin" },
];

export default function Header() {
  const pathname = usePathname();

  const isLinkActive = (href: string): boolean => {
    if (href === "/") {
      return pathname === "/";
    }

    return pathname === href || pathname.startsWith(`${href}/`);
  };

  return (
    <header className="border-b border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900">
      <div className="mx-auto flex w-full max-w-7xl items-center justify-between gap-6 px-6 py-4">
        <span className="text-lg font-semibold tracking-tight text-slate-900 dark:text-slate-100">
          Preferred Stock Trader
        </span>
        <div className="flex items-center gap-4">
          <nav aria-label="Primary navigation" className="flex items-center">
            <ul className="flex flex-wrap items-center justify-end gap-x-5 gap-y-2 text-sm text-slate-700 dark:text-slate-300">
              {navigationLinks.map((link) => (
                <li key={link.href}>
                  <Link
                    href={link.href}
                    className={`transition-colors hover:text-slate-900 dark:hover:text-slate-100 ${
                      isLinkActive(link.href)
                        ? "font-semibold text-slate-950 dark:text-slate-50"
                        : ""
                    }`}
                    aria-current={isLinkActive(link.href) ? "page" : undefined}
                  >
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>
          <ThemeToggle />
        </div>
      </div>
    </header>
  );
}
