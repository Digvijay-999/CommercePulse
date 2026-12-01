import { describe, expect, it } from "vitest";
import { formatInt, formatPct, formatPp, formatTimestamp, formatUSD, NO_VALUE } from "./format";

describe("formatting", () => {
  it("integers get thousands separators", () => {
    expect(formatInt(120000)).toBe("120,000");
    expect(formatInt(0)).toBe("0");
  });

  it("money is USD with exactly 2 decimals", () => {
    expect(formatUSD(434707.46)).toBe("$434,707.46");
    expect(formatUSD(94.5)).toBe("$94.50");
    expect(formatUSD(0)).toBe("$0.00");
  });

  it("rates are fractions from the API, shown as percentages with 2 decimals", () => {
    expect(formatPct(0.0383)).toBe("3.83%");
    expect(formatPct(0.6218)).toBe("62.18%");
    expect(formatPct(1)).toBe("100.00%");
    expect(formatPct(0)).toBe("0.00%"); // a real zero stays a zero
  });

  it("null means 'no value' and is never shown as 0", () => {
    for (const f of [formatInt, formatUSD, formatPct]) {
      expect(f(null)).toBe(NO_VALUE);
      expect(f(undefined)).toBe(NO_VALUE);
    }
  });

  it("timestamps are shown in UTC", () => {
    expect(formatTimestamp("2026-11-29T13:32:30+00:00")).toBe("2026-11-29 13:32 UTC");
    expect(formatTimestamp(null)).toBe(NO_VALUE);
    expect(formatTimestamp("sometime in 2021")).toBe("sometime in 2021"); // unparseable: shown as given, no crash
  });
});

it("formats rate differences in signed percentage points", () => {
  expect(formatPp(0.0243)).toBe("+2.43 pp");
  expect(formatPp(-0.004)).toBe("−0.40 pp");
  expect(formatPp(0)).toBe("0.00 pp");
  expect(formatPp(null)).toBe(NO_VALUE);
});
