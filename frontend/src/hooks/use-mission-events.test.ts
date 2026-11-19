// Tests for the mission event stream hook and the polling fallback, with a fake EventSource.
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { makeMission, makeObservation } from "@/lib/mission-factory";
import { useMissionStore } from "@/stores/missions";
import type { MissionEvent, MissionStatus } from "@/types/mission";

import { useMissionEvents } from "./use-mission-events";
import { useMissionPolling } from "./use-mission-polling";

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
  missionEventsUrl: (id: number) => `http://backend.test/missions/${id}/events`,
}));

/** Stands in for the browser EventSource: the test decides what the server sends. */
class FakeEventSource {
  static instances: FakeEventSource[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((message: MessageEvent<string>) => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;

  constructor(readonly url: string) {
    FakeEventSource.instances.push(this);
  }

  close() {
    this.closed = true;
  }

  open() {
    this.onopen?.();
  }

  send(event: MissionEvent) {
    this.onmessage?.({ data: JSON.stringify(event) } as MessageEvent<string>);
  }

  fail() {
    this.onerror?.();
  }
}

const AT = "2026-11-17T12:00:00Z";
const status = (value: MissionStatus): MissionEvent => ({
  type: "status_changed",
  at: AT,
  data: { status: value },
});

beforeEach(() => {
  FakeEventSource.instances = [];
  vi.stubGlobal("EventSource", FakeEventSource);
  Object.values(api).forEach((mock) => mock.mockReset());
  api.getMissions.mockResolvedValue({ missions: [] });
  api.getMission.mockResolvedValue(makeMission({ id: 8 }));
  api.getObservations.mockResolvedValue({ observations: [] });
  api.getAudit.mockResolvedValue({ events: [] });
  useMissionStore.setState({
    missions: [makeMission({ id: 8, status: "executing" })],
    openId: null,
    observations: {},
    streaming: false,
    busy: false,
    error: null,
    actionError: null,
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("useMissionEvents", () => {
  it("opens no stream while no mission is open", () => {
    renderHook(() => useMissionEvents());

    expect(FakeEventSource.instances).toHaveLength(0);
  });

  it("opens the stream of the open mission", () => {
    useMissionStore.setState({ openId: 8 });

    renderHook(() => useMissionEvents());

    expect(FakeEventSource.instances.map((s) => s.url)).toEqual([
      "http://backend.test/missions/8/events",
    ]);
  });

  it("marks the stream connected when it opens", () => {
    useMissionStore.setState({ openId: 8 });
    renderHook(() => useMissionEvents());

    act(() => FakeEventSource.instances[0].open());

    expect(useMissionStore.getState().streaming).toBe(true);
  });

  it("puts each capture in the store as it arrives", () => {
    useMissionStore.setState({ openId: 8 });
    renderHook(() => useMissionEvents());
    const observation = makeObservation({ id: 5 });

    act(() =>
      FakeEventSource.instances[0].send({ type: "capture", at: AT, data: { observation } }),
    );

    expect(useMissionStore.getState().observations[8]).toEqual([observation]);
  });

  it("reads the mission again when its status changes", async () => {
    useMissionStore.setState({ openId: 8 });
    renderHook(() => useMissionEvents());

    act(() => FakeEventSource.instances[0].send(status("awaiting_approval")));

    await vi.waitFor(() => expect(api.getMission).toHaveBeenCalledWith(8));
  });

  it("closes the stream after a terminal status so the browser does not reopen it", () => {
    useMissionStore.setState({ openId: 8 });
    renderHook(() => useMissionEvents());
    const source = FakeEventSource.instances[0];
    act(() => source.open());

    act(() => source.send(status("completed")));

    expect(source.closed).toBe(true);
    expect(useMissionStore.getState().streaming).toBe(false);
  });

  it("keeps the stream open after a status that is not terminal", () => {
    useMissionStore.setState({ openId: 8 });
    renderHook(() => useMissionEvents());
    const source = FakeEventSource.instances[0];

    act(() => source.send(status("executing")));

    expect(source.closed).toBe(false);
  });

  it("closes the stream when the mission is closed or the page is left", () => {
    useMissionStore.setState({ openId: 8 });
    const { unmount } = renderHook(() => useMissionEvents());
    const source = FakeEventSource.instances[0];

    unmount();

    expect(source.closed).toBe(true);
    expect(useMissionStore.getState().streaming).toBe(false);
  });

  it("opens a new stream, and closes the old one, when another mission is opened", () => {
    useMissionStore.setState({ openId: 8 });
    renderHook(() => useMissionEvents());

    act(() => useMissionStore.getState().open(9));

    expect(FakeEventSource.instances.map((s) => s.closed)).toEqual([true, false]);
    expect(FakeEventSource.instances[1].url).toBe("http://backend.test/missions/9/events");
  });

  it("marks the stream down when it fails", () => {
    useMissionStore.setState({ openId: 8 });
    renderHook(() => useMissionEvents());
    act(() => FakeEventSource.instances[0].open());

    act(() => FakeEventSource.instances[0].fail());

    expect(useMissionStore.getState().streaming).toBe(false);
  });

  it("does nothing, and does not fail, where the browser has no EventSource", () => {
    vi.unstubAllGlobals();
    vi.stubGlobal("EventSource", undefined);
    useMissionStore.setState({ openId: 8 });

    expect(() => renderHook(() => useMissionEvents())).not.toThrow();
  });
});

describe("the 2 second refresh and the stream", () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    useMissionStore.setState({ openId: 8 });
  });

  it("refreshes the open mission every 2 seconds while there is no stream", async () => {
    renderHook(() => useMissionPolling());

    await act(async () => {
      await vi.advanceTimersByTimeAsync(4_100);
    });

    expect(api.getMission.mock.calls.length).toBeGreaterThanOrEqual(2);
  });

  it("stops while the stream is connected", async () => {
    useMissionStore.setState({ streaming: true });
    renderHook(() => useMissionPolling());

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });

    expect(api.getMission).not.toHaveBeenCalled();
  });

  it("takes over again when the stream fails, and stands down when it comes back", async () => {
    renderHook(() => {
      useMissionPolling();
      useMissionEvents();
    });
    const source = FakeEventSource.instances[0];
    act(() => source.open());
    await act(async () => {
      await vi.advanceTimersByTimeAsync(5_000);
    });
    expect(api.getMission).not.toHaveBeenCalled();

    act(() => source.fail());
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2_100);
    });
    const whileDown = api.getMission.mock.calls.length;
    expect(whileDown).toBeGreaterThanOrEqual(1);

    // The browser reconnects by itself, and the stream opens again: the refresh stands down.
    act(() => source.open());
    await act(async () => {
      await vi.advanceTimersByTimeAsync(6_000);
    });
    expect(api.getMission.mock.calls.length).toBe(whileDown);
  });

  it("does not refresh a mission that has ended", async () => {
    const ended = makeMission({ id: 8, status: "completed" });
    api.getMissions.mockResolvedValue({ missions: [ended] });
    useMissionStore.setState({ missions: [ended] });
    renderHook(() => useMissionPolling());

    await act(async () => {
      await vi.advanceTimersByTimeAsync(10_000);
    });

    expect(api.getMission).not.toHaveBeenCalled();
  });
});
