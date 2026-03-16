"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

type Tip = { icon: string; text: string; href: string };

const TIPS: Tip[] = [
  {
    icon: "⚡",
    text: "Explore the Screener — filter 700+ securities by yield, price, and more.",
    href: "/screener",
  },
  {
    icon: "🔍",
    text: "Search any ticker in the header to jump to its detail page.",
    href: "/screener",
  },
  {
    icon: "📂",
    text: "Track your positions and compute XIRR in Portfolio.",
    href: "/portfolio",
  },
];

export default function WelcomeBanner() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const pending = localStorage.getItem("pst_welcome_pending");
    if (pending) {
      localStorage.removeItem("pst_welcome_pending");
      setVisible(true);
    }
  }, []);

  if (!visible) return null;

  return (
    <div
      role="status"
      aria-live="polite"
      className="mx-auto mb-4 w-full rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] px-5 py-4"
    >
      <div className="flex items-start justify-between gap-4">
        <div className="flex-1">
          <p className="text-sm font-semibold text-[var(--ds-text-primary)]">
            Welcome to Preferred Stock Trader
          </p>
          <p className="mt-0.5 text-xs text-[var(--ds-text-secondary)]">
            Here are a few things to explore first:
          </p>
          <ul className="mt-3 flex flex-col gap-2 sm:flex-row sm:gap-6">
            {TIPS.map((tip) => (
              <li key={tip.href + tip.icon} className="flex items-start gap-2">
                <span className="text-base leading-none mt-0.5" aria-hidden="true">
                  {tip.icon}
                </span>
                <span className="text-xs text-[var(--ds-text-secondary)] leading-relaxed">
                  <Link
                    href={tip.href}
                    className="text-[var(--ds-text-accent)] hover:opacity-80"
                  >
                    {tip.text}
                  </Link>
                </span>
              </li>
            ))}
          </ul>
        </div>
        <button
          type="button"
          onClick={() => setVisible(false)}
          aria-label="Dismiss welcome banner"
          className="shrink-0 mt-0.5 text-[var(--ds-text-muted)] hover:text-[var(--ds-text-secondary)] text-lg leading-none"
        >
          ×
        </button>
      </div>
    </div>
  );
}
