import test from "node:test";
import assert from "node:assert/strict";

import {
  formatEconomicChange,
  formatEconomicChangePct,
  formatEconomicValue,
  isPrimaryEconomicCountry,
} from "./economicCalendar.ts";

test("detects US and USA as primary economic countries", () => {
  assert.equal(isPrimaryEconomicCountry("US"), true);
  assert.equal(isPrimaryEconomicCountry("usa"), true);
  assert.equal(isPrimaryEconomicCountry("CA"), false);
  assert.equal(isPrimaryEconomicCountry(null), false);
});

test("formats economic values with compact numeric precision", () => {
  assert.equal(formatEconomicValue(null), "—");
  assert.equal(formatEconomicValue(1234.56789), "1,234.5679");
});

test("formats economic change values with sign-aware styling metadata", () => {
  assert.deepEqual(formatEconomicChange(2.5), {
    text: "+2.5000",
    cls: "text-[var(--ds-financial-gain)]",
  });
  assert.deepEqual(formatEconomicChange(-1.25), {
    text: "-1.2500",
    cls: "text-[var(--ds-financial-loss)]",
  });
});

test("formats economic change percentages with sign-aware styling metadata", () => {
  assert.deepEqual(formatEconomicChangePct(10), {
    text: "+10.00%",
    cls: "text-[var(--ds-financial-gain)]",
  });
  assert.deepEqual(formatEconomicChangePct(null), {
    text: "—",
    cls: "text-[var(--ds-text-muted)]",
  });
});
