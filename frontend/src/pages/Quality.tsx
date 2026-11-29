import { useApi } from "../api/useApi";
import { Panel } from "../components/Panel";
import { formatInt, formatTimestamp, formatUSD, NO_VALUE } from "../lib/format";

const ICON: Record<string, string> = { pass: "✓", warn: "⚠", fail: "✗" };

export function Quality() {
  const quality = useApi("/api/v1/quality");
  const meta = useApi("/api/v1/metadata");
  return (
    <>
      <h1>Data Quality &amp; Source</h1>
      <p className="note">These checks always cover the whole warehouse: the filters above don't apply to this page.</p>

      <Panel title="Source" query={meta}>
        {(m) => (
          <dl className="kpis" aria-label="Source details">
            <div className="kpi"><dt>Source</dt><dd style={{ fontSize: "1rem" }}><span className="badge">{m.source}</span></dd></div>
            <div className="kpi"><dt>Date coverage</dt><dd style={{ fontSize: "1rem" }}>{m.coverage_start} to {m.coverage_end}</dd></div>
            <div className="kpi"><dt>Last refresh</dt><dd style={{ fontSize: "1rem" }}>{formatTimestamp(m.last_refresh)}</dd></div>
            <div className="kpi"><dt>Generator seed</dt><dd style={{ fontSize: "1rem" }}>{m.seed ?? NO_VALUE}</dd></div>
            <div className="kpi"><dt>Metric version</dt><dd style={{ fontSize: "1rem" }}>{m.metric_version}</dd></div>
            <div className="kpi"><dt>Devices</dt><dd style={{ fontSize: "0.9rem" }}>{m.allowed_values.devices.join(", ")}</dd></div>
            <div className="kpi"><dt>Channels</dt><dd style={{ fontSize: "0.9rem" }}>{m.allowed_values.channels.join(", ")}</dd></div>
            <div className="kpi"><dt>Product categories</dt><dd style={{ fontSize: "0.9rem" }}>{m.allowed_values.categories.join(", ")}</dd></div>
          </dl>
        )}
      </Panel>

      <section className="panel" aria-labelledby="planted">
        <h2 id="planted">Why some rows are "bad" on purpose</h2>
        <p>
          The synthetic generator plants a known number of invalid rows (duplicates, missing ids, an unknown event
          name, purchases without a transaction id, negative prices) and a few sessions whose funnel steps are out of
          order. It writes how many of each into <code>manifest.json</code>.
        </p>
        <p>
          The pipeline keeps them in staging and counts them here instead of hiding them. <strong>Expected</strong>{" "}
          is what the manifest says was planted; <strong>Rows affected</strong> is what the pipeline found. For a
          tolerated check, "warn" means "found exactly as planted". <strong>Structural</strong> checks look for bugs in
          our own pipeline and must find 0. Any mismatch is "fail", and <code>dbt build</code> stops.
        </p>
      </section>

      <Panel title="Quality checks" unit="rows (or sessions) per check; revenue in USD" query={quality}
        isEmpty={(d) => d.checks.length === 0}>
        {({ checks }) => (
          <div className="table-wrap">
            <table aria-label="Quality checks: type, severity, rows affected, expected rows and status">
              <thead>
                <tr>
                  <th scope="col">Check</th>
                  <th scope="col">Type</th>
                  <th scope="col">Severity</th>
                  <th scope="col" className="num">Rows affected</th>
                  <th scope="col" className="num">Expected</th>
                  <th scope="col" className="num">Revenue affected</th>
                  <th scope="col">Status</th>
                  <th scope="col">What it means</th>
                </tr>
              </thead>
              <tbody>
                {checks.map((c) => (
                  <tr key={c.check_name}>
                    <th scope="row"><code>{c.check_name}</code></th>
                    <td>{c.check_type}</td>
                    <td>{c.severity}</td>
                    <td className="num">{formatInt(c.rows_affected)}</td>
                    <td className="num">{c.expected_count == null ? "unknown" : formatInt(c.expected_count)}</td>
                    <td className="num">{formatUSD(c.revenue_affected)}</td>
                    <td><span className={`status ${c.status}`}>{ICON[c.status] ?? ""} {c.status}</span></td>
                    <td className="muted" style={{ fontSize: "0.8rem" }}>{c.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  );
}
