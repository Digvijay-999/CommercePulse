// Short KPI definitions for the tooltips, copied from docs/metric-definitions.md.
// definitions.test.ts fails when the docs' metric_version moves on: then re-read the docs, update these
// texts and this version together.
export const DEFINITIONS_VERSION = "1.2.0";

export const DEFINITIONS = {
  sessions: "Distinct valid (user_id, session_id) pairs, counted once on the date the session started.",
  users: "Distinct user_id values with at least one valid session in the filters (visitors, not buyers). Counted over the whole range, so users per month don't add up.",
  orders: "Distinct orders (by transaction_id; a purchase without one gets a fallback id). Counted on the order date.",
  revenue: "Sum of order-level purchase revenue in USD, one value per order, on the order date. Never added to item revenue.",
  average_order_value: "Revenue ÷ orders, both summed over the filters first. Empty (–) when there are no orders.",
  session_conversion_rate: "Sessions with at least one purchase ÷ all sessions, both summed first. Doesn't check funnel order.",
} as const;
