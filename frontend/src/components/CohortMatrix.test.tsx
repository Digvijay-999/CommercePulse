import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CohortMatrix, NOT_OBSERVABLE } from "./CohortMatrix";

// Same shape as the API: incomplete cells have repeat_buyers and repeat_rate = null.
const cells = [
  { cohort_month: "2026-08-01", month_number: 1, cohort_users: 643, is_complete: true, repeat_buyers: 42, repeat_rate: 0.0653 },
  { cohort_month: "2026-08-01", month_number: 2, cohort_users: 643, is_complete: true, repeat_buyers: 0, repeat_rate: 0 },
  { cohort_month: "2026-08-01", month_number: 3, cohort_users: 643, is_complete: false, repeat_buyers: null, repeat_rate: null },
  // A broken payload (incomplete but with a 0 rate) must still show as incomplete, never as 0%.
  { cohort_month: "2026-08-01", month_number: 4, cohort_users: 643, is_complete: false, repeat_buyers: 0, repeat_rate: 0 },
];

describe("CohortMatrix", () => {
  it("never renders an incomplete cell as 0%", () => {
    render(<CohortMatrix cells={cells} />);
    const [m1, m2, m3, m4] = screen.getAllByTestId("cohort-cell");
    for (const cell of [m3!, m4!]) {
      expect(cell).toHaveTextContent(NOT_OBSERVABLE);
      expect(cell).not.toHaveTextContent(/\d/); // no number at all, so no 0%
      expect(cell).toHaveClass("incomplete"); // hatched
    }
    expect(m1).toHaveTextContent("6.53%");
    expect(m2).toHaveTextContent("0.00%"); // a complete month with no repeat buyers IS a real 0%
    expect(m2).not.toHaveClass("incomplete");
  });

  it("explains the hatching in the legend", () => {
    render(<CohortMatrix cells={cells} />);
    expect(screen.getByText(/not fully in the data, not 0%/)).toBeInTheDocument();
  });
});
