import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center px-4">
      <div className="max-w-md rounded-xl border border-slate-700 bg-slate-900/80 p-8 text-center">
        <h1 className="mb-2 text-6xl font-bold text-slate-100">404</h1>
        <h2 className="mb-4 text-xl font-medium text-slate-300">Page not found</h2>
        <p className="mb-6 text-slate-400">
          The page you&apos;re looking for doesn&apos;t exist or has been moved.
        </p>
        <Link
          href="/"
          className="inline-block rounded-lg bg-blue-600 px-6 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-500"
        >
          Go Home
        </Link>
      </div>
    </div>
  );
}
