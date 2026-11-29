import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api/useApi";
import { Panel } from "../components/Panel";
import { formatInt, formatPct, formatUSD } from "../lib/format";
import { AXIS, GRID, TOOLTIP } from "./chartStyle";

export function Channels() {
  const query = useApi("/api/v1/channels");
  const isEmpty = (d: { channels: unknown[] }) => d.channels.length === 0;
  return (
    <>
      <h1>Channels</h1>
      <Panel title="Channel performance" unit="sessions by session date; orders and revenue (USD) by order date"
        query={query} isEmpty={isEmpty}>
        {({ channels }) => (
          <div className="table-wrap">
            <table aria-label="Channel performance: sessions, orders, revenue, conversion rate and average order value per channel">
              <thead>
                <tr>
                  <th scope="col">Channel</th>
                  <th scope="col" className="num">Sessions</th>
                  <th scope="col" className="num">Orders</th>
                  <th scope="col" className="num">Revenue (USD)</th>
                  <th scope="col" className="num">Session conversion</th>
                  <th scope="col" className="num">AOV (USD)</th>
                </tr>
              </thead>
              <tbody>
                {channels.map((c) => (
                  <tr key={c.channel}>
                    <th scope="row">{c.channel}</th>
                    <td className="num">{formatInt(c.sessions)}</td>
                    <td className="num">{formatInt(c.orders)}</td>
                    <td className="num">{formatUSD(c.revenue)}</td>
                    <td className="num">{formatPct(c.session_conversion_rate)}</td>
                    <td className="num">{formatUSD(c.average_order_value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title="Revenue by channel" unit="USD" query={query} isEmpty={isEmpty}>
        {({ channels }) => (
          <div className="chart" role="img"
            aria-label={`Bar chart of revenue by channel: ${channels.map((c) => `${c.channel} ${formatUSD(c.revenue)}`).join(", ")}.`}>
            <ResponsiveContainer>
              <BarChart data={channels} layout="vertical" margin={{ top: 0, right: 24, bottom: 0, left: 8 }}>
                <CartesianGrid {...GRID} vertical horizontal={false} />
                <XAxis type="number" {...AXIS} tickFormatter={(v: number) => formatUSD(v).replace(/\.00$/, "")} />
                <YAxis type="category" dataKey="channel" {...AXIS} width={110} />
                <Tooltip {...TOOLTIP} formatter={(v) => [formatUSD(v as number), "Revenue"]} />
                <Bar dataKey="revenue" fill="var(--series)" radius={[0, 4, 4, 0]} maxBarSize={28} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Panel>
    </>
  );
}
