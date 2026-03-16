"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { signIn, useSession } from "next-auth/react";
import { apiPost } from "@/lib/apiClient";
import { PageShell, Card, FormField, Input, Button } from "@/components/ui";

export const dynamic = "force-dynamic";

type RegisterResponse = {
  id: number;
  email: string;
  display_name: string | null;
  subscription_tier: string;
};

function validatePasswordStrength(password: string): string | null {
  if (password.length < 12) {
    return "Password must be at least 12 characters long.";
  }

  if (!/[A-Z]/.test(password)) {
    return "Password must include at least one uppercase letter.";
  }

  if (!/[a-z]/.test(password)) {
    return "Password must include at least one lowercase letter.";
  }

  if (!/[0-9]/.test(password)) {
    return "Password must include at least one number.";
  }

  if (!/[^A-Za-z0-9]/.test(password)) {
    return "Password must include at least one special character.";
  }

  return null;
}

export default function RegisterPage() {
  const router = useRouter();
  const { status } = useSession();

  const [callbackUrl, setCallbackUrl] = useState("/");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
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

    const passwordValidationError = validatePasswordStrength(password);
    if (passwordValidationError) {
      setError(passwordValidationError);
      return;
    }

    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setSubmitting(true);
    setError(null);

    try {
      await apiPost<RegisterResponse, { email: string; password: string }>(
        "/api/auth/register",
        { email, password },
      );

      const signInResult = await signIn("credentials", {
        email,
        password,
        redirect: false,
      });

      if (signInResult?.ok) {
        localStorage.setItem("pst_welcome_pending", "true");
        router.push(callbackUrl);
        router.refresh();
        return;
      }

      setError("Account created, but automatic sign-in failed. Please log in.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create account.");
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
          Create Your Account
        </h1>
        <p className="mt-2 text-sm text-[var(--ds-text-muted)]">
          Join the Preferred Stock Trader research platform. Free access during beta — save
          screener views, track your portfolio, and use the yield calculator.
        </p>

        <form className="mt-6 space-y-4" onSubmit={handleSubmit}>
          <FormField id="register-email" label="Email" required>
            <Input
              id="register-email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
          </FormField>

          <FormField
            id="register-password"
            label="Password"
            required
            helpText="Use 12+ characters with uppercase, lowercase, a number, and a special character."
          >
            <Input
              id="register-password"
              type="password"
              autoComplete="new-password"
              required
              minLength={12}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
            />
          </FormField>

          <FormField id="confirm-password" label="Confirm Password" required>
            <Input
              id="confirm-password"
              type="password"
              autoComplete="new-password"
              required
              minLength={12}
              value={confirmPassword}
              onChange={(event) => setConfirmPassword(event.target.value)}
            />
          </FormField>

          {error && (
            <div className="rounded-lg border border-[var(--ds-status-error)] bg-red-950/20 px-3 py-2 text-sm text-[var(--ds-status-error)]">
              {error}
            </div>
          )}

          <p className="text-xs text-[var(--ds-text-muted)] leading-relaxed">
            By creating an account, you agree to our{" "}
            <Link href="/terms" className="text-[var(--ds-text-accent)] hover:opacity-80 underline">
              Terms of Service
            </Link>{" "}
            and{" "}
            <Link href="/privacy" className="text-[var(--ds-text-accent)] hover:opacity-80 underline">
              Privacy Policy
            </Link>
            .
          </p>

          <Button
            type="submit"
            variant="primary"
            className="w-full"
            disabled={submitting || status === "loading"}
          >
            {submitting ? "Creating account..." : "Create Account"}
          </Button>
        </form>

        <p className="mt-5 text-sm text-[var(--ds-text-muted)]">
          Already have an account?{" "}
          <Link
            href={`/login?callbackUrl=${encodeURIComponent(callbackUrl)}`}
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
