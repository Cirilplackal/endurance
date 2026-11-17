// Unit tests for the API client: URLs, parsed bodies and the error shape.
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  ApiError,
  createMission,
  decideMission,
  getFleet,
  getHealth,
  getHotspots,
  getMission,
  getMissions,
} from "./api";

function respond(status: number, body: unknown) {
  // A new Response per call: a body can be read only once.
  return vi.fn().mockImplementation(async () => new Response(JSON.stringify(body), { status }));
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

describe("mission calls", () => {
  it("posts the new mission as JSON and returns the stored one", async () => {
    const fetchMock = respond(202, { id: 8, status: "planning" });
    vi.stubGlobal("fetch", fetchMock);
    const body = { objective: "Watch.", region_bbox: [0, 0, 1, 1] as [number, number, number, number], priority: "normal" as const };

    await expect(createMission(body)).resolves.toMatchObject({ id: 8 });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/missions$/);
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({ "Content-Type": "application/json" });
    expect(JSON.parse(init.body)).toEqual(body);
  });

  it("lists and reads missions with GET", async () => {
    const fetchMock = respond(200, { missions: [] });
    vi.stubGlobal("fetch", fetchMock);

    await getMissions();
    await getMission(8);

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/missions$/);
    expect(fetchMock.mock.calls[0][1].method).toBe("GET");
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/missions\/8$/);
  });

  it("posts a decision to the mission", async () => {
    const fetchMock = respond(200, { id: 8, status: "executing" });
    vi.stubGlobal("fetch", fetchMock);

    await decideMission(8, { decision: "reject", note: "No." });

    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toMatch(/\/missions\/8\/decision$/);
    expect(JSON.parse(init.body)).toEqual({ decision: "reject", note: "No." });
  });

  it("throws the backend 409 message for a decision in the wrong state", async () => {
    vi.stubGlobal(
      "fetch",
      respond(409, { error: { code: "invalid_transition", message: "Mission 8 is planning." } }),
    );

    await expect(decideMission(8, { decision: "approve" })).rejects.toMatchObject({
      code: "invalid_transition",
      status: 409,
      message: "Mission 8 is planning.",
    });
  });
});
