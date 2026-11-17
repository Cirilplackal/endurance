// Unit tests for the mission store, with the API client replaced.
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/lib/api";
import { makeMission } from "@/lib/mission-factory";

import { selectOpenMission, upsertMission, useMissionStore } from "./missions";

const api = vi.hoisted(() => ({
  getMissions: vi.fn(),
  getMission: vi.fn(),
  createMission: vi.fn(),
  decideMission: vi.fn(),
}));

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  ...api,
}));

const BODY = { objective: "Watch.", region_bbox: [0, 0, 1, 1] as [number, number, number, number], priority: "normal" as const };

beforeEach(() => {
  Object.values(api).forEach((mock) => mock.mockReset());
  useMissionStore.setState({ missions: null, openId: null, busy: false, error: null, actionError: null });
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
