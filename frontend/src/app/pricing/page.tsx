"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useSession } from "next-auth/react";
import Link from "next/link";
import { PageShell, PageHeader, Card, Button, Badge } from "@/components/ui";
import { confirmCheckoutSession, startCheckout } from "@/lib/billingClient";
import { useSubscription } from "@/hooks/useSubscription";

const FREE_FEATURES = [
  "Dashboard overview",
  "Preferred stock screener (first 50 securities)",
  "Security & Stock detail pages",
  "Groups & Maps views",
  "Calendars: dividends, earnings, and economic events",
];

type ProFeature = { text: string; isNew?: boolean };

const PRO_FEATURES: ProFeature[] = [
  { text: "Everything in Free" },
  { text: "Full screener (700+ preferred securities)" },
  { text: "News feed with AI impact classification" },
  { text: "SEC Filings with AI impact classification" },
  { text: "Real-time email alerts for market-moving news", isNew: true },
  { text: "SEC filing email alerts with AI impact classification", isNew: true },
  { text: "Custom price threshold email alerts", isNew: true },
  { text: "ETF holdings lookup" },
  { text: "Portfolio tracker & Watchlist" },
  { text: "Yield calculator" },
];

function CheckIcon() {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 20 20"
      fill="currentColor"
      className="h-4 w-4 shrink-0 text-[var(--ds-status-success)]"
      aria-hidden="true"
    >
      <path
        fillRule="evenodd"
        d="M16.704 4.153a.75.75 0 01.143 1.052l-8 10.5a.75.75 0 01-1.127.075l-4.5-4.5a.75.75 0 011.06-1.06l3.894 3.893 7.48-9.817a.75.75 0 011.05-.143z"
        clipRule="evenodd"
      />
    </svg>
  );
}

function Toast({
  message,
  type,
  onDismiss,
}: {
  message: string;
  type: "success" | "error" | "info";
  onDismiss: () => void;
}) {
  const colorMap = {
    success:
      "border-[var(--ds-status-success)] bg-green-950/20 text-[var(--ds-status-success)]",
    error:
      "border-[var(--ds-status-error)] bg-red-950/20 text-[var(--ds-status-error)]",
    info: "border-[var(--ds-text-accent)] bg-blue-950/20 text-[var(--ds-text-accent)]",
  };

  return (
    <div
      className={`flex items-center justify-between gap-3 rounded-lg border px-4 py-3 text-sm font-medium ${colorMap[type]}`}
    >
      <span>{message}</span>
      <button
        type="button"
        onClick={onDismiss}
        className="shrink-0 opacity-70 hover:opacity-100"
        aria-label="Dismiss"
      >
        ✕
      </button>
    </div>
  );
}

function PricingContent() {
  const { data: session, status: sessionStatus, update } = useSession();
  const { isPro } = useSubscription();
  const router = useRouter();
  const searchParams = useSearchParams();

  const [toast, setToast] = useState<{
    message: string;
    type: "success" | "error" | "info";
  } | null>(null);
  const [checkoutLoading, setCheckoutLoading] = useState(false);
  const lastConfirmedSessionIdRef = useRef<string | null>(null);

  useEffect(() => {
    const success = searchParams.get("success");
    const canceled = searchParams.get("canceled");
    const sessionId = searchParams.get("session_id");
    if (success === "true") {
      if (
        sessionId &&
        session?.accessToken &&
        lastConfirmedSessionIdRef.current !== sessionId
      ) {
        lastConfirmedSessionIdRef.current = sessionId;
        void (async () => {
          try {
            const result = await confirmCheckoutSession(sessionId, session.accessToken);
            await update({
              subscriptionTier: result.subscription_tier,
              subscriptionValidUntil: result.subscription_valid_until,
              accessToken: result.access_token,
              accessTokenExpires:
                Math.floor(Date.now() / 1000) + result.expires_in,
            });
            router.replace("/pricing");
            router.refresh();
            setToast({
              message: "Welcome to Pro! Your subscription is now active.",
              type: "success",
            });
          } catch {
            setToast({
              message:
                "Checkout succeeded, but we could not sync your subscription yet. Please refresh in a moment.",
              type: "info",
            });
          }
        })();
      } else {
        setToast({
          message:
            "Welcome to Pro! Your subscription is now active. It may take a moment to reflect.",
          type: "success",
        });
      }
    } else if (canceled === "true") {
      setToast({
        message: "Checkout was canceled. You can upgrade any time.",
        type: "info",
      });
    }
  }, [searchParams, session?.accessToken, update, router]);

  async function handleStartTrial() {
    if (sessionStatus === "unauthenticated" || !session) {
      router.push("/register?callbackUrl=/pricing");
      return;
    }
    setCheckoutLoading(true);
    try {
      await startCheckout(session.accessToken);
    } catch {
      setToast({ message: "Failed to start checkout. Please try again.", type: "error" });
      setCheckoutLoading(false);
    }
  }

  return (
    <PageShell variant="tool" className="mx-auto max-w-5xl space-y-8">
      {toast && (
        <div className="mx-auto w-full max-w-2xl">
          <Toast message={toast.message} type={toast.type} onDismiss={() => setToast(null)} />
        </div>
      )}

      <PageHeader
        title="Preferred Stock Trader Pro"
        subtitle="Research-grade tools for preferred securities investors"
      />

      <div className="grid gap-6 sm:grid-cols-2 lg:max-w-3xl lg:mx-auto">
        {/* Free plan */}
        <Card className="relative flex flex-col p-6">
          <div className="mb-4">
            <h2 className="text-lg font-semibold text-[var(--ds-text-primary)]">Free</h2>
            <p className="mt-1 text-3xl font-bold text-[var(--ds-text-primary)]">
              $0
              <span className="text-base font-normal text-[var(--ds-text-muted)]"> / mo</span>
            </p>
          </div>

          <ul className="flex-1 space-y-3">
            {FREE_FEATURES.map((feature) => (
              <li key={feature} className="flex items-start gap-2 text-sm text-[var(--ds-text-secondary)]">
                <CheckIcon />
                {feature}
              </li>
            ))}
          </ul>

          <div className="mt-6">
            {sessionStatus === "unauthenticated" ? (
              <Link href="/register">
                <Button variant="secondary" className="w-full">
                  Create free account
                </Button>
              </Link>
            ) : (
              <Button variant="secondary" className="w-full" disabled>
                {isPro ? "Downgrade" : "Current plan"}
              </Button>
            )}
          </div>
        </Card>

        {/* Pro plan */}
        <Card className="relative flex flex-col border-[var(--ds-text-accent)] bg-blue-950/10 p-6">
          <div className="absolute -top-3 left-1/2 -translate-x-1/2">
            <Badge variant="status" className="px-3 py-1 text-xs font-semibold">
              7-day free trial
            </Badge>
          </div>

          <div className="mb-4">
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-semibold text-[var(--ds-text-primary)]">Pro</h2>
              {isPro && (
                <Badge variant="status" className="text-xs font-semibold">
                  Current plan
                </Badge>
              )}
            </div>
            <p className="mt-1 text-3xl font-bold text-[var(--ds-text-primary)]">
              $29.99
              <span className="text-base font-normal text-[var(--ds-text-muted)]"> / mo</span>
            </p>
          </div>

          <ul className="flex-1 space-y-3">
            {PRO_FEATURES.map((feature) => (
              <li key={feature.text} className="flex items-start gap-2 text-sm text-[var(--ds-text-secondary)]">
                <CheckIcon />
                <span>
                  {feature.text}
                  {feature.isNew && (
                    <Badge
                      variant="gain"
                      className="ml-1.5 inline-flex px-1.5 py-0 text-[9px] font-bold uppercase tracking-wider align-middle"
                    >
                      NEW
                    </Badge>
                  )}
                </span>
              </li>
            ))}
          </ul>

          <div className="mt-6 space-y-2">
            {isPro ? (
              <Button variant="secondary" className="w-full" disabled>
                Already subscribed
              </Button>
            ) : (
              <Button
                variant="primary"
                className="w-full"
                onClick={() => void handleStartTrial()}
                disabled={checkoutLoading}
              >
                {checkoutLoading ? "Redirecting…" : "Start 7-day free trial"}
              </Button>
            )}
            <p className="text-center text-xs text-[var(--ds-text-muted)]">
              Have a promo code? Enter it at checkout.
            </p>
          </div>
        </Card>
      </div>

      <p className="text-center text-sm text-[var(--ds-text-muted)]">
        Monthly billing only. Cancel any time.{" "}
        <Link href="/login?callbackUrl=/pricing" className="text-[var(--ds-text-accent)] hover:underline">
          Already have an account?
        </Link>
      </p>
    </PageShell>
  );
}

export default function PricingPage() {
  return (
    <Suspense>
      <PricingContent />
    </Suspense>
  );
}
