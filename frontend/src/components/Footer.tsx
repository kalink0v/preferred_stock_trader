import Link from "next/link";

export default function Footer() {
  const currentYear = new Date().getFullYear();

  return (
    <footer className="border-t border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)]">
      <div className="mx-auto w-full max-w-7xl px-6 py-4">
        <div className="flex flex-col items-center gap-2 sm:flex-row sm:justify-between">
          <p className="text-sm text-[var(--ds-text-secondary)]">
            Copyright {currentYear} Preferred Stock Trader. All rights reserved.
          </p>
          <div className="flex items-center gap-4 text-xs text-[var(--ds-text-muted)]">
            <Link
              href="/terms"
              className="transition-colors hover:text-[var(--ds-text-primary)]"
            >
              Terms of Service
            </Link>
            <Link
              href="/privacy"
              className="transition-colors hover:text-[var(--ds-text-primary)]"
            >
              Privacy Policy
            </Link>
            <Link
              href="/contact"
              className="transition-colors hover:text-[var(--ds-text-primary)]"
            >
              Contact
            </Link>
          </div>
        </div>
      </div>
    </footer>
  );
}
