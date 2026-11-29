import { useApi } from "../api/useApi";
import { Panel } from "../components/Panel";

export function Experiment() {
  const query = useApi("/api/v1/experiments/{experiment_id}", { experiment_id: "checkout_test" });
  return (
    <>
      <h1>Experiment</h1>
      <Panel title="Synthetic A/B test" query={query}>
        {(d) => (
          <div className="banner" role="status">
            <p><strong>Results arrive in Phase 6.</strong></p>
            <p className="muted">API status: <code>{d.status}</code>: {d.message}</p>
          </div>
        )}
      </Panel>
    </>
  );
}
