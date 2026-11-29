import { render, screen } from "@testing-library/react";
import type { UseQueryResult } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import { ApiError, errorMessage } from "../api/client";
import { Panel } from "./Panel";

// Just the fields Panel reads from a TanStack Query result.
const fake = (q: object) => q as UseQueryResult<{ n: number }>;

describe("Panel states", () => {
  it("503 says the data is refreshing", () => {
    const error = new ApiError(errorMessage(503), 503, "Warehouse not found");
    render(<Panel title="T" query={fake({ isPending: false, isError: true, error })}>{() => "data"}</Panel>);
    expect(screen.getByRole("alert")).toHaveTextContent("Data is refreshing, try again shortly.");
  });

  it("shows loading, empty and data states", () => {
    const { rerender } = render(<Panel title="T" query={fake({ isPending: true })}>{() => "data"}</Panel>);
    expect(screen.getByRole("status")).toHaveTextContent("Loading");

    const empty = fake({ isPending: false, isError: false, data: { n: 0 } });
    rerender(<Panel title="T" query={empty} isEmpty={(d) => d.n === 0}>{() => "data"}</Panel>);
    expect(screen.getByText(/No data for these filters/)).toBeInTheDocument();

    const full = fake({ isPending: false, isError: false, data: { n: 3 } });
    rerender(<Panel title="T" query={full} isEmpty={(d) => d.n === 0}>{(d) => `n=${d.n}`}</Panel>);
    expect(screen.getByText("n=3")).toBeInTheDocument();
  });
});
