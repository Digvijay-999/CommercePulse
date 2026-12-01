// The layout around every page: header, navigation, filters, then the current page (<Outlet />).
import { Suspense } from "react";
import { NavLink, Outlet, useLocation, useSearchParams } from "react-router";
import { FilterBar } from "./components/FilterBar";
import { Header } from "./components/Header";
import { globalSearch } from "./lib/filters";

export const PAGES = [
  { path: "/", label: "Overview" },
  { path: "/funnel", label: "Funnel" },
  { path: "/cohorts", label: "Cohorts" },
  { path: "/products", label: "Products" },
  { path: "/channels", label: "Channels" },
  // These two always cover the whole dataset, so they get a note instead of the filter bar.
  { path: "/quality", label: "Data Quality & Source", ignoresFilters: true },
  { path: "/experiment", label: "Experiment", ignoresFilters: true },
];

export function App() {
  const [search] = useSearchParams();
  const { pathname } = useLocation();
  const path = pathname.replace(/\/+$/, "") || "/"; // "/quality/" renders the same page as "/quality"
  const ignoresFilters = PAGES.some((p) => p.path === path && p.ignoresFilters);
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
        {ignoresFilters ? (
          <p className="note">Filters don't apply to this page: it always covers the whole dataset.</p>
        ) : (
          <FilterBar />
        )}
        {/* Pages are lazy-loaded (main.tsx): show the same loading line as a Panel while a page's code downloads. */}
        <Suspense fallback={<p className="state" role="status">Loading…</p>}>
          <Outlet />
        </Suspense>
      </main>
    </>
  );
}
