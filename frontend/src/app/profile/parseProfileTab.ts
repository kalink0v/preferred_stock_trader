export type Tab = "account" | "billing" | "notifications" | "plan";

const PROFILE_TAB_IDS: Tab[] = ["account", "billing", "notifications", "plan"];

export function parseProfileTab(raw: string | null): Tab {
  if (!raw) return "account";
  const normalized = raw.toLowerCase();
  return PROFILE_TAB_IDS.includes(normalized as Tab) ? (normalized as Tab) : "account";
}
