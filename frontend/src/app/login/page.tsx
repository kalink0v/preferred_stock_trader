"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { signIn, useSession } from "next-auth/react";
import { PageShell, Card, FormField, Input, Button } from "@/components/ui";

export const dynamic = "force-dynamic";

export default function LoginPage() {
  const router = useRouter();
  const { status } = useSession();

  const [callbackUrl, setCallbackUrl] = useState("/");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const nextCallbackUrl = new URLSearchParams(window.location.search).get("callbackUrl") || "/";
    setCallbackUrl(nextCallbackUrl);
  }, []);

  useEffect(() => {
    if (status === "authenticated") {
      router.replace(callbackUrl);
    }
  }, [callbackUrl, router, status]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);

    try {
      const LOGIN_TIMEOUT_MS = 15_000;
      const result = await Promise.race([
        signIn("credentials", {
          email,
          password,
          redirect: false,
        }),
        new Promise<never>((_, reject) =>
          setTimeout(
            () => reject(new Error("Request timed out. Is the backend running?")),
            LOGIN_TIMEOUT_MS,
          ),
        ),
      ]);

      if (result?.ok) {
        router.push(callbackUrl);
        router.refresh();
        return;
      }

      setError("Invalid email or password.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Sign-in failed. Check your connection and try again.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <PageShell variant="form">
      <div className="w-full max-w-md mb-4">
        <Link
          href="/"
          className="text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-secondary)]"
        >
          ← Preferred Stock Trader
        </Link>
      </div>
      <Card className="w-full max-w-md p-8">
        <h1 className="text-3xl font-bold tracking-tight text-[var(--ds-text-primary)]">
          Log In
        </h1>
        <p className="mt-2 text-sm text-[var(--ds-text-muted)]">
          Sign in to access your dashboard, screener, and security analysis tools.
        </p>

        <form className="mt-6 space-y-4" onSubmit={handleSubmit}>
          <FormField id="email" label="Email" required>
            <Input
              id="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </FormField>

          <FormField id="password" label="Password" required>
            <Input
              id="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </FormField>

          <div className="text-right">
            <Link
              href="/forgot-password"
              className="text-xs font-medium text-[var(--ds-text-accent)] hover:opacity-90"
            >
              Forgot password?
            </Link>
          </div>

          {error && (
            <div className="rounded-lg border border-[var(--ds-status-error)] bg-red-950/20 px-3 py-2 text-sm text-[var(--ds-status-error)]">
              {error}
            </div>
          )}

          <Button
            type="submit"
            variant="primary"
            className="w-full"
            disabled={submitting || status === "loading"}
          >
            {submitting ? "Signing in..." : "Log In"}
          </Button>
        </form>

        <p className="mt-5 text-sm text-[var(--ds-text-muted)]">
          Need an account?{" "}
          <Link
            href={`/register?callbackUrl=${encodeURIComponent(callbackUrl)}`}
            className="font-medium text-[var(--ds-text-accent)] hover:opacity-90"
          >
            Register here
          </Link>
          .
        </p>
      </Card>
    </PageShell>
  );
}
