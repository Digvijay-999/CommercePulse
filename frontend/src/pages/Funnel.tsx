import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { useApi } from "../api/useApi";
import { Panel } from "../components/Panel";
import { formatInt, formatPct } from "../lib/format";
import { AXIS, GRID, TOOLTIP } from "./chartStyle";

const LABELS: Record<string, string> = {
  view_item: "1. Viewed a product",
  add_to_cart: "2. Added to cart",
  begin_checkout: "3. Began checkout",
  purchase: "4. Purchased",
};

export function Funnel() {
  const query = useApi("/api/v1/funnel");
  const isEmpty = (d: { sessions: number }) => d.sessions === 0;
  return (
    <>
      <h1>Funnel</h1>
      <Panel title="Funnel steps" unit="sessions (by session date) and step rates in %" query={query} isEmpty={isEmpty}>
        {({ sessions, steps }) => (
          <>
            <p className="muted">{formatInt(sessions)} sessions in the selected filters.</p>
            <div className="table-wrap">
              <table aria-label="Funnel steps: sessions reaching each step and step rates">
                <thead>
                  <tr>
                    <th scope="col">Step</th>
                    <th scope="col" className="num">Sessions reached</th>
                    <th scope="col" className="num">% of all sessions</th>
                    <th scope="col" className="num">% of previous step</th>
                  </tr>
                </thead>
                <tbody>
                  {steps.map((s) => (
                    <tr key={s.step}>
                      <th scope="row">{LABELS[s.step] ?? s.step}</th>
                      <td className="num">{formatInt(s.sessions_reached)}</td>
                      <td className="num">{formatPct(s.rate_of_sessions)}</td>
                      <td className="num">{formatPct(s.rate_from_previous_step)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Panel>

      <Panel title="Sessions reaching each step" unit="sessions" query={query} isEmpty={isEmpty}>
        {({ steps }) => (
          <div className="chart" role="img"
            aria-label={`Bar chart of sessions reaching each funnel step: ${steps.map((s) => `${LABELS[s.step] ?? s.step} ${formatInt(s.sessions_reached)}`).join(", ")}.`}>
            <ResponsiveContainer>
              <BarChart data={steps.map((s) => ({ ...s, label: LABELS[s.step] ?? s.step }))}
                margin={{ top: 8, right: 16, bottom: 0, left: 8 }}>
                <CartesianGrid {...GRID} />
                <XAxis dataKey="label" {...AXIS} />
                <YAxis {...AXIS} width={70} tickFormatter={(v: number) => formatInt(v)} />
                <Tooltip {...TOOLTIP} formatter={(v) => [formatInt(v as number), "Sessions reached"]} />
                <Bar dataKey="sessions_reached" fill="var(--series)" radius={[4, 4, 0, 0]} maxBarSize={80}
                  isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Panel>

      <p className="note">
        <strong>Why "Purchased" can be a little lower than orders or converted sessions:</strong> a step only counts
        if it happens strictly after the previous one in the same session. A few sessions did their steps out of
        order (for example checkout before add-to-cart). Their purchase is real, so it counts as an order and a
        converted session, but it doesn't complete this strict funnel. The Data Quality page shows the gap as{" "}
        <code>funnel_purchase_gap</code>.
      </p>
    </>
  );
}
