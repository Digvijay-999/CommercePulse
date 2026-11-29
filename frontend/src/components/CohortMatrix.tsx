// Cohort heatmap: rows = month of first order, columns = months after it. Complete cells show the repeat rate
// on a light->dark blue scale. Incomplete cells (month not fully in the data yet) are hatched gray and say
// "not observable yet": the API sends null for them, and null must never turn into "0%".
import type { components } from "../api/schema";
import { formatInt, formatPct, NO_VALUE } from "../lib/format";

type Cell = components["schemas"]["CohortCell"];
export const NOT_OBSERVABLE = "not observable yet";

const monthName = (isoDate: string) =>
  new Date(`${isoDate}T00:00:00Z`).toLocaleString("en-US", { month: "short", year: "numeric", timeZone: "UTC" });

/** Blue step 1 (lowest rate on screen) .. 6 (highest), so small differences stay visible. */
function step(rate: number, min: number, max: number) {
  return max > min ? 1 + Math.round(((rate - min) / (max - min)) * 5) : 1;
}

export function CohortMatrix({ cells }: { cells: Cell[] }) {
  const cohorts = [...new Set(cells.map((c) => c.cohort_month))];
  const months = [...new Set(cells.map((c) => c.month_number))].sort((a, b) => a - b);
  const byKey = new Map(cells.map((c) => [`${c.cohort_month}|${c.month_number}`, c]));
  const rates = cells.flatMap((c) => (c.is_complete && c.repeat_rate != null ? [c.repeat_rate] : []));
  const [min, max] = [Math.min(...rates), Math.max(...rates)];

  return (
    <>
      <div className="table-wrap">
        <table className="cohorts"
          aria-label="Purchase cohorts: share of each first-order month's buyers who ordered again N months later">
          <thead>
            <tr>
              <th scope="col">First order in</th>
              <th scope="col" className="num">Buyers</th>
              {months.map((m) => <th scope="col" key={m} className="num">Month {m}</th>)}
            </tr>
          </thead>
          <tbody>
            {cohorts.map((cohort) => {
              const users = cells.find((c) => c.cohort_month === cohort)?.cohort_users;
              return (
                <tr key={cohort}>
                  <th scope="row">{monthName(cohort)}</th>
                  <td className="num">{formatInt(users)}</td>
                  {months.map((m) => {
                    const c = byKey.get(`${cohort}|${m}`);
                    if (!c) return <td key={m} className="cell">{NO_VALUE}</td>;
                    if (!c.is_complete) {
                      return <td key={m} className="cell incomplete" data-testid="cohort-cell"><span>{NOT_OBSERVABLE}</span></td>;
                    }
                    const s = c.repeat_rate == null ? 1 : step(c.repeat_rate, min, max);
                    return (
                      <td key={m} data-testid="cohort-cell"
                        className={`cell ${s >= 5 ? "light-text" : "dark-text"}`}
                        style={{ background: `var(--seq-${s})` }}
                        title={`${formatInt(c.repeat_buyers)} of ${formatInt(c.cohort_users)} buyers ordered again`}>
                        {formatPct(c.repeat_rate)}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="legend" aria-hidden="true">
        <span><i className="swatch" style={{ background: "var(--seq-1)" }} /> lowest rate shown</span>
        <span><i className="swatch" style={{ background: "var(--seq-6)" }} /> highest rate shown</span>
        <span><i className="swatch incomplete" /> {NOT_OBSERVABLE} (month not fully in the data, not 0%)</span>
      </div>
    </>
  );
}
