// One KPI: label, value, and an (i) button whose tooltip shows on hover AND keyboard focus.
// aria-describedby lets a screen reader read the definition too.
import { useId } from "react";

export function KpiCard({ label, value, definition }: { label: string; value: string; definition: string }) {
  const id = useId();
  return (
    <div className="kpi">
      <dt>
        {label}
        <span className="tip">
          <button type="button" aria-label={`What is ${label}?`} aria-describedby={id}
            onKeyDown={(e) => e.key === "Escape" && e.currentTarget.blur()}>i</button>
          <span role="tooltip" id={id}>{definition}</span>
        </span>
      </dt>
      <dd>{value}</dd>
    </div>
  );
}
