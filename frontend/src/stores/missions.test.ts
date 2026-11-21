// Unit tests for the mission store, with the API client replaced.
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api";
import { makeAuditEvent, makeMission, makeObservation } from "@/lib/mission-factory";

import {
  replayClockMin,
  selectOpenMission,
  upsertMission,
  upsertObservation,
  useMissionStore,
} from "./missions";
import { useFleetStore } from "./fleet";
import { useHotspotStore } from "./hotspots";
import { useSimClockStore } from "./sim-clock";
import type { MissionEvent } from "@/types/mission";

const api = vi.hoisted(() => ({
  getMissions: vi.fn(),
  getMission: vi.fn(),
  createMission: vi.fn(),
  decideMission: vi.fn(),
  getObservations: vi.fn(),
  getAudit: vi.fn(),
}));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...api,
}));

const BODY = { objective: "Watch.", region_bbox: [0, 0, 1, 1] as [number, number, number, number], priority: "normal" as const };

beforeEach(() => {
  Object.values(api).forEach((mock) => mock.mockReset());
  api.getObservations.mockResolvedValue({ observations: [] });
  api.getAudit.mockResolvedValue({ events: [] });
  useMissionStore.setState({
    missions: null,
    openId: null,
    observations: {},
    events: {},
    selectedCaptureId: null,
    replayId: null,
    streaming: false,
    busy: false,
    error: null,
    actionError: null,
  });
});

describe("upsertMission", () => {
  it("puts a new mission first and replaces an old one in place", () => {
    const a = makeMission({ id: 1 });
    const b = makeMission({ id: 2 });

    expect(upsertMission([a], b).map((m) => m.id)).toEqual([2, 1]);
    expect(upsertMission([a, b], makeMission({ id: 1, status: "failed" }))[0].status).toBe("failed");
    expect(upsertMission(null, a)).toEqual([a]);
  });
});

describe("loadList", () => {
  it("stores the missions", async () => {
    api.getMissions.mockResolvedValue({ missions: [makeMission({ id: 3 })] });

    await useMissionStore.getState().loadList();

    expect(useMissionStore.getState().missions?.map((m) => m.id)).toEqual([3]);
    expect(useMissionStore.getState().error).toBeNull();
  });

  it("keeps what it had and says so when the backend is down", async () => {
    useMissionStore.setState({ missions: [makeMission()] });
    api.getMissions.mockRejectedValue(new ApiError("The backend did not answer.", "unreachable", 0));

    await useMissionStore.getState().loadList();

    expect(useMissionStore.getState().missions).toHaveLength(1);
    expect(useMissionStore.getState().error).toMatch(/Could not load the missions.*backend is running/);
  });
});

describe("create", () => {
  it("adds the mission at the front and opens it", async () => {
    useMissionStore.setState({ missions: [makeMission({ id: 1 })] });
    api.createMission.mockResolvedValue(makeMission({ id: 2, status: "planning" }));

    const created = await useMissionStore.getState().create(BODY);

    expect(created).toBe(true);
    expect(useMissionStore.getState().missions?.map((m) => m.id)).toEqual([2, 1]);
    expect(useMissionStore.getState().openId).toBe(2);
    expect(useMissionStore.getState().busy).toBe(false);
  });

  it("reports the backend message and opens nothing when it is refused", async () => {
    api.createMission.mockRejectedValue(new ApiError("body.objective: too long", "validation_error", 422));

    const created = await useMissionStore.getState().create(BODY);

    expect(created).toBe(false);
    expect(useMissionStore.getState().actionError).toBe("body.objective: too long");
    expect(useMissionStore.getState().openId).toBeNull();
  });
});

describe("refreshOpen", () => {
  it("replaces the open mission with the fresh one", async () => {
    useMissionStore.setState({ missions: [makeMission({ id: 8, status: "planning" })], openId: 8 });
    api.getMission.mockResolvedValue(makeMission({ id: 8, status: "awaiting_approval" }));

    await useMissionStore.getState().refreshOpen();

    expect(selectOpenMission(useMissionStore.getState())?.status).toBe("awaiting_approval");
  });

  it("does nothing when no mission is open", async () => {
    await useMissionStore.getState().refreshOpen();

    expect(api.getMission).not.toHaveBeenCalled();
  });
});

describe("decide", () => {
  beforeEach(() => {
    useMissionStore.setState({ missions: [makeMission({ id: 8 })], openId: 8 });
  });

  it("sends the decision and the note, and shows the answer", async () => {
    api.decideMission.mockResolvedValue(makeMission({ id: 8, status: "rejected", decision_note: "No." }));

    const done = await useMissionStore.getState().decide("reject", "No.");

    expect(done).toBe(true);
    expect(api.decideMission).toHaveBeenCalledWith(8, { decision: "reject", note: "No." });
    expect(selectOpenMission(useMissionStore.getState())?.status).toBe("rejected");
  });

  it("leaves the note out when there is none", async () => {
    api.decideMission.mockResolvedValue(makeMission({ id: 8, status: "executing" }));

    await useMissionStore.getState().decide("approve", "");

    expect(api.decideMission).toHaveBeenCalledWith(8, { decision: "approve" });
  });

  it("shows the backend message when the decision is refused", async () => {
    api.decideMission.mockRejectedValue(
      new ApiError("Mission 8 is completed; only a mission awaiting approval can be approved or rejected.", "invalid_transition", 409),
    );

    const done = await useMissionStore.getState().decide("approve");

    expect(done).toBe(false);
    expect(useMissionStore.getState().actionError).toMatch(/Mission 8 is completed/);
  });

  it("does nothing when no mission is open", async () => {
    useMissionStore.setState({ openId: null });

    expect(await useMissionStore.getState().decide("approve")).toBe(false);
    expect(api.decideMission).not.toHaveBeenCalled();
  });
});

describe("open", () => {
  it("clears the last action error", () => {
    useMissionStore.setState({ actionError: "Something failed." });

    useMissionStore.getState().open(5);

    expect(useMissionStore.getState().openId).toBe(5);
    expect(useMissionStore.getState().actionError).toBeNull();
  });
});

describe("upsertObservation", () => {
  it("keeps the captures in time order and replaces one that has the same ID", () => {
    const a = makeObservation({ id: 1, captured_at_min: 20 });
    const b = makeObservation({ id: 2, captured_at_min: 10 });

    expect(upsertObservation([a], b).map((c) => c.id)).toEqual([2, 1]);
    expect(upsertObservation([a, b], { ...a, confidence: 0.9 }).map((c) => c.confidence)).toEqual([
      0.6, 0.9,
    ]);
  });

  it("orders captures at the same time by ID", () => {
    const first = makeObservation({ id: 1, captured_at_min: 10 });
    const second = makeObservation({ id: 2, captured_at_min: 10 });

    expect(upsertObservation([second], first).map((c) => c.id)).toEqual([1, 2]);
  });
});

describe("refreshOpen and the captures", () => {
  it("reads the mission and its captures together", async () => {
    useMissionStore.setState({ missions: [makeMission({ id: 8 })], openId: 8 });
    api.getMission.mockResolvedValue(makeMission({ id: 8, status: "completed" }));
    api.getObservations.mockResolvedValue({ observations: [makeObservation({ id: 5 })] });

    await useMissionStore.getState().refreshOpen();

    expect(useMissionStore.getState().observations[8].map((c) => c.id)).toEqual([5]);
    expect(selectOpenMission(useMissionStore.getState())?.status).toBe("completed");
  });

  it("runs one refresh at a time and one more if asked meanwhile", async () => {
    useMissionStore.setState({ missions: [makeMission({ id: 8 })], openId: 8 });
    let release: () => void = () => {};
    api.getMission.mockImplementationOnce(
      () => new Promise((resolve) => (release = () => resolve(makeMission({ id: 8 })))),
    );
    api.getMission.mockResolvedValue(makeMission({ id: 8 }));

    const first = useMissionStore.getState().refreshOpen();
    void useMissionStore.getState().refreshOpen();
    void useMissionStore.getState().refreshOpen();
    release();
    await first;
    await vi.waitFor(() => expect(api.getMission).toHaveBeenCalledTimes(2));

    // Three calls became two reads: the one that was running, and one for everything asked after.
    expect(api.getMission).toHaveBeenCalledTimes(2);
  });
});

describe("applyEvent", () => {
  beforeEach(() => {
    useMissionStore.setState({ missions: [makeMission({ id: 8 })], openId: 8 });
    api.getMission.mockResolvedValue(makeMission({ id: 8 }));
  });

  it("adds a capture to its mission, once, however often it arrives", () => {
    const observation = makeObservation({ id: 5, mission_id: 8 });
    const event = { type: "capture", at: "2026-11-17T12:00:00Z", data: { observation } } as const;

    useMissionStore.getState().applyEvent(8, event);
    useMissionStore.getState().applyEvent(8, event);

    expect(useMissionStore.getState().observations[8]).toEqual([observation]);
    expect(api.getMission).not.toHaveBeenCalled();
  });

  it("keeps the captures of a mission that is not open", () => {
    const observation = makeObservation({ id: 5, mission_id: 9 });

    useMissionStore.getState().applyEvent(9, {
      type: "capture",
      at: "2026-11-17T12:00:00Z",
      data: { observation },
    });

    expect(useMissionStore.getState().observations[9]).toEqual([observation]);
  });

  it.each([
    { type: "status_changed", data: { status: "executing" } },
    { type: "plan_ready", data: { plan: { assignments: [], summary: "", planner: "llm" }, safety: { passed: true, issues: [] } } },
    { type: "awaiting_approval", data: { assignments: 2 } },
    { type: "report_ready", data: { report: {} } },
    { type: "error", data: { message: "x" } },
  ] as const)("reads the mission again on $type", async (partial) => {
    useMissionStore.getState().applyEvent(8, { ...partial, at: "2026-11-17T12:00:00Z" } as never);

    await vi.waitFor(() => expect(api.getMission).toHaveBeenCalledWith(8));
  });

  it.each([
    { type: "agent_step", data: { agent: "planner", step: "planner_allocate", summary: "x", duration_ms: 1 } },
    { type: "tool_call", data: { tool: "find_passes", arguments: "{}", duration_ms: 1, outcome: "ok" } },
  ] as const)("does not read the mission again on $type", (partial) => {
    useMissionStore.getState().applyEvent(8, { ...partial, at: "2026-11-17T12:00:00Z" } as never);

    expect(api.getMission).not.toHaveBeenCalled();
  });

  it("does not read a mission that is not open", () => {
    useMissionStore.getState().applyEvent(9, {
      type: "status_changed",
      at: "2026-11-17T12:00:00Z",
      data: { status: "completed" },
    });

    expect(api.getMission).not.toHaveBeenCalled();
  });
});

describe("streaming", () => {
  it("is off until a stream connects", () => {
    expect(useMissionStore.getState().streaming).toBe(false);

    useMissionStore.getState().setStreaming(true);

    expect(useMissionStore.getState().streaming).toBe(true);
  });
});

describe("replay", () => {
  const captures = [
    makeObservation({ id: 1, captured_at_min: 1000 }),
    makeObservation({ id: 2, captured_at_min: 1010 }),
  ];

  beforeEach(() => {
    useSimClockStore.setState({
      live: true,
      playing: true,
      speed: 60,
      localBase: null,
      liveAnchor: { simMin: 5, atMs: performance.now(), minPerS: 1 },
    });
    useMissionStore.setState({
      missions: [makeMission({ id: 8 })],
      openId: 8,
      observations: { 8: captures },
    });
  });

  it("sets the clock to just before the first capture and leaves live mode", () => {
    useMissionStore.getState().startReplay();

    const clock = useSimClockStore.getState();
    expect(clock.live).toBe(false);
    expect(clock.playing).toBe(true);
    expect(clock.currentSimTimeMin()).toBeCloseTo(998, 1);
    expect(useMissionStore.getState().replayId).toBe(8);
  });

  it("plays at a speed that fits the run", () => {
    useMissionStore.getState().startReplay();

    // 10 sim minutes play in 10 seconds at 60x.
    expect(useSimClockStore.getState().speed).toBe(60);
  });

  it("does nothing without captures or without an open mission", () => {
    useMissionStore.setState({ observations: { 8: [] } });
    useMissionStore.getState().startReplay();
    useMissionStore.setState({ openId: null });
    useMissionStore.getState().startReplay();

    expect(useMissionStore.getState().replayId).toBeNull();
    expect(useSimClockStore.getState().live).toBe(true);
  });

  it("reports the replay time only while the open mission is being replayed", () => {
    expect(replayClockMin()).toBeNull();

    useMissionStore.getState().startReplay();
    expect(replayClockMin()).toBeCloseTo(998, 1);

    useMissionStore.setState({ openId: 9 });
    expect(replayClockMin()).toBeNull();
  });

  it("ends when the operator goes back to live", () => {
    useMissionStore.getState().startReplay();
    useSimClockStore.setState({ live: true });

    expect(useMissionStore.getState().replayId).toBeNull();
    expect(replayClockMin()).toBeNull();
  });

  it("is kept while the mission stays open and dropped when another is opened", () => {
    useMissionStore.getState().startReplay();

    useMissionStore.getState().open(8);
    expect(useMissionStore.getState().replayId).toBe(8);

    useMissionStore.getState().open(9);
    expect(useMissionStore.getState().replayId).toBeNull();
  });

  it("can be stopped", () => {
    useMissionStore.getState().startReplay();

    useMissionStore.getState().stopReplay();

    expect(useMissionStore.getState().replayId).toBeNull();
  });
});

describe("events", () => {
  const at = "2026-11-17T12:00:00Z";
  const status = (value: "planning" | "executing"): MissionEvent => ({
    type: "status_changed",
    at,
    data: { status: value },
  });

  beforeEach(() => {
    useMissionStore.setState({ events: {}, openId: 8, missions: [makeMission({ id: 8 })] });
    api.getMission.mockResolvedValue(makeMission({ id: 8 }));
  });

  it("keeps every event of a mission in the order it arrived", () => {
    useMissionStore.getState().applyEvent(8, status("planning"));
    useMissionStore.getState().applyEvent(8, status("executing"));

    expect(useMissionStore.getState().events[8].map((e) => e.type)).toEqual([
      "status_changed",
      "status_changed",
    ]);
  });

  it("does not list an event twice when a reconnect sends it again", () => {
    useMissionStore.getState().applyEvent(8, status("planning"));
    useMissionStore.getState().applyEvent(8, status("planning"));
    const capture = { type: "capture", at, data: { observation: makeObservation({ id: 5 }) } } as const;
    useMissionStore.getState().applyEvent(8, capture);
    useMissionStore.getState().applyEvent(8, capture);

    expect(useMissionStore.getState().events[8]).toHaveLength(2);
  });

  it("keeps the events of each mission apart", () => {
    useMissionStore.getState().applyEvent(8, status("planning"));
    useMissionStore.getState().applyEvent(9, status("planning"));

    expect(Object.keys(useMissionStore.getState().events)).toEqual(["8", "9"]);
  });
});

describe("selectCapture", () => {
  const capture = makeObservation({
    id: 5,
    mission_id: 8,
    satellite_id: 3,
    hotspot_id: 130102,
    captured_at_min: 1000,
  });

  beforeEach(() => {
    useSimClockStore.setState({
      live: true,
      playing: true,
      speed: 60,
      localBase: null,
      liveAnchor: { simMin: 5, atMs: performance.now(), minPerS: 1 },
    });
    useFleetStore.setState({ selectedSatelliteId: null });
    useHotspotStore.setState({ selectedHotspotId: null });
    useMissionStore.setState({
      missions: [makeMission({ id: 8 })],
      openId: 8,
      observations: { 8: [capture] },
    });
  });

  it("selects the capture, and both its satellite and its hotspot on the globe", () => {
    useMissionStore.getState().selectCapture(5);

    expect(useMissionStore.getState().selectedCaptureId).toBe(5);
    expect(useFleetStore.getState().selectedSatelliteId).toBe(3);
    expect(useHotspotStore.getState().selectedHotspotId).toBe(130102);
  });

  it("moves the clock to the capture time and stops it there", () => {
    useMissionStore.getState().selectCapture(5);

    const clock = useSimClockStore.getState();
    expect(clock.live).toBe(false);
    expect(clock.playing).toBe(false);
    expect(clock.currentSimTimeMin()).toBeCloseTo(1000, 3);
    expect(useMissionStore.getState().replayId).toBe(8);
  });

  it("clears the selection for an unknown capture or null", () => {
    useMissionStore.getState().selectCapture(5);

    useMissionStore.getState().selectCapture(99);
    expect(useMissionStore.getState().selectedCaptureId).toBeNull();

    useMissionStore.getState().selectCapture(5);
    useMissionStore.getState().selectCapture(null);
    expect(useMissionStore.getState().selectedCaptureId).toBeNull();
  });

  it("is dropped when another mission is opened", () => {
    useMissionStore.getState().selectCapture(5);

    useMissionStore.getState().open(9);

    expect(useMissionStore.getState().selectedCaptureId).toBeNull();
  });

  it("is kept when the same mission is opened again", () => {
    useMissionStore.getState().selectCapture(5);

    useMissionStore.getState().open(8);

    expect(useMissionStore.getState().selectedCaptureId).toBe(5);
  });
});


describe("the audit trail", () => {
  const at = "2026-11-17T12:00:00Z";

  beforeEach(() => {
    useMissionStore.setState({ missions: [makeMission({ id: 8 })], openId: 8, audit: {} });
    api.getMission.mockResolvedValue(makeMission({ id: 8 }));
  });

  it("is read together with the mission and its captures", async () => {
    api.getAudit.mockResolvedValue({ events: [makeAuditEvent({ id: 4 })] });

    await useMissionStore.getState().refreshOpen();

    expect(useMissionStore.getState().audit[8].map((e) => e.id)).toEqual([4]);
  });

  it("is read again, and the mission is not, when an agent step or a tool call arrives", async () => {
    api.getAudit.mockResolvedValue({ events: [makeAuditEvent({ id: 4 })] });

    useMissionStore.getState().applyEvent(8, {
      type: "agent_step",
      at,
      data: { agent: "planner", step: "planner_allocate", summary: "x", duration_ms: 1 },
    });
    useMissionStore.getState().applyEvent(8, {
      type: "tool_call",
      at,
      data: { tool: "find_passes", arguments: "{}", duration_ms: 1, outcome: "ok" },
    });

    await vi.waitFor(() => expect(useMissionStore.getState().audit[8]).toHaveLength(1));
    expect(api.getMission).not.toHaveBeenCalled();
  });

  it("is read one at a time, and once more if asked meanwhile", async () => {
    let release: () => void = () => {};
    api.getAudit.mockImplementationOnce(
      () => new Promise((resolve) => (release = () => resolve({ events: [] }))),
    );
    api.getAudit.mockResolvedValue({ events: [] });

    const first = useMissionStore.getState().refreshAudit();
    void useMissionStore.getState().refreshAudit();
    void useMissionStore.getState().refreshAudit();
    release();
    await first;
    await vi.waitFor(() => expect(api.getAudit).toHaveBeenCalledTimes(2));

    expect(api.getAudit).toHaveBeenCalledTimes(2);
  });

  it("keeps what it had when a read fails, and does not raise", async () => {
    useMissionStore.setState({ audit: { 8: [makeAuditEvent({ id: 1 })] } });
    api.getAudit.mockRejectedValue(new Error("down"));

    await expect(useMissionStore.getState().refreshAudit()).resolves.toBeUndefined();

    expect(useMissionStore.getState().audit[8]).toHaveLength(1);
  });

  it("does nothing without an open mission", async () => {
    useMissionStore.setState({ openId: null });

    await useMissionStore.getState().refreshAudit();

    expect(api.getAudit).not.toHaveBeenCalled();
  });
});
