"use client";

import RequireAuth from "@/components/RequireAuth";

export default function YieldCalculatorPage() {
  return (
    <RequireAuth
      redirectPath="/yield-calculator"
      title="Yield Calculator"
      description="The yield calculator is reserved for logged-in users."
    >
      <main className="flex min-h-screen items-center justify-center px-6">
        <h1 className="text-center text-4xl font-bold tracking-tight sm:text-6xl">
          Yield Calculator
        </h1>
      </main>
    </RequireAuth>
  );
}
