import CommonStockTreemap from "@/components/maps/CommonStockTreemap";

export default function MapsPage() {
  return (
    <div className="min-h-screen bg-[#0d1117] text-slate-100">
      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        <section className="mb-6 rounded-xl border border-slate-700 bg-slate-900 px-5 py-5">
          <h1 className="text-3xl font-bold tracking-tight text-white sm:text-4xl">
            Maps
          </h1>
          <p className="mt-2 max-w-3xl text-sm text-slate-400 sm:text-base">
            Treemap heatmap of parent common stocks, grouped by GICS industry and colored by
            market movement or average preferred current yield.
          </p>
        </section>

        <CommonStockTreemap />
      </main>
    </div>
  );
}
