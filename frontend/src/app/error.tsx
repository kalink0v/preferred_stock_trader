"use client";

import * as Sentry from "@sentry/nextjs";
import { useEffect } from "react";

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
      <div className="max-w-md rounded-xl border border-slate-700 bg-slate-900/80 p-8 text-center">
        <h2 className="mb-4 text-2xl font-bold text-slate-100">Something went wrong</h2>
        <p className="mb-6 text-slate-400">An unexpected error occurred. Please try again.</p>
        <button
          onClick={reset}
          className="rounded-lg bg-blue-600 px-6 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-500"
          type="button"
        >
          Try Again
        </button>
      </div>
    </div>
  );
}
