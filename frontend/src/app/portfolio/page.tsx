"use client";

import RequireAuth from "@/components/RequireAuth";

export default function PortfolioPage() {
  return (
    <RequireAuth
      redirectPath="/portfolio"
      title="Portfolio"
      description="Portfolio tools are available to logged-in users only."
    >
      <main className="flex min-h-screen items-center justify-center px-6">
        <h1 className="text-center text-4xl font-bold tracking-tight sm:text-6xl">
          Portfolio
        </h1>
      </main>
    </RequireAuth>
  );
}
