"use client";

export type AdminTab =
  | "system-overview"
  | "data-feeds"
  | "classification"
  | "securities"
  | "activity-log";

const TABS: { id: AdminTab; label: string }[] = [
  { id: "system-overview", label: "System Overview" },
  { id: "data-feeds", label: "Data Feeds" },
  { id: "classification", label: "Classification" },
  { id: "securities", label: "Securities" },
  { id: "activity-log", label: "Activity Log" },
];

interface AdminTabBarProps {
  activeTab: AdminTab;
  onChange: (tab: AdminTab) => void;
}

export default function AdminTabBar({ activeTab, onChange }: AdminTabBarProps) {
  return (
    <div className="border-b border-slate-700">
      <nav className="-mb-px flex gap-1 overflow-x-auto" aria-label="Admin tabs">
        {TABS.map((tab) => {
          const isActive = tab.id === activeTab;
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => onChange(tab.id)}
              className={[
                "whitespace-nowrap px-4 py-2.5 text-sm font-medium border-b-2 transition-colors",
                isActive
                  ? "border-sky-500 text-sky-400"
                  : "border-transparent text-slate-400 hover:text-slate-200 hover:border-slate-500",
              ].join(" ")}
              aria-current={isActive ? "page" : undefined}
            >
              {tab.label}
            </button>
          );
        })}
      </nav>
    </div>
  );
}
