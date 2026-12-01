import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Experiment } from "./Experiment";

const state = vi.hoisted(() => ({ query: {} as object }));
vi.mock("../api/useApi", () => ({ useApi: () => state.query }));

const DATA = {
  source: "synthetic", metric_version: "1.2.0", experiment_id: "checkout_button_test", synthetic_demonstration: true,
  arms: [
    { variant: "control", users: 9965, conversions: 969, conversion_rate: 0.0972 },
    { variant: "treatment", users: 10035, conversions: 1220, conversion_rate: 0.1216 },
  ],
  absolute_lift: 0.0243, relative_lift: 0.2502, standard_error: 0.00441,
  confidence_interval: { level: 0.95, lower: 0.0157, upper: 0.033 },
  sample_ratio: { control_share: 0.4983, z: -0.49, ok: true },
  method: { name: "Two-proportion …", confidence_level: 0.95, formula: "f", assumptions: [], p_value: "Not reported.", data: "d" },
};

describe("Experiment page", () => {
  beforeEach(() => { state.query = { isPending: false, isError: false, data: DATA }; });

  it("always shows the synthetic banner, even while loading", () => {
    state.query = { isPending: true };
    render(<Experiment />);
    expect(screen.getByRole("note")).toHaveTextContent("Synthetic demonstration");
  });

  it("shows arms, lift and the interval with what it does and doesn't mean", () => {
    render(<Experiment />);
    expect(screen.getByRole("note")).toHaveTextContent("Synthetic demonstration");
    expect(screen.getByRole("row", { name: /Treatment/ })).toHaveTextContent("12.16%");
    expect(screen.getByText("+2.43 pp")).toBeInTheDocument();
    expect(screen.getByText("+1.57 pp to +3.30 pp")).toBeInTheDocument();
    expect(screen.getByRole("img")).toHaveAccessibleName(/whisker from \+1\.57 pp to \+3\.30 pp.*0/);
    expect(screen.getByText(/above 0, so the new button very likely helps/)).toBeInTheDocument();
    expect(screen.getByText(/not a 95% chance/)).toBeInTheDocument();
  });

  it("says when the interval includes 0", () => {
    state.query = { isPending: false, isError: false,
      data: { ...DATA, confidence_interval: { level: 0.95, lower: -0.004, upper: 0.01 } } };
    render(<Experiment />);
    expect(screen.getByText(/can't tell whether the button helps/)).toBeInTheDocument();
  });

  it("says when the whole interval is below 0", () => {
    state.query = { isPending: false, isError: false,
      data: { ...DATA, absolute_lift: -0.0243, confidence_interval: { level: 0.95, lower: -0.033, upper: -0.0157 } } };
    render(<Experiment />);
    expect(screen.getByText(/below 0, so the new button very likely hurts/)).toBeInTheDocument();
    expect(screen.getByText("−3.30 pp to −1.57 pp")).toBeInTheDocument();
  });
});
