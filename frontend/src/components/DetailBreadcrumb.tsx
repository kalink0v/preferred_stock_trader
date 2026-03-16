"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

export interface DetailBreadcrumbProps {
  parentLabel?: string;
  parentHref?: string;
  screenerHref?: string;
  className?: string;
}

export default function DetailBreadcrumb({
  parentLabel,
  parentHref,
  screenerHref = "/screener",
  className = "",
}: DetailBreadcrumbProps) {
  const router = useRouter();
  const [canGoBack, setCanGoBack] = useState(true);

  useEffect(() => {
    setCanGoBack(typeof window !== "undefined" && window.history.length > 1);
  }, []);

  return (
    <nav
      aria-label="breadcrumb"
      className={`mb-4 flex items-center gap-2 text-sm text-[var(--ds-text-muted)] ${className}`.trim()}
    >
      {canGoBack && (
        <>
          <button
            type="button"
            onClick={() => router.back()}
            className="cursor-pointer transition-colors hover:text-[var(--ds-text-primary)]"
          >
            ← Back
          </button>
          <span className="text-[var(--ds-text-muted)]">·</span>
        </>
      )}
      {parentLabel != null && parentHref != null && (
        <>
          <Link
            href={parentHref}
            className="text-[var(--ds-text-accent)] hover:underline"
          >
            {parentLabel}
          </Link>
          <span className="text-[var(--ds-text-muted)]">·</span>
        </>
      )}
      <Link
        href={screenerHref}
        className="text-[var(--ds-text-muted)] hover:text-[var(--ds-text-accent)] hover:underline"
      >
        Screener
      </Link>
    </nav>
  );
}
