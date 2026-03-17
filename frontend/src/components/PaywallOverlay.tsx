"use client";

import Link from "next/link";

import Button from "@/components/ui/Button";
import Card from "@/components/ui/Card";

export interface PaywallOverlayProps {
  reason?: "unauthenticated" | "free-tier";
  featureName?: string;
}

function LockIcon({ className }: { className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="currentColor"
      className={className}
      aria-hidden="true"
    >
      <path
        fillRule="evenodd"
        d="M12 1.5a5.25 5.25 0 00-5.25 5.25v3a3 3 0 00-3 3v6.75a3 3 0 003 3h10.5a3 3 0 003-3v-6.75a3 3 0 00-3-3v-3c0-2.9-2.35-5.25-5.25-5.25zm3.75 8.25v-3a3.75 3.75 0 10-7.5 0v3h7.5z"
        clipRule="evenodd"
      />
    </svg>
  );
}

export default function PaywallOverlay({
  reason = "free-tier",
  featureName,
}: PaywallOverlayProps) {
  const isUnauthenticated = reason === "unauthenticated";

  const heading = isUnauthenticated ? "Sign in to continue" : "Pro Feature";
  const description = isUnauthenticated
    ? `Create a free account to access ${featureName ?? "this feature"}.`
    : `${featureName ?? "This feature"} is available on the Pro plan. Upgrade to unlock full access.`;

  const ctaLabel = isUnauthenticated ? "Create free account" : "Start 7-day free trial";
  const ctaHref = isUnauthenticated ? "/register" : "/pricing";

  return (
    <div className="relative flex min-h-[400px] items-center justify-center">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 backdrop-blur-sm"
      />
      <Card className="relative z-10 mx-auto w-full max-w-md p-8 text-center">
        <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-[var(--ds-bg-card-elevated)]">
          <LockIcon className="h-7 w-7 text-[var(--ds-text-secondary)]" />
        </div>

        <h2 className="mb-2 text-xl font-semibold text-[var(--ds-text-primary)]">{heading}</h2>
        <p className="mb-6 text-sm text-[var(--ds-text-secondary)]">{description}</p>

        <div className="flex flex-col gap-3">
          <Link href={ctaHref}>
            <Button className="w-full">{ctaLabel}</Button>
          </Link>
          <Link
            href="/pricing"
            className="text-sm text-[var(--ds-text-secondary)] hover:text-[var(--ds-text-primary)]"
          >
            View pricing
          </Link>
        </div>

        {!isUnauthenticated && (
          <p className="mt-4 text-xs text-[var(--ds-text-muted)]">
            Already a member? Your account is on the Free plan.
          </p>
        )}
      </Card>
    </div>
  );
}
