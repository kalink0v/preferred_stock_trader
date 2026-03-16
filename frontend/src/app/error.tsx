"use client";

import * as Sentry from "@sentry/nextjs";
import Link from "next/link";
import { useEffect } from "react";
import { Button, Card } from "@/components/ui";

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    try {
      Sentry.captureException(error);
    } catch {
      // Do not fail rendering if Sentry capture throws.
    }
  }, [error]);

  return (
    <div className="flex min-h-[60vh] items-center justify-center px-4">
      <Card variant="elevated" className="max-w-md rounded-xl border p-8 text-center">
        <h2 className="mb-4 text-2xl font-bold text-[var(--ds-text-primary)]">Something went wrong</h2>
        <p className="mb-6 text-[var(--ds-text-secondary)]">An unexpected error occurred. Please try again.</p>
        <Button variant="primary" size="md" onClick={reset}>
          Try Again
        </Button>
        <p className="mt-4">
          <Link href="/" className="text-sm text-[var(--ds-text-secondary)] underline">
            Go Home
          </Link>
        </p>
        {error.digest ? (
          <p className="mt-2 text-xs text-[var(--ds-text-muted)]">Error ID: {error.digest}</p>
        ) : null}
      </Card>
    </div>
  );
}
