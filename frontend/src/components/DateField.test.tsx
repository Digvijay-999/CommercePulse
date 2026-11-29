import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DateField } from "./DateField";

describe("DateField: only valid dates reach the URL (anything else would be a 422)", () => {
  it("ignores half-typed, out-of-range and empty dates, commits valid ones", () => {
    const onCommit = vi.fn();
    render(<DateField label="Start date" value="2026-06-01" min="2026-05-01" max="2026-10-27" onCommit={onCommit} />);
    const input = screen.getByLabelText("Start date");

    for (const bad of ["0002-06-01", "2025-12-31", "2026-10-28", ""]) fireEvent.change(input, { target: { value: bad } });
    expect(onCommit).not.toHaveBeenCalled();

    fireEvent.change(input, { target: { value: "2026-07-15" } });
    expect(onCommit).toHaveBeenCalledExactlyOnceWith("2026-07-15");
  });

  it("puts the last valid date back when you leave the box", () => {
    render(<DateField label="End date" value="2026-06-30" min="2026-05-01" max="2026-10-27" onCommit={() => {}} />);
    const input = screen.getByLabelText("End date");
    fireEvent.change(input, { target: { value: "2027-01-01" } });
    expect(input).toHaveAttribute("aria-invalid", "true");
    fireEvent.blur(input);
    expect(input).toHaveValue("2026-06-30");
    expect(input).toHaveAttribute("aria-invalid", "false");
  });
});
