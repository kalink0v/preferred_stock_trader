"use client";

import Link from "next/link";
import Button from "@/components/ui/Button";

export default function ScreenerPaywallBanner() {
  return (
    <div className="flex items-center justify-between rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] px-6 py-4">
      <div>
        <p className="text-sm font-medium text-[var(--ds-text-primary)]">
          You&apos;re seeing 50 of 700+ securities.
        </p>
        <p className="mt-0.5 text-xs text-[var(--ds-text-secondary)]">
          Upgrade to Pro to unlock the full screener.
        </p>
      </div>
      <Link href="/pricing">
        <Button size="sm">Start 7-day free trial</Button>
      </Link>
    </div>
  );
}
