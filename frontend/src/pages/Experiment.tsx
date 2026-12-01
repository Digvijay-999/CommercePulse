import { CartesianGrid, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis } from "recharts";
import { useApi } from "../api/useApi";
import { Panel } from "../components/Panel";
import { formatInt, formatPct, formatPp } from "../lib/format";
import { AXIS, GRID, TOOLTIP } from "./chartStyle";

export const EXPERIMENT_ID = "checkout_button_test";
const ARM_LABELS: Record<string, string> = { control: "Control (old button)", treatment: "Treatment (new button)" };

export function Experiment() {
  const query = useApi("/api/v1/experiments/{experiment_id}", { experiment_id: EXPERIMENT_ID });
  return (
    <>
      <h1>Experiment</h1>
      {/* Outside the Panel on purpose: shown even while loading or on an error. */}
      <div className="banner banner-synthetic" role="note">
        <p><strong>Synthetic demonstration.</strong> Generated A/B test data with a planted effect, not real customers.
          It is a separate dataset and never mixed into the other pages.</p>
      </div>
      <Panel title={`A/B test: ${EXPERIMENT_ID}`} unit="users, conversion in %, lift in percentage points (pp)" query={query}>
        {(d) => {
          const ci = d.confidence_interval;
          const lift = d.absolute_lift;
          const hasCi = lift != null && ci.lower != null && ci.upper != null;
          const [lo, hi] = [(ci.lower ?? 0) * 100, (ci.upper ?? 0) * 100];
          // Whisker = a line from lower to upper with short end caps, drawn as reference segments in data units.
          type Point = { x: number; y: number };
          const whisker: [Point, Point][] = hasCi ? [[{ x: lo, y: 0 }, { x: hi, y: 0 }], [{ x: lo, y: -0.25 }, { x: lo, y: 0.25 }],
            [{ x: hi, y: -0.25 }, { x: hi, y: 0.25 }]] : [];
          return (
            <>
              <dl className="kpis" aria-label="Experiment results">
                <div className="kpi"><dt>Absolute lift</dt><dd>{formatPp(lift)}</dd></div>
                <div className="kpi"><dt>Relative lift</dt><dd>{formatPct(d.relative_lift)}</dd></div>
                <div className="kpi"><dt>95% confidence interval</dt>
                  <dd>{formatPp(ci.lower)} to {formatPp(ci.upper)}</dd></div>
                <div className="kpi"><dt>Arms split (sample ratio)</dt>
                  <dd>{formatPct(d.sample_ratio.control_share)} / {formatPct(1 - d.sample_ratio.control_share)}
                    <span className="kpi-note">{d.sample_ratio.ok ? "About 50/50: OK" : "Not 50/50: don't trust these results"}</span></dd></div>
              </dl>

              <div className="table-wrap">
                <table aria-label="Experiment arms: users, conversions and conversion rate">
                  <thead>
                    <tr>
                      <th scope="col">Arm</th>
                      <th scope="col" className="num">Users</th>
                      <th scope="col" className="num">Conversions</th>
                      <th scope="col" className="num">Conversion rate</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.arms.map((a) => (
                      <tr key={a.variant}>
                        <th scope="row">{ARM_LABELS[a.variant] ?? a.variant}</th>
                        <td className="num">{formatInt(a.users)}</td>
                        <td className="num">{formatInt(a.conversions)}</td>
                        <td className="num">{formatPct(a.conversion_rate)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <h3>Difference (treatment − control) with its 95% confidence interval</h3>
              <div className="chart" style={{ height: 140 }} role="img"
                aria-label={`Dot at ${formatPp(lift)} with a whisker from ${formatPp(ci.lower)} to ${formatPp(ci.upper)}; a dashed line marks 0 (no difference).`}>
                <ResponsiveContainer>
                  <ScatterChart margin={{ top: 12, right: 24, bottom: 16, left: 24 }}>
                    <CartesianGrid {...GRID} vertical horizontal={false} />
                    <XAxis type="number" dataKey="lift" {...AXIS} unit=" pp" interval={0}
                      domain={[(min: number) => Math.min(0, Math.floor(min - 0.5)), (max: number) => Math.max(0, Math.ceil(max + 0.5))]}
                      label={{ value: "Difference in conversion rate (percentage points)", position: "insideBottom", offset: -10, fill: "var(--text-2)", fontSize: 12 }} />
                    <YAxis type="number" dataKey="y" hide domain={[-1, 1]} />
                    <ZAxis range={[120, 120]} /* dot size, area in px² */ />
                    <ReferenceLine x={0} stroke="var(--text-2)" strokeDasharray="4 4"
                      label={{ value: "0 = no difference", position: "insideTopLeft", fill: "var(--text-2)", fontSize: 12 }} />
                    <Tooltip {...TOOLTIP} cursor={false} content={({ active }) => active ? (
                      <div style={{ ...TOOLTIP.contentStyle, padding: "4px 8px" }}>Absolute lift {formatPp(lift)}, 95% CI {formatPp(ci.lower)} to {formatPp(ci.upper)}</div>
                    ) : null} />
                    {whisker.map((segment, i) => (
                      <ReferenceLine key={i} segment={segment} stroke="var(--series)" strokeWidth={2} ifOverflow="extendDomain" />
                    ))}
                    <Scatter data={hasCi ? [{ y: 0, lift: (lift ?? 0) * 100 }] : []} fill="var(--series)"
                      stroke="var(--surface)" strokeWidth={2} shape="circle" isAnimationActive={false} />
                  </ScatterChart>
                </ResponsiveContainer>
              </div>

              <div className="prose">
                <h3>How to read this</h3>
                <p>Users were split by a coin flip, so the two groups differ only in the button. That is why this
                  difference can be read as <em>caused</em> by the new button, which the observational pages can't claim.</p>
                <p><strong>What the interval means:</strong> it is the range of true lifts that fit this data. The method
                  behind it catches the true lift in about 95 of 100 repeats of the experiment. Here the whole interval is
                  {ci.lower != null && ci.lower > 0 ? " above 0, so the new button very likely helps" :
                    ci.upper != null && ci.upper < 0 ? " below 0, so the new button very likely hurts" :
                    " around 0, so we can't tell whether the button helps"}.
                  Values near the middle are more plausible than values near the ends.</p>
                <p><strong>What it doesn't mean:</strong> it is not a 95% chance that the true lift is inside this
                  particular interval (the true lift is fixed; this interval either caught it or not). It says nothing
                  about other pages, other times or other customers, and nothing about why the button works.</p>
                <p className="muted">Method: {d.method.name}. {d.method.formula}. p-value: {d.method.p_value}</p>
              </div>
            </>
          );
        }}
      </Panel>
    </>
  );
}
