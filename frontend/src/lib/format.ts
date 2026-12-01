// All number formatting in one place. The API already rounded (money 2 decimals, rates 4), so these only
// change how a number looks, never its value. null means "no value" (e.g. AOV with 0 orders): show "–", not 0.
export const NO_VALUE = "–";

const integer = new Intl.NumberFormat("en-US");
const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 2 });
const percent = new Intl.NumberFormat("en-US", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 });

type Num = number | null | undefined;

export const formatInt = (n: Num) => (n == null ? NO_VALUE : integer.format(n));
export const formatUSD = (n: Num) => (n == null ? NO_VALUE : usd.format(n));
/** A fraction from the API (0.0498) shown as a percentage ("4.98%"). */
export const formatPct = (fraction: Num) => (fraction == null ? NO_VALUE : percent.format(fraction));

/** "2026-11-29T13:32:30+00:00" -> "2026-11-29 13:32 UTC" */
export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return NO_VALUE;
  // Only reformat real ISO timestamps: Date() also "parses" text like "sometime in 2021" into a wrong date.
  const d = /^\d{4}-\d{2}-\d{2}T/.test(iso) ? new Date(iso) : null;
  return d && !Number.isNaN(d.getTime()) ? d.toISOString().slice(0, 16).replace("T", " ") + " UTC" : iso;
}

/** A difference of two rates (0.0243) in percentage points, with its sign ("+2.43 pp"). */
export const formatPp = (fraction: Num) =>
  fraction == null ? NO_VALUE : `${fraction > 0 ? "+" : fraction < 0 ? "−" : ""}${Math.abs(fraction * 100).toFixed(2)} pp`;
