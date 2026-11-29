// Always visible: which data source this is, the dates it covers, when it was built, and the metric version.
import { useApi } from "../api/useApi";
import { formatTimestamp } from "../lib/format";

export function Header() {
  const meta = useApi("/api/v1/metadata");
  const m = meta.data;
  return (
    <header className="site-header">
      <div className="brand">CommercePulse</div>
      {meta.isError ? (
        <p className="meta error" role="alert">Source unknown: {meta.error.message}</p>
      ) : (
        <dl className="meta" aria-busy={meta.isPending}>
          <div>
            <dt>Source</dt>
            <dd><span className="badge">{m?.source ?? "…"}</span></dd>
          </div>
          <div>
            <dt>Coverage</dt>
            <dd>{m ? `${m.coverage_start} to ${m.coverage_end}` : "…"}</dd>
          </div>
          <div>
            <dt>Last refresh</dt>
            <dd>{m ? formatTimestamp(m.last_refresh) : "…"}</dd>
          </div>
          <div>
            <dt>Metric version</dt>
            <dd>{m?.metric_version ?? "…"}</dd>
          </div>
        </dl>
      )}
    </header>
  );
}
