import { describe, expect, it } from "vitest";
import { paramsFor } from "./params";

// Everything a URL could hold at once: the global filters plus the product table's own settings.
const url = {
  start_date: "2026-06-01", end_date: "2026-06-30", device: "mobile", channel: "Email",
  category: "Books", page: "2", page_size: "25", sort: "units_sold", order: "asc", utm_campaign: "spam",
};
const SHARED = { start_date: "2026-06-01", end_date: "2026-06-30", device: "mobile", channel: "Email" };

describe("paramsFor: each endpoint only gets the filters it accepts (else the API answers 422)", () => {
  it.each(["/api/v1/overview", "/api/v1/funnel", "/api/v1/cohorts", "/api/v1/channels"] as const)(
    "%s gets the 4 shared filters, never category or paging",
    (path) => expect(paramsFor(path, url)).toEqual(SHARED),
  );

  it("category, paging and sorting only go to /products", () => {
    expect(paramsFor("/api/v1/products", url)).toEqual({
      ...SHARED, category: "Books", page: "2", page_size: "25", sort: "units_sold", order: "asc",
    });
  });

  it.each(["/api/v1/metadata", "/api/v1/quality", "/api/v1/experiments/{experiment_id}"] as const)(
    "%s gets nothing",
    (path) => expect(paramsFor(path, url)).toEqual({}),
  );

  it("drops empty and unknown values", () => {
    expect(paramsFor("/api/v1/overview", { device: "", channel: undefined, devce: "mobile" })).toEqual({});
  });
});
