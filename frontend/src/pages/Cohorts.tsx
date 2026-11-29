import { useApi } from "../api/useApi";
import { CohortMatrix } from "../components/CohortMatrix";
import { Panel } from "../components/Panel";

export function Cohorts() {
  const query = useApi("/api/v1/cohorts");
  return (
    <>
      <h1>Cohorts</h1>
      <Panel title="Repeat purchase by first-order month" unit="% of the cohort's buyers ordering again in month N"
        query={query} isEmpty={(d) => d.cells.length === 0}>
        {({ cells }) => <CohortMatrix cells={cells} />}
      </Panel>
      <p className="note">
        Buyers are grouped by the month of their first order. Month 1 is the month after it, and so on. A month only
        gets a rate once its last day is inside the data. Later months are <strong>not observable yet</strong>: they
        are hatched and have no number, because nobody can know yet how many will buy. The date filter picks which
        cohorts to show. Device and channel are those of each buyer's first order.
      </p>
    </>
  );
}
