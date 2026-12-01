// The layout around every page: header, navigation, filters, then the current page (<Outlet />).
import { Suspense } from "react";
import { NavLink, Outlet, useSearchParams } from "react-router";
import { FilterBar } from "./components/FilterBar";
import { Header } from "./components/Header";
import { globalSearch } from "./lib/filters";

export const PAGES = [
  { path: "/", label: "Overview" },
  { path: "/funnel", label: "Funnel" },
  { path: "/cohorts", label: "Cohorts" },
  { path: "/products", label: "Products" },
  { path: "/channels", label: "Channels" },
  { path: "/quality", label: "Data Quality & Source" },
  { path: "/experiment", label: "Experiment" },
];

export function App() {
  const [search] = useSearchParams();
  const keep = globalSearch(search); // links keep the global filters, so every page shows the same slice
  return (
    <>
      <Header />
      <nav className="site-nav" aria-label="Pages">
        {PAGES.map((p) => (
          <NavLink key={p.path} to={{ pathname: p.path, search: keep }} end>
            {p.label}
          </NavLink>
        ))}
      </nav>
      <main>
        <FilterBar />
        {/* Pages are lazy-loaded (main.tsx): show the same loading line as a Panel while a page's code downloads. */}
        <Suspense fallback={<p className="state" role="status">Loading…</p>}>
          <Outlet />
        </Suspense>
      </main>
    </>
  );
}
