"use client";

import { Button } from "@/components/ui";

export type AdminTab =
  | "system-overview"
  | "data-feeds"
  | "classification"
  | "securities"
  | "users"
  | "activity-log";

const TABS: { id: AdminTab; label: string }[] = [
  { id: "system-overview", label: "System Overview" },
  { id: "data-feeds", label: "Data Feeds" },
  { id: "classification", label: "Classification" },
  { id: "securities", label: "Securities" },
  { id: "users", label: "Users" },
  { id: "activity-log", label: "Activity Log" },
];

interface AdminTabBarProps {
  activeTab: AdminTab;
  onChange: (tab: AdminTab) => void;
}

export default function AdminTabBar({ activeTab, onChange }: AdminTabBarProps) {
  return (
    <div className="border-b border-[var(--ds-border-muted)]">
      <nav className="-mb-px flex gap-1 overflow-x-auto" aria-label="Admin tabs">
        {TABS.map((tab) => {
          const isActive = tab.id === activeTab;
          return (
            <Button
              key={tab.id}
              type="button"
              variant={isActive ? "primary" : "ghost"}
              size="sm"
              onClick={() => onChange(tab.id)}
              className="whitespace-nowrap rounded-b-none px-4 py-2.5 text-sm font-medium"
              aria-current={isActive ? "page" : undefined}
            >
              {tab.label}
            </Button>
          );
        })}
      </nav>
    </div>
  );
}
