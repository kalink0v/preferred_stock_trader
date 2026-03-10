"use client";

import { useCallback, useEffect, useState } from "react";
import RequireAuth from "@/components/RequireAuth";
import { apiGet, apiPut, buildAuthHeaders } from "@/lib/apiClient";
import { useSession } from "next-auth/react";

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
  basic: "Basic",
  pro: "Pro",
};

function ImpactBadge({ impact }: { impact: string }) {
  const color =
    impact === "high"
      ? "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400"
      : impact === "medium"
        ? "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-400"
        : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400";
  return (
    <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${color}`}>
      {impact}
    </span>
  );
}

function Toast({ text, type }: { text: string; type: "success" | "error" }) {
  const color =
    type === "success"
      ? "bg-green-100 text-green-800 border-green-300 dark:bg-green-900/40 dark:text-green-300 dark:border-green-800"
      : "bg-red-100 text-red-800 border-red-300 dark:bg-red-900/40 dark:text-red-300 dark:border-red-800";
  return (
    <div className={`rounded-lg border px-4 py-3 text-sm font-medium ${color}`}>{text}</div>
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
      {/* Account Info (read-only) */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-4 text-base font-semibold text-slate-900 dark:text-slate-100">
          Account Info
        </h2>
        <div className="space-y-3">
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">Email</p>
            <p className="mt-1 text-sm text-slate-900 dark:text-slate-100">{profile.email}</p>
          </div>
          {profile.display_name && (
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">Display Name</p>
              <p className="mt-1 text-sm text-slate-900 dark:text-slate-100">{profile.display_name}</p>
            </div>
          )}
        </div>
      </section>

      {/* Change Password */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-4 text-base font-semibold text-slate-900 dark:text-slate-100">
          Change Password
        </h2>
        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              Current Password
            </label>
            <input
              type="password"
              value={currentPwd}
              onChange={(e) => setCurrentPwd(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              New Password
            </label>
            <input
              type="password"
              value={newPwd}
              onChange={(e) => setNewPwd(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Min 12 chars, uppercase, lowercase, number, special character.
            </p>
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">
              Confirm New Password
            </label>
            <input
              type="password"
              value={confirmPwd}
              onChange={(e) => setConfirmPwd(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100"
            />
          </div>
          {pwdMsg && <Toast {...pwdMsg} />}
          <button
            onClick={() => void changePassword()}
            disabled={pwdLoading || !currentPwd || !newPwd || !confirmPwd}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-60"
          >
            {pwdLoading ? "Changing…" : "Change Password"}
          </button>
        </div>
      </section>
    </div>
  );
}

function BillingTab({ profile }: { profile: UserProfile }) {
  const tierLabel = TIER_LABELS[profile.subscription_tier] ?? profile.subscription_tier;
  const validUntil = profile.subscription_valid_until
    ? new Date(profile.subscription_valid_until).toLocaleDateString()
    : null;

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <h2 className="mb-4 text-base font-semibold text-slate-900 dark:text-slate-100">
          Current Plan
        </h2>
        <div className="flex items-center gap-3">
          <span className="rounded-full bg-blue-100 px-3 py-1 text-sm font-semibold text-blue-800 dark:bg-blue-900/40 dark:text-blue-300">
            {tierLabel}
          </span>
          {validUntil && (
            <span className="text-sm text-slate-500 dark:text-slate-400">
              Valid until {validUntil}
            </span>
          )}
        </div>

        {profile.stripe_customer_id_masked && (
          <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
            Customer ID: {profile.stripe_customer_id_masked}
          </p>
        )}

        <div className="mt-6 flex gap-3">
          {profile.subscription_tier !== "free" ? (
            <button
              disabled
              title="Stripe portal coming soon"
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 opacity-60 dark:border-slate-700 dark:text-slate-300"
            >
              Manage Subscription
            </button>
          ) : (
            <button
              disabled
              title="Upgrade coming soon"
              className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white opacity-60"
            >
              Upgrade Plan
            </button>
          )}
        </div>
      </section>
    </div>
  );
}

function PlanTab({ profile }: { profile: UserProfile }) {
  const plans = [
    {
      tier: "free",
      name: "Free",
      price: "$0 / mo",
      features: [
        "Preferred stock screener",
        "ETF holdings lookup",
        "News and SEC filing feed",
        "Yield calculator",
        "1 portfolio",
      ],
    },
    {
      tier: "basic",
      name: "Basic",
      price: "$9.99 / mo",
      features: [
        "Everything in Free",
        "Email alerts for news and SEC filings",
        "Watchlist with price alerts",
        "Up to 5 portfolios",
        "Historical cashflow tracking",
      ],
    },
    {
      tier: "pro",
      name: "Pro",
      price: "$29.99 / mo",
      features: [
        "Everything in Basic",
        "Unlimited portfolios",
        "Priority LLM classification",
        "Advanced analytics",
        "Early access to new features",
      ],
    },
  ];

  return (
    <div className="grid gap-4 sm:grid-cols-3">
      {plans.map((plan) => {
        const isCurrent = profile.subscription_tier === plan.tier;
        return (
          <div
            key={plan.tier}
            className={`relative rounded-xl border p-5 ${
              isCurrent
                ? "border-blue-500 bg-blue-50 dark:border-blue-600 dark:bg-blue-950/30"
                : "border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900"
            }`}
          >
            {isCurrent && (
              <span className="absolute right-3 top-3 rounded-full bg-blue-600 px-2 py-0.5 text-xs font-semibold text-white">
                Current Plan
              </span>
            )}
            <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {plan.name}
            </h3>
            <p className="mt-1 text-xl font-bold text-slate-900 dark:text-slate-100">{plan.price}</p>
            <ul className="mt-4 space-y-2">
              {plan.features.map((f) => (
                <li key={f} className="flex items-start gap-2 text-sm text-slate-600 dark:text-slate-400">
                  <span className="mt-0.5 text-green-500">✓</span>
                  {f}
                </li>
              ))}
            </ul>
            {!isCurrent && (
              <button
                disabled
                title="Stripe integration coming soon"
                className="mt-4 w-full rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white opacity-60"
              >
                {profile.subscription_tier === "free" ||
                plan.tier === "pro"
                  ? "Upgrade"
                  : "Downgrade"}
              </button>
            )}
          </div>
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
    <button
      type="button"
      title={cat.description}
      onClick={() => onToggle(cat.key)}
      className={`flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
        selected
          ? "border-blue-500 bg-blue-50 text-blue-800 dark:border-blue-600 dark:bg-blue-950/30 dark:text-blue-300"
          : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:border-slate-600"
      }`}
    >
      {cat.label}
      <ImpactBadge impact={cat.impact} />
    </button>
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

  return (
    <div className="space-y-6">
      {/* News Alerts */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Market-Moving News Email Alerts
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Receive emails when significant news affects your portfolio holdings.
            </p>
          </div>
          <label className="relative inline-flex cursor-pointer items-center">
            <input
              type="checkbox"
              className="peer sr-only"
              checked={newsEnabled}
              onChange={(e) => setNewsEnabled(e.target.checked)}
            />
            <div className="peer h-6 w-11 rounded-full bg-slate-200 after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:transition-all after:content-[''] peer-checked:bg-blue-600 peer-checked:after:translate-x-full dark:bg-slate-700" />
          </label>
        </div>

        {newsEnabled && (
          <div className="mt-5 space-y-5">
            <div>
              <p className="mb-2 text-sm font-medium text-slate-700 dark:text-slate-300">
                Impact Level
              </p>
              <div className="flex flex-wrap gap-4">
                <label className="flex cursor-pointer items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={newsHigh}
                    onChange={(e) => setNewsHigh(e.target.checked)}
                    className="rounded border-slate-300 text-blue-600 dark:border-slate-600"
                  />
                  <ImpactBadge impact="high" />
                  <span className="text-slate-700 dark:text-slate-300">HIGH impact</span>
                </label>
                <label className="flex cursor-pointer items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={newsMedium}
                    onChange={(e) => setNewsMedium(e.target.checked)}
                    className="rounded border-slate-300 text-blue-600 dark:border-slate-600"
                  />
                  <ImpactBadge impact="medium" />
                  <span className="text-slate-700 dark:text-slate-300">MEDIUM impact</span>
                </label>
              </div>
            </div>

            <div>
              <p className="mb-1 text-sm font-medium text-slate-700 dark:text-slate-300">
                Category Filter
              </p>
              <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">
                Select specific categories to receive alerts for. When none are selected, all
                categories at the chosen impact levels are included. Hover for description.
              </p>
              {highNewsCategories.length > 0 && (
                <div className="mb-3">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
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
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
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
      </section>

      {/* SEC Filing Alerts */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Market-Moving SEC Filing Email Alerts
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Receive emails when significant SEC filings are detected for your holdings.
            </p>
          </div>
          <label className="relative inline-flex cursor-pointer items-center">
            <input
              type="checkbox"
              className="peer sr-only"
              checked={secEnabled}
              onChange={(e) => setSecEnabled(e.target.checked)}
            />
            <div className="peer h-6 w-11 rounded-full bg-slate-200 after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:transition-all after:content-[''] peer-checked:bg-blue-600 peer-checked:after:translate-x-full dark:bg-slate-700" />
          </label>
        </div>

        {secEnabled && (
          <div className="mt-5 space-y-5">
            <div>
              <p className="mb-2 text-sm font-medium text-slate-700 dark:text-slate-300">
                Impact Level
              </p>
              <div className="flex flex-wrap gap-4">
                <label className="flex cursor-pointer items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={secHigh}
                    onChange={(e) => setSecHigh(e.target.checked)}
                    className="rounded border-slate-300 text-blue-600 dark:border-slate-600"
                  />
                  <ImpactBadge impact="high" />
                  <span className="text-slate-700 dark:text-slate-300">HIGH impact</span>
                </label>
                <label className="flex cursor-pointer items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={secMedium}
                    onChange={(e) => setSecMedium(e.target.checked)}
                    className="rounded border-slate-300 text-blue-600 dark:border-slate-600"
                  />
                  <ImpactBadge impact="medium" />
                  <span className="text-slate-700 dark:text-slate-300">MEDIUM impact</span>
                </label>
              </div>
            </div>

            <div>
              <p className="mb-1 text-sm font-medium text-slate-700 dark:text-slate-300">
                Category Filter
              </p>
              <p className="mb-3 text-xs text-slate-500 dark:text-slate-400">
                Select specific SEC filing categories to receive alerts for. When none are selected,
                all categories at the chosen impact levels are included. Hover for description.
              </p>
              {highSecCategories.length > 0 && (
                <div className="mb-3">
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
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
                <div>
                  <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-400">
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
            </div>
          </div>
        )}
      </section>

      {/* Price Alerts */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Price Threshold Email Alerts
            </h2>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
              Receive emails when a security crosses your configured price threshold.
            </p>
          </div>
          <label className="relative inline-flex cursor-pointer items-center">
            <input
              type="checkbox"
              className="peer sr-only"
              checked={priceEnabled}
              onChange={(e) => setPriceEnabled(e.target.checked)}
            />
            <div className="peer h-6 w-11 rounded-full bg-slate-200 after:absolute after:left-[2px] after:top-[2px] after:h-5 after:w-5 after:rounded-full after:bg-white after:transition-all after:content-[''] peer-checked:bg-blue-600 peer-checked:after:translate-x-full dark:bg-slate-700" />
          </label>
        </div>
        <p className="mt-3 text-sm text-slate-500 dark:text-slate-400">
          Configure individual price alerts per security from the Watchlist or Security Detail page.
        </p>
      </section>

      {/* Save button */}
      <div className="flex items-center gap-4">
        <button
          onClick={() => void save()}
          disabled={saving}
          className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:opacity-60"
        >
          {saving ? "Saving…" : "Save Notification Preferences"}
        </button>
        {saveMsg && <Toast {...saveMsg} />}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

type Tab = "account" | "billing" | "notifications" | "plan";

function ProfileContent() {
  const { data: session, status: sessionStatus } = useSession();
  const accessToken = session?.accessToken ?? "";

  const [tab, setTab] = useState<Tab>("account");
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

  if (loadingProfile) {
    return (
      <div className="flex justify-center py-20">
        <p className="text-sm text-slate-500 dark:text-slate-400">Loading profile…</p>
      </div>
    );
  }

  if (profileError || !profile) {
    return (
      <div className="py-20 text-center">
        <p className="text-sm text-red-600 dark:text-red-400">
          {profileError ?? "Failed to load profile."}
        </p>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6 px-6 py-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
          Profile
        </h1>
        <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
          Manage your account, billing, and notification preferences.
        </p>
      </div>

      {/* Tab navigation */}
      <div className="border-b border-slate-200 dark:border-slate-800">
        <nav className="flex gap-1">
          {tabs.map(({ id, label }) => (
            <button
              key={id}
              onClick={() => setTab(id)}
              className={`border-b-2 px-4 py-2.5 text-sm font-medium transition-colors ${
                tab === id
                  ? "border-blue-600 text-blue-700 dark:border-blue-400 dark:text-blue-300"
                  : "border-transparent text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200"
              }`}
            >
              {label}
            </button>
          ))}
        </nav>
      </div>

      {/* Tab content */}
      {tab === "account" && (
        <AccountTab
          profile={profile}
          accessToken={accessToken}
        />
      )}
      {tab === "billing" && <BillingTab profile={profile} />}
      {tab === "notifications" && (
        <NotificationsTab
          profile={profile}
          categories={categories}
          accessToken={accessToken}
        />
      )}
      {tab === "plan" && <PlanTab profile={profile} />}
    </div>
  );
}

export default function ProfilePage() {
  return (
    <RequireAuth
      redirectPath="/profile"
      title="Profile"
      description="Log in to manage your profile and notification preferences."
    >
      <ProfileContent />
    </RequireAuth>
  );
}
