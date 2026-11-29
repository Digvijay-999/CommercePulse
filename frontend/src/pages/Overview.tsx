import { useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api/useApi";
import { KpiCard } from "../components/KpiCard";
import { Panel } from "../components/Panel";
import { DEFINITIONS } from "../lib/definitions";
import { formatInt, formatPct, formatUSD } from "../lib/format";
import { AXIS, GRID, TOOLTIP } from "./chartStyle";

// One measure at a time: sessions (~700/day) and revenue (~$1,000s/day) on one axis would hide each other.
const MEASURES = {
  sessions: { label: "Sessions", unit: "sessions per day", format: formatInt },
  orders: { label: "Orders", unit: "orders per day (order date)", format: formatInt },
  revenue: { label: "Revenue", unit: "USD per day (order date)", format: formatUSD },
  session_conversion_rate: { label: "Session conversion rate", unit: "% of the day's sessions", format: formatPct },
} as const;
type Measure = keyof typeof MEASURES;

export function Overview() {
  const query = useApi("/api/v1/overview");
  const [measure, setMeasure] = useState<Measure>("sessions");
  const m = MEASURES[measure];

  return (
    <>
      <h1>Overview</h1>
      <Panel title="Key figures" unit="totals for the selected filters" query={query}>
        {({ kpis }) => (
          <dl className="kpis" aria-label="Key figures">
            <KpiCard label="Sessions" value={formatInt(kpis.sessions)} definition={DEFINITIONS.sessions} />
            <KpiCard label="Users" value={formatInt(kpis.users)} definition={DEFINITIONS.users} />
            <KpiCard label="Orders" value={formatInt(kpis.orders)} definition={DEFINITIONS.orders} />
            <KpiCard label="Revenue" value={formatUSD(kpis.revenue)} definition={DEFINITIONS.revenue} />
            <KpiCard label="Average order value" value={formatUSD(kpis.average_order_value)}
              definition={DEFINITIONS.average_order_value} />
            <KpiCard label="Session conversion rate" value={formatPct(kpis.session_conversion_rate)}
              definition={DEFINITIONS.session_conversion_rate} />
          </dl>
        )}
      </Panel>

      <Panel title={`Daily trend: ${m.label}`} unit={m.unit} query={query}
        isEmpty={(d) => d.kpis.sessions === 0 && d.kpis.orders === 0}>
        {({ daily_trend, filters }) => (
          <>
            <label className="field" style={{ marginBottom: "0.5rem", maxWidth: "16rem" }}>
              Measure
              <select value={measure} onChange={(e) => setMeasure(e.target.value as Measure)}>
                {Object.entries(MEASURES).map(([key, v]) => <option key={key} value={key}>{v.label}</option>)}
              </select>
            </label>
            <div className="chart" role="img"
              aria-label={`Line chart of daily ${m.label.toLowerCase()} from ${filters.start_date} to ${filters.end_date}, one point per day.`}>
              <ResponsiveContainer>
                <LineChart data={daily_trend} margin={{ top: 8, right: 16, bottom: 0, left: 8 }}>
                  <CartesianGrid {...GRID} />
                  <XAxis dataKey="report_date" {...AXIS} minTickGap={40} />
                  <YAxis {...AXIS} width={80} tickFormatter={(v: number) => m.format(v)} />
                  <Tooltip {...TOOLTIP} formatter={(v) => [m.format(v as number | null), m.label]} />
                  <Line type="monotone" dataKey={measure} stroke="var(--series)" strokeWidth={2} dot={false}
                    connectNulls={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </>
        )}
      </Panel>
    </>
  );
}
