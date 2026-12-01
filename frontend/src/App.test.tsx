import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { App } from "./App";

vi.mock("./components/Header", () => ({ Header: () => null }));
vi.mock("./components/FilterBar", () => ({ FilterBar: () => <form aria-label="Filters" /> }));

function renderAt(path: string) {
  render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="*" element={<App />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe("App layout", () => {
  it.each(["/", "/funnel", "/products"])("shows the filter bar on %s", (path) => {
    renderAt(path);
    expect(screen.getByRole("form", { name: "Filters" })).toBeInTheDocument();
    expect(screen.queryByText(/Filters don't apply/)).not.toBeInTheDocument();
  });

  it.each(["/experiment", "/quality", "/quality/"])("replaces the filter bar with a note on %s", (path) => {
    renderAt(path);
    expect(screen.queryByRole("form", { name: "Filters" })).not.toBeInTheDocument();
    expect(screen.getByText(/Filters don't apply to this page/)).toBeInTheDocument();
  });
});
