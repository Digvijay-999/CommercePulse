// Shared Recharts styling: quiet grid and axes, so the data mark stands out. Colors are CSS variables
// (see index.css), so charts follow light/dark mode.
export const AXIS = { stroke: "var(--border)", tick: { fill: "var(--text-2)", fontSize: 12 } };
export const GRID = { stroke: "var(--grid)", vertical: false };
export const TOOLTIP = {
  contentStyle: { background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 6, color: "var(--text)" },
  labelStyle: { color: "var(--text-2)" },
  cursor: { fill: "var(--grid)", stroke: "var(--border)" },
};
