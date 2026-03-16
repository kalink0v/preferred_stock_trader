"use client";

import React from "react";
import Link from "next/link";
import { Button, Card } from "@/components/ui";

type ErrorBoundaryProps = {
  children: React.ReactNode;
};

type ErrorBoundaryState = {
  hasError: boolean;
  error: Error | null;
};

export default class ErrorBoundary extends React.Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false, error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { hasError: true, error };
  }

  async componentDidCatch(error: Error, errorInfo: React.ErrorInfo): Promise<void> {
    try {
      const Sentry = await import("@sentry/nextjs");
      Sentry.captureException(error, {
        extra: { componentStack: errorInfo.componentStack },
      });
    } catch {
      // Keep boundary resilient even if Sentry is unavailable.
    }
  }

  private handleReset = (): void => {
    this.setState({ hasError: false, error: null });
  };

  render(): React.ReactNode {
    if (!this.state.hasError) {
      return this.props.children;
    }

    return (
      <div className="flex min-h-[60vh] items-center justify-center px-4">
        <Card variant="elevated" className="w-full max-w-xl rounded-xl border p-8 text-center shadow-2xl">
          <h2 className="mb-3 text-2xl font-bold text-[var(--ds-text-primary)]">Something went wrong</h2>
          <p className="mb-6 text-sm text-[var(--ds-text-secondary)]">
            An unexpected error occurred. Please try refreshing the page.
          </p>
          <Button variant="primary" size="md" onClick={this.handleReset}>
            Try Again
          </Button>
          <p className="mt-4">
            <Link href="/" className="text-sm text-[var(--ds-text-secondary)] underline">
              Go Home
            </Link>
          </p>
        </Card>
      </div>
    );
  }
}
