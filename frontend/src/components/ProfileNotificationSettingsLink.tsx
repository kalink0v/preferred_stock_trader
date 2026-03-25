import Link from "next/link";

/** Matches `Button` secondary + sm for a valid `<a>` (avoid nesting button inside link). */
const linkSecondarySmClass =
  "inline-flex min-h-[44px] items-center justify-center gap-2 rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] px-3 text-sm font-medium text-[var(--ds-text-primary)] transition-colors hover:border-[var(--ds-border-strong)] hover:bg-[var(--ds-bg-card-elevated)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ds-border-strong)]";

export default function ProfileNotificationSettingsLink() {
  return (
    <Link href="/profile?tab=notifications" className={linkSecondarySmClass}>
      Email alert settings
    </Link>
  );
}
