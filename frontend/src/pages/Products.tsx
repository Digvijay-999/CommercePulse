import type { components } from "../api/schema";
import { useApi } from "../api/useApi";
import { Panel } from "../components/Panel";
import { useUrlParams } from "../lib/filters";
import { formatInt, formatUSD } from "../lib/format";

type SortKey = components["schemas"]["ProductSort"];
const COLUMNS: { key: SortKey; label: string; numeric?: boolean }[] = [
  { key: "item_id", label: "Product id" },
  { key: "item_name", label: "Name" },
  { key: "item_category", label: "Category" },
  { key: "units_sold", label: "Units sold", numeric: true },
  { key: "revenue", label: "Item revenue (USD)", numeric: true },
];

export function Products() {
  const query = useApi("/api/v1/products", {}, true);
  const meta = useApi("/api/v1/metadata");
  const { get, set } = useUrlParams();

  return (
    <>
      <h1>Products</h1>
      <div className="filters">
        <label>
          Category (products only)
          <select value={get("category")} onChange={(e) => set({ category: e.target.value })}>
            <option value="">All categories</option>
            {meta.data?.allowed_values.categories.map((c) => <option key={c}>{c}</option>)}
          </select>
        </label>
      </div>
      <Panel title="Products" unit="units and item revenue (USD) of purchased items, by order date" query={query}
        isEmpty={(d) => d.items.length === 0}>
        {(d) => {
          // The API's answer says how it sorted, so the arrows always match the rows.
          const sortBy = (key: SortKey) =>
            set({
              sort: key,
              order: d.sort === key ? (d.order === "desc" ? "asc" : "desc") : key === "revenue" || key === "units_sold" ? "desc" : "asc",
            });
          return (
            <>
              <div className="table-wrap">
                <table aria-label={`Products, sorted by ${d.sort} ${d.order === "asc" ? "ascending" : "descending"}`}>
                  <thead>
                    <tr>
                      {COLUMNS.map((c) => {
                        const active = d.sort === c.key;
                        return (
                          <th key={c.key} scope="col" className={c.numeric ? "num" : undefined}
                            aria-sort={active ? (d.order === "asc" ? "ascending" : "descending") : "none"}>
                            <button type="button" onClick={() => sortBy(c.key)}>
                              {c.label} {active ? (d.order === "asc" ? "▲" : "▼") : <span className="muted">↕</span>}
                            </button>
                          </th>
                        );
                      })}
                    </tr>
                  </thead>
                  <tbody>
                    {d.items.map((p) => (
                      <tr key={p.item_id}>
                        <td>{p.item_id}</td>
                        <td>{p.item_name}</td>
                        <td>{p.item_category}</td>
                        <td className="num">{formatInt(p.units_sold)}</td>
                        <td className="num">{formatUSD(p.revenue)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <nav className="pager" aria-label="Product pages">
                <button type="button" disabled={d.page <= 1 || query.isPlaceholderData} onClick={() => set({ page: String(d.page - 1) })}>
                  Previous
                </button>
                <span aria-live="polite">
                  Page {d.page} of {d.total_pages} ({formatInt(d.total_items)} products)
                </span>
                <button type="button" disabled={d.page >= d.total_pages || query.isPlaceholderData} onClick={() => set({ page: String(d.page + 1) })}>
                  Next
                </button>
              </nav>
            </>
          );
        }}
      </Panel>
    </>
  );
}
