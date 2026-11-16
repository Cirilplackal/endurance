// Unit tests for the API client: URLs, parsed bodies and the error shape.
import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, getFleet, getHealth, getHotspots } from "./api";

function respond(status: number, body: unknown) {
  return vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("api client", () => {
  it("fetches /health", async () => {
    const fetchMock = respond(200, { db: "ok", ollama: "down", mcp: "ok" });
    vi.stubGlobal("fetch", fetchMock);

    await expect(getHealth()).resolves.toEqual({ db: "ok", ollama: "down", mcp: "ok" });
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/health$/);
  });

  it("passes the replay time to /fleet as ?at=", async () => {
    const fetchMock = respond(200, { sim_time_min: 12, simulated: true, satellites: [] });
    vi.stubGlobal("fetch", fetchMock);

    await getFleet(12);

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/fleet\?at=12$/);
  });

  it("throws the error message and code from the backend body", async () => {
    vi.stubGlobal(
      "fetch",
      respond(404, { error: { code: "not_found", message: "No such satellite." } }),
    );

    await expect(getFleet()).rejects.toMatchObject({
      message: "No such satellite.",
      code: "not_found",
      status: 404,
    });
  });

  it("throws an unreachable error when the request fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));

    const error = await getHealth().catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ code: "unreachable" });
  });

  it("asks /hotspots for a region as a comma-separated bbox", async () => {
    const fetchMock = respond(200, { retrieved_at: null, hotspots: [] });
    vi.stubGlobal("fetch", fetchMock);

    await expect(getHotspots([-10, 38, -6, 42.5])).resolves.toEqual({ retrieved_at: null, hotspots: [] });

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/hotspots\?bbox=-10,38,-6,42\.5$/);
  });
});
