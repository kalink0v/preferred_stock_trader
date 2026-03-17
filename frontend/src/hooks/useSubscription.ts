"use client";

import { useSession } from "next-auth/react";

const GRACE_PERIOD_MS = 3 * 24 * 60 * 60 * 1000;

export type SubscriptionTier = "unauthenticated" | "free" | "pro";

export interface SubscriptionState {
  tier: SubscriptionTier;
  isPro: boolean;
  isFree: boolean;
  isAuthenticated: boolean;
}

/**
 * Returns the current user's effective subscription tier.
 *
 * Mirrors the backend grace-period logic: if a pro subscription expired more
 * than 3 days ago, the effective tier is treated as "free" on the client too.
 */
export function useSubscription(): SubscriptionState {
  const { data: session, status } = useSession();

  if (status === "loading" || !session?.user) {
    return { tier: "unauthenticated", isPro: false, isFree: false, isAuthenticated: false };
  }

  const storedTier = session.user.subscriptionTier ?? "free";
  const validUntilRaw = session.user.subscriptionValidUntil ?? null;

  let effectiveTier: SubscriptionTier = storedTier === "pro" ? "pro" : "free";

  if (effectiveTier === "pro" && validUntilRaw) {
    const expiresAt = new Date(validUntilRaw).getTime();
    if (Date.now() > expiresAt + GRACE_PERIOD_MS) {
      effectiveTier = "free";
    }
  }

  return {
    tier: effectiveTier,
    isPro: effectiveTier === "pro",
    isFree: effectiveTier === "free",
    isAuthenticated: true,
  };
}
