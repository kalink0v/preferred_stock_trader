import Link from "next/link";
import { Card } from "@/components/ui";

const linkButtonBase =
  "inline-flex items-center justify-center rounded-lg font-medium transition-colors h-10 px-4 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2";
const linkButtonPrimary =
  "bg-blue-600 text-white border border-transparent hover:bg-blue-500 focus-visible:outline-blue-500";
const linkButtonSecondary =
  "bg-[var(--ds-bg-card)] text-[var(--ds-text-primary)] border border-[var(--ds-border-default)] hover:border-[var(--ds-border-strong)] hover:bg-[var(--ds-bg-card-elevated)] focus-visible:outline-[var(--ds-border-strong)]";

export default function NotFound() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center px-4">
      <Card variant="elevated" className="max-w-md rounded-xl border p-8 text-center">
        <h1 className="mb-2 text-5xl font-bold text-[var(--ds-text-primary)]">404</h1>
        <h2 className="mb-4 text-xl font-medium text-[var(--ds-text-secondary)]">Page not found</h2>
        <p className="mb-6 text-[var(--ds-text-secondary)]">
          The page you&apos;re looking for doesn&apos;t exist. Try searching for a security instead.
        </p>
        <div className="flex flex-wrap items-center justify-center gap-3">
          <Link href="/" className={`${linkButtonBase} ${linkButtonPrimary}`}>
            Go Home
          </Link>
          <Link href="/screener" className={`${linkButtonBase} ${linkButtonSecondary}`}>
            Open Screener
          </Link>
        </div>
      </Card>
    </div>
  );
}
