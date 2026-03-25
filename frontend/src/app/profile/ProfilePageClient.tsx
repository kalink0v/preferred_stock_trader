"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import type { Tab } from "./parseProfileTab";
import { apiGet, apiPost, apiPut, buildAuthHeaders } from "@/lib/apiClient";
import { startCheckout, openBillingPortal } from "@/lib/billingClient";
import { useSession } from "next-auth/react";
import {
  PageShell,
  PageHeader,
  Card,
  Button,
  FormField,
  Input,
  Badge,
  SectionHeading,
} from "@/components/ui";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type CategoryMeta = {
  key: string;
  label: string;
  impact: "high" | "medium" | "low";
  description: string;
};

type NotificationCategories = {
  news_categories: CategoryMeta[];
  sec_categories: CategoryMeta[];
};

type UserProfile = {
  id: number;
  email: string;
  display_name: string | null;
  subscription_tier: string;
  is_admin: boolean;
  email_verified: boolean;
  subscription_valid_until: string | null;
  stripe_customer_id_masked: string | null;
  notify_news_enabled: boolean;
  notify_news_impact_high: boolean;
  notify_news_impact_medium: boolean;
  notify_news_categories: string[] | null;
  notify_sec_enabled: boolean;
  notify_sec_impact_high: boolean;
  notify_sec_impact_medium: boolean;
  notify_sec_categories: string[] | null;
  notify_price_enabled: boolean;
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

const TIER_LABELS: Record<string, string> = {
  free: "Free",
  pro: "Pro",
};

function ImpactBadge({ impact }: { impact: string }) {
  if (impact === "high") {
    return (
      <Badge variant="loss" className="px-1.5 py-0.5 text-[10px] uppercase tracking-wide">
        {impact}
      </Badge>
    );
  }
  if (impact === "medium") {
    return (
      <Badge
        variant="neutral"
        className="!bg-amber-900/40 !text-amber-300 !border-amber-700/40 px-1.5 py-0.5 text-[10px] uppercase tracking-wide"
      >
        {impact}
      </Badge>
    );
  }
  return (
    <Badge variant="category" className="px-1.5 py-0.5 text-[10px] uppercase tracking-wide">
      {impact}
    </Badge>
  );
}

function Toast({ text, type }: { text: string; type: "success" | "error" }) {
  const isSuccess = type === "success";
  return (
    <div
      className={`rounded-lg border px-4 py-3 text-sm font-medium ${
        isSuccess
          ? "border-[var(--ds-status-success)] bg-green-950/20 text-[var(--ds-status-success)]"
          : "border-[var(--ds-status-error)] bg-red-950/20 text-[var(--ds-status-error)]"
      }`}
    >
      {text}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tab components
// ---------------------------------------------------------------------------

function AccountTab({
  profile,
  accessToken,
}: {
  profile: UserProfile;
  accessToken: string;
}) {
  const [currentPwd, setCurrentPwd] = useState("");
  const [newPwd, setNewPwd] = useState("");
  const [confirmPwd, setConfirmPwd] = useState("");
  const [pwdLoading, setPwdLoading] = useState(false);
  const [pwdMsg, setPwdMsg] = useState<{ text: string; type: "success" | "error" } | null>(null);


  async function changePassword() {
    if (newPwd !== confirmPwd) {
      setPwdMsg({ text: "New passwords do not match.", type: "error" });
      return;
    }
    setPwdLoading(true);
    setPwdMsg(null);
    try {
      await apiPut("/api/auth/password", { current_password: currentPwd, new_password: newPwd }, {
        headers: buildAuthHeaders(accessToken),
      });
      setCurrentPwd("");
      setNewPwd("");
      setConfirmPwd("");
      setPwdMsg({ text: "Password changed successfully.", type: "success" });
    } catch (err) {
      const raw = err instanceof Error ? err.message : String(err);
      const msg = raw.replace(/^API error: \d+ /, "");
      setPwdMsg({ text: msg || "Failed to change password.", type: "error" });
    } finally {
      setPwdLoading(false);
    }
  }

  return (
    <div className="space-y-8">
      <Card className="p-6">
        <SectionHeading heading="Account Info" />
        <div className="mt-4 space-y-3">
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-[var(--ds-text-muted)]">Email</p>
            <p className="mt-1 text-sm text-[var(--ds-text-primary)]">{profile.email}</p>
          </div>
          {profile.display_name && (
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-[var(--ds-text-muted)]">Display Name</p>
              <p className="mt-1 text-sm text-[var(--ds-text-primary)]">{profile.display_name}</p>
            </div>
          )}
        </div>
      </Card>

      <Card className="p-6">
        <SectionHeading heading="Change Password" />
        <div className="mt-4 space-y-4">
          <FormField id="account-current-pwd" label="Current Password">
            <Input
              id="account-current-pwd"
              type="password"
              value={currentPwd}
              onChange={(e) => setCurrentPwd(e.target.value)}
            />
          </FormField>
          <FormField
            id="account-new-pwd"
            label="New Password"
            helpText="Min 12 chars, uppercase, lowercase, number, special character."
          >
            <Input
              id="account-new-pwd"
              type="password"
              value={newPwd}
              onChange={(e) => setNewPwd(e.target.value)}
            />
          </FormField>
          <FormField id="account-confirm-pwd" label="Confirm New Password">
            <Input
              id="account-confirm-pwd"
              type="password"
              value={confirmPwd}
              onChange={(e) => setConfirmPwd(e.target.value)}
            />
          </FormField>
          {pwdMsg && <Toast {...pwdMsg} />}
          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => void changePassword()}
            disabled={pwdLoading || !currentPwd || !newPwd || !confirmPwd}
          >
            {pwdLoading ? "Changing…" : "Change Password"}
          </Button>
        </div>
      </Card>
    </div>
  );
}

function BillingTab({
  profile,
  accessToken,
}: {
  profile: UserProfile;
  accessToken: string;
}) {
  const tierLabel = TIER_LABELS[profile.subscription_tier] ?? profile.subscription_tier;
  const validUntil = profile.subscription_valid_until
    ? new Date(profile.subscription_valid_until).toLocaleDateString()
    : null;

  const [loading, setLoading] = useState(false);
  const [billingMsg, setBillingMsg] = useState<{
    text: string;
    type: "success" | "error";
  } | null>(null);

  const isPro = profile.subscription_tier === "pro";
  const hasStripeCustomer = !!profile.stripe_customer_id_masked;

  async function handleUpgrade() {
    setLoading(true);
    setBillingMsg(null);
    try {
      await startCheckout(accessToken);
    } catch {
      setBillingMsg({ text: "Failed to start checkout. Please try again.", type: "error" });
      setLoading(false);
    }
  }

  async function handleManage() {
    setLoading(true);
    setBillingMsg(null);
    try {
      await openBillingPortal(accessToken);
    } catch {
      setBillingMsg({ text: "Failed to open billing portal. Please try again.", type: "error" });
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <Card className="p-6">
        <SectionHeading heading="Current Plan" />
        <div className="mt-4 flex items-center gap-3">
          <Badge variant="status" className="text-sm font-semibold">
            {tierLabel}
          </Badge>
          {validUntil && (
            <span className="text-sm text-[var(--ds-text-muted)]">
              Valid until {validUntil}
            </span>
          )}
        </div>

        {profile.stripe_customer_id_masked && (
          <p className="mt-3 text-sm text-[var(--ds-text-muted)]">
            Customer ID: {profile.stripe_customer_id_masked}
          </p>
        )}

        {billingMsg && (
          <div className="mt-3">
            <Toast {...billingMsg} />
          </div>
        )}

        <div className="mt-6 flex gap-3">
          {isPro && hasStripeCustomer ? (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              onClick={() => void handleManage()}
              disabled={loading}
            >
              {loading ? "Opening…" : "Manage Subscription"}
            </Button>
          ) : (
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => void handleUpgrade()}
              disabled={loading}
            >
              {loading ? "Redirecting…" : "Upgrade to Pro"}
            </Button>
          )}
        </div>
      </Card>
    </div>
  );
}

function PlanTab({
  profile,
  accessToken,
}: {
  profile: UserProfile;
  accessToken: string;
}) {
  const [loading, setLoading] = useState(false);

  const plans = [
    {
      tier: "free",
      name: "Free",
      price: "$0 / mo",
      features: [
        "Dashboard overview",
        "Preferred stock screener (first 50 securities)",
        "Security & Stock detail pages",
        "Groups & Maps views",
      ],
    },
    {
      tier: "pro",
      name: "Pro",
      price: "$29.99 / mo",
      features: [
        "Everything in Free",
        "Full screener (700+ preferred securities)",
        "News feed with AI impact classification",
        "SEC Filings with AI impact classification",
        "Dividend calendar",
        "ETF holdings lookup",
        "Portfolio tracker",
        "Yield calculator",
      ],
    },
  ];

  async function handleUpgrade() {
    setLoading(true);
    try {
      await startCheckout(accessToken);
    } catch {
      setLoading(false);
    }
  }

  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {plans.map((plan) => {
        const isCurrent = profile.subscription_tier === plan.tier;
        return (
          <Card
            key={plan.tier}
            className={`relative p-5 ${
              isCurrent
                ? "border-[var(--ds-text-accent)] bg-blue-950/20 dark:bg-blue-950/30"
                : ""
            }`}
          >
            {isCurrent && (
              <Badge variant="status" className="absolute right-3 top-3 text-xs font-semibold">
                Current Plan
              </Badge>
            )}
            <h3 className="text-base font-semibold text-[var(--ds-text-primary)]">
              {plan.name}
            </h3>
            <p className="mt-1 text-xl font-bold text-[var(--ds-text-primary)]">{plan.price}</p>
            <ul className="mt-4 space-y-2">
              {plan.features.map((f) => (
                <li key={f} className="flex items-start gap-2 text-sm text-[var(--ds-text-muted)]">
                  <span className="mt-0.5 text-[var(--ds-status-success)]">✓</span>
                  {f}
                </li>
              ))}
            </ul>
            {!isCurrent && plan.tier === "pro" && (
              <Button
                type="button"
                variant="primary"
                size="sm"
                className="mt-4 w-full"
                onClick={() => void handleUpgrade()}
                disabled={loading}
              >
                {loading ? "Redirecting…" : "Start 7-day free trial"}
              </Button>
            )}
          </Card>
        );
      })}
    </div>
  );
}

function CategoryChip({
  cat,
  selected,
  onToggle,
}: {
  cat: CategoryMeta;
  selected: boolean;
  onToggle: (key: string) => void;
}) {
  return (
    <Button
      type="button"
      variant={selected ? "primary" : "ghost"}
      size="sm"
      title={cat.description}
      onClick={() => onToggle(cat.key)}
      className="flex items-center gap-1.5 text-xs"
    >
      {cat.label}
      <ImpactBadge impact={cat.impact} />
    </Button>
  );
}

function NotificationsTab({
  profile,
  categories,
  accessToken,
}: {
  profile: UserProfile;
  categories: NotificationCategories | null;
  accessToken: string;
}) {
  const [newsEnabled, setNewsEnabled] = useState(profile.notify_news_enabled);
  const [newsHigh, setNewsHigh] = useState(profile.notify_news_impact_high);
  const [newsMedium, setNewsMedium] = useState(profile.notify_news_impact_medium);
  const [newsCategories, setNewsCategories] = useState<string[]>(
    profile.notify_news_categories ?? [],
  );

  const [secEnabled, setSecEnabled] = useState(profile.notify_sec_enabled);
  const [secHigh, setSecHigh] = useState(profile.notify_sec_impact_high);
  const [secMedium, setSecMedium] = useState(profile.notify_sec_impact_medium);
  const [secCategories, setSecCategories] = useState<string[]>(
    profile.notify_sec_categories ?? [],
  );

  const [priceEnabled, setPriceEnabled] = useState(profile.notify_price_enabled);

  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<{ text: string; type: "success" | "error" } | null>(null);

  function toggleCat(list: string[], setList: (v: string[]) => void, key: string) {
    setList(list.includes(key) ? list.filter((k) => k !== key) : [...list, key]);
  }

  async function save() {
    setSaving(true);
    setSaveMsg(null);
    try {
      await apiPut(
        "/api/auth/notifications",
        {
          notify_news_enabled: newsEnabled,
          notify_news_impact_high: newsHigh,
          notify_news_impact_medium: newsMedium,
          notify_news_categories: newsCategories.length > 0 ? newsCategories : null,
          notify_sec_enabled: secEnabled,
          notify_sec_impact_high: secHigh,
          notify_sec_impact_medium: secMedium,
          notify_sec_categories: secCategories.length > 0 ? secCategories : null,
          notify_price_enabled: priceEnabled,
        },
        { headers: buildAuthHeaders(accessToken) },
      );
      setSaveMsg({ text: "Notification preferences saved.", type: "success" });
    } catch (err) {
      const raw = err instanceof Error ? err.message : String(err);
      setSaveMsg({ text: raw.replace(/^API error: \d+ /, "") || "Failed to save.", type: "error" });
    } finally {
      setSaving(false);
    }
  }

  const highNewsCategories = categories?.news_categories.filter((c) => c.impact === "high") ?? [];
  const mediumNewsCategories =
    categories?.news_categories.filter((c) => c.impact === "medium") ?? [];
  const highSecCategories = categories?.sec_categories.filter((c) => c.impact === "high") ?? [];
  const mediumSecCategories =
    categories?.sec_categories.filter((c) => c.impact === "medium") ?? [];
  const lowSecCategories = categories?.sec_categories.filter((c) => c.impact === "low") ?? [];

  return (
    <div className="space-y-6">
      <Card className="p-6">
        <div className="flex min-h-[44px] items-center justify-between gap-4">
          <div className="min-w-0 flex-1">
            <SectionHeading
              heading="Market-Moving News Email Alerts"
              subtitle="Receive emails when significant news affects your portfolio holdings."
            />
          </div>
          <label className="relative inline-flex shrink-0 cursor-pointer items-center">
            <input
              type="checkbox"
              className="peer sr-only"
              checked={newsEnabled}
              onChange={(e) => setNewsEnabled(e.target.checked)}
            />
            <div className="peer h-6 w-11 rounded-full bg-[var(--ds-bg-card-elevated)] after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:transition-all after:content-[''] peer-checked:bg-[var(--ds-text-accent)] peer-checked:after:translate-x-full" />
          </label>
        </div>

        {newsEnabled && (
          <div className="mt-5 space-y-5">
            <div>
              <p className="mb-2 text-sm font-medium text-[var(--ds-text-secondary)]">
                Impact Level
              </p>
              <div className="flex flex-wrap gap-4">
                <label className="flex cursor-pointer items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={newsHigh}
                    onChange={(e) => setNewsHigh(e.target.checked)}
                    className="rounded border-[var(--ds-border-default)] text-[var(--ds-text-accent)]"
                  />
                  <ImpactBadge impact="high" />
                  <span className="text-[var(--ds-text-secondary)]">HIGH impact</span>
                </label>
                <label className="flex cursor-pointer items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={newsMedium}
                    onChange={(e) => setNewsMedium(e.target.checked)}
                    className="rounded border-[var(--ds-border-default)] text-[var(--ds-text-accent)]"
                  />
                  <ImpactBadge impact="medium" />
                  <span className="text-[var(--ds-text-secondary)]">MEDIUM impact</span>
                </label>
              </div>
            </div>

            <div>
              <p className="mb-1 text-sm font-medium text-[var(--ds-text-secondary)]">
                Category Filter
              </p>
              <p className="mb-3 text-xs text-[var(--ds-text-muted)]">
                Select specific categories to receive alerts for. When none are selected, all
                categories at the chosen impact levels are included. Hover for description.
              </p>
              {highNewsCategories.length > 0 && (
                <div className="mb-3">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
                    High Impact
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {highNewsCategories.map((cat) => (
                      <CategoryChip
                        key={cat.key}
                        cat={cat}
                        selected={newsCategories.includes(cat.key)}
                        onToggle={(k) => toggleCat(newsCategories, setNewsCategories, k)}
                      />
                    ))}
                  </div>
                </div>
              )}
              {mediumNewsCategories.length > 0 && (
                <div>
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
                    Medium Impact
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {mediumNewsCategories.map((cat) => (
                      <CategoryChip
                        key={cat.key}
                        cat={cat}
                        selected={newsCategories.includes(cat.key)}
                        onToggle={(k) => toggleCat(newsCategories, setNewsCategories, k)}
                      />
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </Card>

      <Card className="p-6">
        <div className="flex min-h-[44px] items-center justify-between gap-4">
          <div className="min-w-0 flex-1">
            <SectionHeading
              heading="Market-Moving SEC Filing Email Alerts"
              subtitle="Receive emails when significant SEC filings are detected for your holdings."
            />
          </div>
          <label className="relative inline-flex shrink-0 cursor-pointer items-center">
            <input
              type="checkbox"
              className="peer sr-only"
              checked={secEnabled}
              onChange={(e) => setSecEnabled(e.target.checked)}
            />
            <div className="peer h-6 w-11 rounded-full bg-[var(--ds-bg-card-elevated)] after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:transition-all after:content-[''] peer-checked:bg-[var(--ds-text-accent)] peer-checked:after:translate-x-full" />
          </label>
        </div>

        {secEnabled && (
          <div className="mt-5 space-y-5">
            <div>
              <p className="mb-2 text-sm font-medium text-[var(--ds-text-secondary)]">
                Impact Level
              </p>
              <div className="flex flex-wrap gap-4">
                <label className="flex cursor-pointer items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={secHigh}
                    onChange={(e) => setSecHigh(e.target.checked)}
                    className="rounded border-[var(--ds-border-default)] text-[var(--ds-text-accent)]"
                  />
                  <ImpactBadge impact="high" />
                  <span className="text-[var(--ds-text-secondary)]">HIGH impact</span>
                </label>
                <label className="flex cursor-pointer items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={secMedium}
                    onChange={(e) => setSecMedium(e.target.checked)}
                    className="rounded border-[var(--ds-border-default)] text-[var(--ds-text-accent)]"
                  />
                  <ImpactBadge impact="medium" />
                  <span className="text-[var(--ds-text-secondary)]">MEDIUM impact</span>
                </label>
              </div>
            </div>

            <div>
              <p className="mb-1 text-sm font-medium text-[var(--ds-text-secondary)]">
                Category Filter
              </p>
              <p className="mb-3 text-xs text-[var(--ds-text-muted)]">
                Select specific SEC filing categories to track in preferences. When none are
                selected, all categories at the chosen impact levels are included. Email alerts are
                only sent for high- and medium-impact filings. Hover for description.
              </p>
              {highSecCategories.length > 0 && (
                <div className="mb-3">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
                    High Impact
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {highSecCategories.map((cat) => (
                      <CategoryChip
                        key={cat.key}
                        cat={cat}
                        selected={secCategories.includes(cat.key)}
                        onToggle={(k) => toggleCat(secCategories, setSecCategories, k)}
                      />
                    ))}
                  </div>
                </div>
              )}
              {mediumSecCategories.length > 0 && (
                <div className="mb-3">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
                    Medium Impact
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {mediumSecCategories.map((cat) => (
                      <CategoryChip
                        key={cat.key}
                        cat={cat}
                        selected={secCategories.includes(cat.key)}
                        onToggle={(k) => toggleCat(secCategories, setSecCategories, k)}
                      />
                    ))}
                  </div>
                </div>
              )}
              {lowSecCategories.length > 0 && (
                <div>
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
                    Low Impact
                  </p>
                  <p className="mb-2 text-xs text-[var(--ds-text-muted)]">
                    These preferences apply if we expand alerts later; low-impact filings do not
                    trigger emails today.
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {lowSecCategories.map((cat) => (
                      <CategoryChip
                        key={cat.key}
                        cat={cat}
                        selected={secCategories.includes(cat.key)}
                        onToggle={(k) => toggleCat(secCategories, setSecCategories, k)}
                      />
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        )}
      </Card>

      <Card className="p-6">
        <div className="flex min-h-[44px] items-center justify-between gap-4">
          <div className="min-w-0 flex-1">
            <SectionHeading
              heading="Price Threshold Email Alerts"
              subtitle="Receive emails when a security crosses your configured price threshold."
            />
          </div>
          <label className="relative inline-flex shrink-0 cursor-pointer items-center">
            <input
              type="checkbox"
              className="peer sr-only"
              checked={priceEnabled}
              onChange={(e) => setPriceEnabled(e.target.checked)}
            />
            <div className="peer h-6 w-11 rounded-full bg-[var(--ds-bg-card-elevated)] after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:transition-all after:content-[''] peer-checked:bg-[var(--ds-text-accent)] peer-checked:after:translate-x-full" />
          </label>
        </div>
        <p className="mt-3 text-sm text-[var(--ds-text-muted)]">
          Configure individual price alerts from your{" "}
          <Link href="/watchlist" className="text-[var(--ds-text-accent)] hover:underline">
            Watchlist
          </Link>{" "}
          or any Security Detail page.
        </p>
      </Card>

      <div className="flex items-center gap-4">
        <Button
          type="button"
          variant="primary"
          size="sm"
          onClick={() => void save()}
          disabled={saving}
        >
          {saving ? "Saving…" : "Save Notification Preferences"}
        </Button>
        {saveMsg && <Toast {...saveMsg} />}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page (client)
// ---------------------------------------------------------------------------

function EmailVerificationBanner({
  accessToken,
  onVerified,
}: {
  accessToken: string;
  onVerified: () => void;
}) {
  const [sending, setSending] = useState(false);
  const [msg, setMsg] = useState<{ text: string; type: "success" | "error" } | null>(null);
  const [dismissed, setDismissed] = useState(false);

  if (dismissed) return null;

  async function handleSend() {
    setSending(true);
    setMsg(null);
    try {
      await apiPost("/api/auth/send-verification", {}, {
        headers: buildAuthHeaders(accessToken),
      });
      setMsg({ text: "Verification email sent! Check your inbox.", type: "success" });
    } catch (err) {
      const raw = err instanceof Error ? err.message : String(err);
      setMsg({ text: raw.replace(/^API error: \d+ /, ""), type: "error" });
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="relative rounded-lg border border-amber-700/40 bg-amber-950/20 px-4 py-3">
      <button
        onClick={() => setDismissed(true)}
        className="absolute right-3 top-3 text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)] text-lg leading-none"
        aria-label="Dismiss"
      >
        &times;
      </button>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between pr-6">
        <p className="text-sm text-amber-300">
          Verify your email to receive alert notifications.
        </p>
        <Button
          size="sm"
          variant="secondary"
          onClick={handleSend}
          disabled={sending}
          className="shrink-0"
        >
          {sending ? "Sending…" : "Send verification email"}
        </Button>
      </div>
      {msg && (
        <p className={`mt-2 text-xs ${msg.type === "success" ? "text-[var(--ds-status-success)]" : "text-[var(--ds-status-error)]"}`}>
          {msg.text}
        </p>
      )}
    </div>
  );
}

function ProfileContent({ initialTab }: { initialTab: Tab }) {
  const router = useRouter();
  const { data: session, status: sessionStatus } = useSession();
  const accessToken = session?.accessToken ?? "";

  const [tab, setTab] = useState<Tab>(initialTab);
  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [categories, setCategories] = useState<NotificationCategories | null>(null);
  const [loadingProfile, setLoadingProfile] = useState(true);
  const [profileError, setProfileError] = useState<string | null>(null);

  const loadProfile = useCallback(async () => {
    if (!accessToken) return;
    setLoadingProfile(true);
    setProfileError(null);
    try {
      const [p, cats] = await Promise.all([
        apiGet<UserProfile>("/api/auth/me", {
          headers: buildAuthHeaders(accessToken),
        }),
        apiGet<NotificationCategories>("/api/auth/notification-categories"),
      ]);
      setProfile(p);
      setCategories(cats);
    } catch (err) {
      setProfileError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoadingProfile(false);
    }
  }, [accessToken]);

  useEffect(() => {
    if (sessionStatus === "authenticated") {
      void loadProfile();
    } else if (sessionStatus === "unauthenticated") {
      setLoadingProfile(false);
    }
  }, [sessionStatus, loadProfile]);

  const tabs: { id: Tab; label: string }[] = [
    { id: "account", label: "Account" },
    { id: "billing", label: "Billing" },
    { id: "notifications", label: "Notifications" },
    { id: "plan", label: "Plan" },
  ];

  return (
    <>
      {loadingProfile ? (
        <div className="flex justify-center py-20">
          <p className="text-sm text-[var(--ds-text-muted)]">Loading profile…</p>
        </div>
      ) : profileError || !profile ? (
        <div className="py-20 text-center">
          <p className="text-sm text-[var(--ds-status-error)]">
            {profileError ?? "Failed to load profile."}
          </p>
        </div>
      ) : (
        <PageShell variant="tool" className="mx-auto max-w-4xl space-y-6">
          <PageHeader
            title="Profile"
            subtitle="Manage your account, billing, and notification preferences."
          />

          {!profile.email_verified && (
            <EmailVerificationBanner
              accessToken={accessToken}
              onVerified={loadProfile}
            />
          )}

          <div className="border-b border-[var(--ds-border-muted)]">
            <nav className="flex flex-wrap gap-1">
              {tabs.map(({ id, label }) => (
                <Button
                  key={id}
                  type="button"
                  variant={tab === id ? "primary" : "ghost"}
                  size="sm"
                  onClick={() => {
                    setTab(id);
                    router.replace(`/profile?tab=${id}`, { scroll: false });
                  }}
                  className="rounded-b-none px-4 py-2.5 text-sm font-medium min-h-[44px]"
                >
                  {label}
                </Button>
              ))}
            </nav>
          </div>

          {tab === "account" && (
            <AccountTab profile={profile} accessToken={accessToken} />
          )}
          {tab === "billing" && <BillingTab profile={profile} accessToken={accessToken} />}
          {tab === "notifications" && (
            <NotificationsTab
              profile={profile}
              categories={categories}
              accessToken={accessToken}
            />
          )}
          {tab === "plan" && <PlanTab profile={profile} accessToken={accessToken} />}
        </PageShell>
      )}
    </>
  );
}

export default function ProfilePageClient({ initialTab }: { initialTab: Tab }) {
  return <ProfileContent initialTab={initialTab} />;
}
