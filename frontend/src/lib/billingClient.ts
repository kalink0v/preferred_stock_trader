/**
 * Billing client helpers.
 *
 * These thin wrappers call the backend billing endpoints and handle the
 * redirect to Stripe Checkout / Customer Portal.
 *
 * Usage:
 *   const { data: session } = useSession();
 *   await startCheckout(session?.accessToken);
 */

import { apiGet, apiPost, buildAuthHeaders } from "@/lib/apiClient";

interface CheckoutSessionResponse {
  checkout_url: string;
}

interface PortalSessionResponse {
  portal_url: string;
}

interface ConfirmCheckoutRequest {
  session_id: string;
}

interface ConfirmCheckoutResponse {
  subscription_tier: string;
  subscription_valid_until: string | null;
  access_token: string;
  expires_in: number;
}

/**
 * Start a Stripe Checkout flow for the Pro subscription.
 * Redirects the browser to Stripe on success.
 */
export async function startCheckout(accessToken?: string): Promise<void> {
  const headers = buildAuthHeaders(accessToken);
  const res = await apiPost<CheckoutSessionResponse, undefined>(
    "/api/billing/create-checkout-session",
    undefined,
    { headers },
  );
  window.location.href = res.checkout_url;
}

/**
 * Open the Stripe Customer Portal for the current user.
 * Redirects the browser to the portal on success.
 */
export async function openBillingPortal(accessToken?: string): Promise<void> {
  const headers = buildAuthHeaders(accessToken);
  const res = await apiGet<PortalSessionResponse>(
    "/api/billing/portal-session",
    { headers },
  );
  window.location.href = res.portal_url;
}

export async function confirmCheckoutSession(
  sessionId: string,
  accessToken?: string,
): Promise<ConfirmCheckoutResponse> {
  const headers = buildAuthHeaders(accessToken);
  return apiPost<ConfirmCheckoutResponse, ConfirmCheckoutRequest>(
    "/api/billing/confirm-checkout-session",
    { session_id: sessionId },
    { headers },
  );
}
