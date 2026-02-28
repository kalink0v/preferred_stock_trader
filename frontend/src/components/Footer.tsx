export default function Footer() {
  const currentYear = new Date().getFullYear();

  return (
    <footer className="border-t border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900">
      <div className="mx-auto w-full max-w-7xl px-6 py-4">
        <p className="text-center text-sm text-slate-700 dark:text-slate-300">
          Copyright {currentYear} Preferred Stock Trader. All rights reserved.
        </p>
      </div>
    </footer>
  );
}
