"use client";

import Link from "next/link";
import { FormEvent, Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { PageShell, Card, FormField, Input, Button } from "@/components/ui";
import { apiPost } from "@/lib/apiClient";

function ResetPasswordForm() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token") ?? "";

  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) {
      setError("Missing or invalid reset link. Please request a new one.");
    }
  }, [token]);

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    setError(null);

    try {
      await apiPost("/api/auth/reset-password", {
        token,
        new_password: newPassword,
      });
      setSuccess(true);
    } catch (err) {
      const raw = err instanceof Error ? err.message : String(err);
      setError(raw.replace(/^API error: \d+ /, ""));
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
          Reset Password
        </h1>
        <p className="mt-2 text-sm text-[var(--ds-text-muted)]">
          Choose a new password for your account.
        </p>

        {success ? (
          <div className="mt-6 space-y-4">
            <div className="rounded-lg border border-[var(--ds-status-success)] bg-green-950/20 px-4 py-3 text-sm text-[var(--ds-status-success)]">
              Password has been reset successfully.
            </div>
            <Link href="/login">
              <Button variant="primary" className="w-full">
                Log In
              </Button>
            </Link>
          </div>
        ) : (
          <form className="mt-6 space-y-4" onSubmit={handleSubmit}>
            <FormField id="new-password" label="New Password" required>
              <Input
                id="new-password"
                type="password"
                autoComplete="new-password"
                required
                minLength={12}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
              />
              <p className="mt-1 text-xs text-[var(--ds-text-muted)]">
                At least 12 characters with uppercase, lowercase, number, and
                special character.
              </p>
            </FormField>

            <FormField id="confirm-password" label="Confirm Password" required>
              <Input
                id="confirm-password"
                type="password"
                autoComplete="new-password"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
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
              disabled={submitting || !token}
            >
              {submitting ? "Resetting…" : "Reset Password"}
            </Button>
          </form>
        )}
      </Card>
    </PageShell>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense
      fallback={
        <PageShell variant="form">
          <p className="text-sm text-[var(--ds-text-muted)]">Loading…</p>
        </PageShell>
      }
    >
      <ResetPasswordForm />
    </Suspense>
  );
}
