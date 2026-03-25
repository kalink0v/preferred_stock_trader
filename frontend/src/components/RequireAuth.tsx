"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { signOut, useSession } from "next-auth/react";

type RequireAuthProps = {
  children: ReactNode;
  redirectPath: string;
  title: string;
  description: string;
};

export default function RequireAuth({
  children,
  redirectPath,
  title,
  description,
}: RequireAuthProps) {
  const { status, data: session } = useSession();
  const encodedRedirect = encodeURIComponent(redirectPath);

  if (status === "loading") {
    return (
      <main className="flex min-h-screen items-center justify-center px-6">
        <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <p className="text-sm text-slate-500 dark:text-slate-400">Checking your session...</p>
        </div>
      </main>
    );
  }

  if (status === "authenticated" && session?.error === "RefreshAccessTokenError") {
    return (
      <main className="flex min-h-screen items-center justify-center px-6">
        <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            Session expired
          </h1>
          <p className="mt-3 text-sm leading-6 text-slate-600 dark:text-slate-300">
            Please sign in again to continue.
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={() => void signOut({ callbackUrl: `/login?callbackUrl=${encodedRedirect}` })}
              className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500"
            >
              Sign in again
            </button>
          </div>
        </div>
      </main>
    );
  }

  if (status !== "authenticated") {
    return (
      <main className="flex min-h-screen items-center justify-center px-6">
        <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
            {title}
          </h1>
          <p className="mt-3 text-sm leading-6 text-slate-600 dark:text-slate-300">
            {description}
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <Link
              href={`/login?callbackUrl=${encodedRedirect}`}
              className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500"
            >
              Log In
            </Link>
            <Link
              href={`/register?callbackUrl=${encodedRedirect}`}
              className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:border-slate-400 hover:text-slate-900 dark:border-slate-700 dark:text-slate-200 dark:hover:border-slate-500 dark:hover:text-slate-50"
            >
              Register
            </Link>
          </div>
        </div>
      </main>
    );
  }

  return <>{children}</>;
}
