import { Card, PageHeader, PageShell } from "@/components/ui";
import CommonStockTreemap from "@/components/maps/CommonStockTreemap";

export default function MapsPage() {
  return (
    <PageShell variant="detail">
      <PageHeader
        title="Maps"
        subtitle="Treemap heatmap of parent common stocks, grouped by GICS industry and colored by market movement or average preferred current yield."
      />
      <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-300 md:hidden">
        The treemap visualization is optimized for desktop. On mobile, use horizontal scroll or
        switch to desktop view for the best experience.
      </div>
      <Card className="mb-6 overflow-x-auto">
        <div className="min-w-[640px]">
          <CommonStockTreemap />
        </div>
      </Card>
    </PageShell>
  );
}
