import { Card, PageHeader, PageShell } from "@/components/ui";
import CommonStockTreemap from "@/components/maps/CommonStockTreemap";

export default function MapsPage() {
  return (
    <PageShell variant="detail">
      <PageHeader
        title="Maps"
        subtitle="Treemap heatmap of parent common stocks, grouped by GICS industry and colored by market movement or average preferred current yield."
      />
      <Card className="mb-6">
        <CommonStockTreemap />
      </Card>
    </PageShell>
  );
}
