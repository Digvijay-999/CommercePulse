import { afterEach, describe, expect, it, vi } from "vitest";
import { apiGet, ApiError } from "./client";

const reply = (status: number, body: unknown) =>
  vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));

describe("apiGet turns API errors into readable messages", () => {
  afterEach(() => { vi.unstubAllGlobals(); vi.unstubAllEnvs(); });

  it("503 -> 'Data is refreshing', keeps the API's reason as detail", async () => {
    vi.stubGlobal("fetch", reply(503, { message: "Warehouse not found" }));
    const err = await apiGet("/api/v1/overview").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toMatchObject({ status: 503, message: "Data is refreshing, try again shortly.", detail: "Warehouse not found" });
  });

  it("422 -> 'Invalid filter' with the API's reason", async () => {
    vi.stubGlobal("fetch", reply(422, { message: "query.device: 'phone' is not allowed" }));
    await expect(apiGet("/api/v1/overview", { device: "phone" })).rejects.toMatchObject({
      status: 422, message: "Invalid filter.", detail: "query.device: 'phone' is not allowed",
    });
  });

  it("API not running -> status 0 with a hint", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(apiGet("/api/v1/metadata")).rejects.toMatchObject({ status: 0, message: expect.stringContaining("poe api") });
  });

  it("sends exactly the given params", async () => {
    const fetch = reply(200, {});
    vi.stubGlobal("fetch", fetch);
    await apiGet("/api/v1/funnel", { device: "mobile" });
    expect(String(fetch.mock.calls[0]![0])).toBe("http://localhost:8000/api/v1/funnel?device=mobile");
  });

  it("a base of '/' (Docker + nginx) calls the page's own origin", async () => {
    vi.stubEnv("VITE_API_BASE_URL", "/");
    vi.resetModules();
    const { apiGet: get } = await import("./client");
    const fetch = reply(200, {});
    vi.stubGlobal("fetch", fetch);
    await get("/api/v1/experiments/{experiment_id}", {}, { experiment_id: "checkout_button_test" });
    expect(String(fetch.mock.calls[0]![0])).toBe(`${window.location.origin}/api/v1/experiments/checkout_button_test`);
  });
});
