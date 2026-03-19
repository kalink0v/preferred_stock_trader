"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { PageShell, Card, FormField, Input, Button } from "@/components/ui";
import { apiPost } from "@/lib/apiClient";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);

    try {
      await apiPost("/api/auth/forgot-password", { email });
      setSent(true);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message.replace(/^API error: \d+ /, "")
          : "Something went wrong. Please try again.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <PageShell variant="form">
      <div className="w-full max-w-md mb-4">
        <Link
          href="/login"
          className="text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-secondary)]"
        >
          ← Back to login
        </Link>
      </div>
      <Card className="w-full max-w-md p-8">
        <h1 className="text-3xl font-bold tracking-tight text-[var(--ds-text-primary)]">
          Forgot Password
        </h1>
        <p className="mt-2 text-sm text-[var(--ds-text-muted)]">
          Enter the email address associated with your account and we&apos;ll
          send you a link to reset your password.
        </p>

        {sent ? (
          <div className="mt-6 rounded-lg border border-[var(--ds-status-success)] bg-green-950/20 px-4 py-3 text-sm text-[var(--ds-status-success)]">
            If an account with that email exists, a reset link has been sent.
            Check your inbox (and spam folder).
          </div>
        ) : (
          <form className="mt-6 space-y-4" onSubmit={handleSubmit}>
            <FormField id="email" label="Email" required>
              <Input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </FormField>

            {error && (
              <div className="rounded-lg border border-[var(--ds-status-error)] bg-red-950/20 px-3 py-2 text-sm text-[var(--ds-status-error)]">
                {error}
              </div>
            )}

            <Button
              type="submit"
              variant="primary"
              className="w-full"
              disabled={submitting}
            >
              {submitting ? "Sending…" : "Send Reset Link"}
            </Button>
          </form>
        )}

        <p className="mt-5 text-sm text-[var(--ds-text-muted)]">
          Remember your password?{" "}
          <Link
            href="/login"
            className="font-medium text-[var(--ds-text-accent)] hover:opacity-90"
          >
            Log in
          </Link>
          .
        </p>
      </Card>
    </PageShell>
  );
}
