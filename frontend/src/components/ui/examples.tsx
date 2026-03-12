import {
  Badge,
  Button,
  Card,
  EmptyState,
  FormField,
  Input,
  SectionHeading,
  Select,
  Skeleton,
  StatDisplay,
  Table,
  Textarea,
} from "@/components/ui";

export function UiPatternExamples() {
  return (
    <div className="ds-page ds-container space-y-6">
      <SectionHeading
        heading="Track 6A UI Primitive Examples"
        subtitle="Internal reference only (not wired into feature pages)."
        action={<Button variant="secondary" size="sm">Action</Button>}
      />

      <Card
        variant="default"
        header={<h3 className="ds-h4">Card Variants</h3>}
        footer={<span className="ds-caption">Footer content</span>}
      >
        <div className="flex flex-wrap gap-2">
          <Badge variant="status">Status</Badge>
          <Badge variant="category">Category</Badge>
          <Badge variant="ticker">PST</Badge>
          <Badge variant="gain">+1.42%</Badge>
          <Badge variant="loss">-0.82%</Badge>
          <Badge variant="neutral">0.00%</Badge>
        </div>
      </Card>

      <div className="grid gap-4 sm:grid-cols-2">
        <Card variant="elevated">
          <StatDisplay label="Yield" value="6.14%" delta="+0.23%" trend="gain" />
        </Card>
        <Card variant="interactive">
          <StatDisplay label="Spread" value="145 bps" delta="-5 bps" trend="loss" />
        </Card>
      </div>

      <Card header={<h3 className="ds-h4">Button States</h3>}>
        <div className="flex flex-wrap gap-2">
          <Button variant="primary">Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="danger">Danger</Button>
          <Button variant="ghost">Ghost</Button>
          <Button loading>Loading</Button>
        </div>
      </Card>

      <Card header={<h3 className="ds-h4">Form Controls</h3>}>
        <div className="grid gap-3">
          <FormField label="Ticker" helpText="Use preferred symbol format." required>
            <Input placeholder="PFFD" />
          </FormField>
          <FormField label="Watchlist">
            <Select defaultValue="">
              <option value="" disabled>
                Select one
              </option>
              <option value="income">Income Focus</option>
              <option value="defensive">Defensive</option>
            </Select>
          </FormField>
          <FormField label="Notes" error="Example validation error text.">
            <Textarea placeholder="Enter notes..." />
          </FormField>
        </div>
      </Card>

      <Card header={<h3 className="ds-h4">Non-AG Table Pattern</h3>}>
        <Table density="default" striped hoverable>
          <Table.Table>
            <Table.Head>
              <tr>
                <Table.HeaderCell>Symbol</Table.HeaderCell>
                <Table.HeaderCell>Coupon</Table.HeaderCell>
                <Table.HeaderCell>Yield</Table.HeaderCell>
                <Table.HeaderCell>Trend</Table.HeaderCell>
              </tr>
            </Table.Head>
            <Table.Body>
              <Table.Row>
                <Table.Cell>PSA-A</Table.Cell>
                <Table.Cell>5.00%</Table.Cell>
                <Table.Cell>6.10%</Table.Cell>
                <Table.Cell className="text-[var(--ds-financial-gain)]">Up</Table.Cell>
              </Table.Row>
              <Table.EmptyRow colSpan={4} message="No additional rows." />
            </Table.Body>
          </Table.Table>
        </Table>
      </Card>

      <EmptyState
        heading="No alerts configured"
        message="Create your first alert to monitor spreads and call risk."
        action={<Button size="sm">Create alert</Button>}
      />

      <Card header={<h3 className="ds-h4">Skeleton Presets</h3>}>
        <div className="grid gap-4 sm:grid-cols-3">
          <Skeleton.Card />
          <Skeleton.Stat />
          <Skeleton.TableRow columns={4} />
        </div>
      </Card>
    </div>
  );
}

export default UiPatternExamples;
