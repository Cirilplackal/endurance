// Mission store: the missions, the open one, and the actions that create and decide them.
import { create } from "zustand";

import {
  ApiError,
  createMission,
  decideMission,
  getMission,
  getAudit,
  getMissions,
  getObservations,
} from "@/lib/api";
import { eventKey } from "@/lib/mission-events";
import { replayPlan } from "@/lib/mission-entities";
import { useFleetStore } from "@/stores/fleet";
import { useHotspotStore } from "@/stores/hotspots";
import { SPEED_OPTIONS, useSimClockStore } from "@/stores/sim-clock";
import type {
  AuditEvent,
  CreateMissionBody,
  Mission,
  MissionEvent,
  Observation,
} from "@/types/mission";

interface MissionState {
  // Newest first; null until the first successful load.
  missions: Mission[] | null;
  openId: number | null;
  // The captures of each mission, in time order, by mission ID.
  observations: Record<number, Observation[]>;
  // The audit trail of each mission, in the order it happened, by mission ID.
  audit: Record<number, AuditEvent[]>;
  // The events of each mission as they arrived, without repeats, by mission ID.
  events: Record<number, MissionEvent[]>;
  // The capture chosen in the table; its hotspot and satellite are selected on the globe.
  selectedCaptureId: number | null;
  // The mission whose captures the display clock is replaying; null when no replay runs.
  replayId: number | null;
  // True while the open mission event stream is connected; polling pauses meanwhile.
  streaming: boolean;
  // True while a create or a decision is on its way.
  busy: boolean;
  // One line for the operator about loading or refreshing; null when the last one worked.
  error: string | null;
  // One line about the last create or decision that failed; null otherwise.
  actionError: string | null;
  loadList: () => Promise<void>;
  open: (id: number | null) => void;
  refreshOpen: () => Promise<void>;
  /** Reads the open mission's audit trail again; steps and calls arrive faster than statuses. */
  refreshAudit: () => Promise<void>;
  setStreaming: (streaming: boolean) => void;
  /** Sets the display clock to just before the open mission's first capture and plays on. */
  startReplay: () => void;
  stopReplay: () => void;
  /** Selects a capture: its hotspot and satellite on the globe, and the clock at its time. */
  selectCapture: (id: number | null) => void;
  applyEvent: (missionId: number, event: MissionEvent) => void;
  create: (body: CreateMissionBody) => Promise<boolean>;
  decide: (decision: "approve" | "reject", note?: string) => Promise<boolean>;
}

/** Puts `mission` in the list in place of its old version, or at the front if it is new. */
export function upsertMission(missions: Mission[] | null, mission: Mission): Mission[] {
  const list = missions ?? [];
  return list.some((m) => m.id === mission.id)
    ? list.map((m) => (m.id === mission.id ? mission : m))
    : [mission, ...list];
}

/** Puts `capture` in `captures` in time order, or replaces the one with the same ID. */
export function upsertObservation(captures: Observation[], capture: Observation): Observation[] {
  const rest = captures.filter((c) => c.id !== capture.id);
  return [...rest, capture].sort((a, b) => a.captured_at_min - b.captured_at_min || a.id - b.id);
}

/** The most events kept for one mission; a mission produces tens, so this is only a guard. */
const MAX_EVENTS = 500;

// Whether a refresh of the open mission is running, and whether another was asked for meanwhile.
let refreshing = false;
let refreshQueued = false;
let auditRefreshing = false;
let auditRefreshQueued = false;

/** One line for an API failure: the backend message, or a generic one when it is down. */
function describe(error: unknown, fallback: string): string {
  return error instanceof ApiError && error.code !== "unreachable"
    ? error.message
    : `${fallback} Check that the backend is running, then retry.`;
}

/** Zustand store for missions. `useMissionPolling` keeps the open mission fresh. */
export const useMissionStore = create<MissionState>((set, get) => ({
  missions: null,
  openId: null,
  observations: {},
  audit: {},
  events: {},
  selectedCaptureId: null,
  replayId: null,
  streaming: false,
  busy: false,
  error: null,
  actionError: null,

  async loadList() {
    try {
      const { missions } = await getMissions();
      set({ missions, error: null });
    } catch (error) {
      set({ error: describe(error, "Could not load the missions.") });
    }
  },

  open(id) {
    // A replay belongs to the mission it started on.
    set((state) => ({
      openId: id,
      actionError: null,
      replayId: state.replayId === id ? state.replayId : null,
      selectedCaptureId: state.openId === id ? state.selectedCaptureId : null,
    }));
  },

  async refreshOpen() {
    // Events can arrive in bursts; one refresh at a time, and one more if asked meanwhile.
    if (refreshing) {
      refreshQueued = true;
      return;
    }
    const id = get().openId;
    if (id === null) return;
    refreshing = true;
    try {
      const [mission, captures, trail] = await Promise.all([
        getMission(id),
        getObservations(id),
        getAudit(id),
      ]);
      set((state) => ({
        missions: upsertMission(state.missions, mission),
        observations: { ...state.observations, [id]: captures.observations },
        audit: { ...state.audit, [id]: trail.events },
        error: null,
      }));
    } catch (error) {
      set({ error: describe(error, "Could not refresh the mission.") });
    } finally {
      refreshing = false;
      if (refreshQueued) {
        refreshQueued = false;
        void get().refreshOpen();
      }
    }
  },

  async refreshAudit() {
    // Same rule as `refreshOpen`: one read at a time, and one more if asked meanwhile.
    if (auditRefreshing) {
      auditRefreshQueued = true;
      return;
    }
    const id = get().openId;
    if (id === null) return;
    auditRefreshing = true;
    try {
      const trail = await getAudit(id);
      set((state) => ({ audit: { ...state.audit, [id]: trail.events } }));
    } catch {
      // The trail is evidence, not state; the next refresh tries again.
    } finally {
      auditRefreshing = false;
      if (auditRefreshQueued) {
        auditRefreshQueued = false;
        void get().refreshAudit();
      }
    }
  },

  setStreaming(streaming) {
    set({ streaming });
  },

  startReplay() {
    const id = get().openId;
    if (id === null) return;
    const plan = replayPlan(get().observations[id] ?? [], SPEED_OPTIONS);
    if (!plan) return;
    // The clock leaves live mode and plays from the start; the globe reads replayId to fill
    // each hotspot as its capture time comes.
    useSimClockStore.getState().seek(plan.startMin, plan.speed);
    set({ replayId: id });
  },

  stopReplay() {
    set({ replayId: null });
  },

  selectCapture(id) {
    const openId = get().openId;
    const capture =
      id === null || openId === null
        ? undefined
        : get().observations[openId]?.find((c) => c.id === id);
    if (!capture || openId === null) {
      set({ selectedCaptureId: null });
      return;
    }
    // 1. Choosing a satellite clears the selected hotspot, so the satellite goes first and the
    //    hotspot is set directly after it.
    useFleetStore.getState().select(capture.satellite_id);
    useHotspotStore.setState({ selectedHotspotId: capture.hotspot_id });
    // 2. Stop the clock at the capture, so the footprint is under the satellite as it was.
    useSimClockStore.getState().seek(capture.captured_at_min);
    useSimClockStore.getState().pause();
    set({ selectedCaptureId: capture.id, replayId: openId });
  },

  applyEvent(missionId, event) {
    set((state) => {
      const known = state.events[missionId] ?? [];
      const key = eventKey(event);
      if (known.some((e) => eventKey(e) === key)) return state;
      return { events: { ...state.events, [missionId]: [...known, event].slice(-MAX_EVENTS) } };
    });
    if (event.type === "capture") {
      const capture = event.data.observation;
      set((state) => ({
        observations: {
          ...state.observations,
          [missionId]: upsertObservation(state.observations[missionId] ?? [], capture),
        },
      }));
      return;
    }
    // A step or a tool call changes nothing on the row, but the audit trail has a new line.
    if (missionId === get().openId && (event.type === "agent_step" || event.type === "tool_call")) {
      void get().refreshAudit();
      return;
    }
    // The events that change what the mission row says: read the row, which also has the fields
    // an event does not carry (the spec, the decision note). Steps and tool calls change nothing.
    if (missionId === get().openId && event.type !== "agent_step" && event.type !== "tool_call") {
      void get().refreshOpen();
    }
  },

  async create(body) {
    set({ busy: true, actionError: null });
    try {
      const mission = await createMission(body);
      set((state) => ({
        missions: upsertMission(state.missions, mission),
        openId: mission.id,
        busy: false,
      }));
      return true;
    } catch (error) {
      set({ busy: false, actionError: describe(error, "Could not create the mission.") });
      return false;
    }
  },

  async decide(decision, note) {
    const id = get().openId;
    if (id === null) return false;
    set({ busy: true, actionError: null });
    try {
      const mission = await decideMission(id, { decision, ...(note ? { note } : {}) });
      set((state) => ({ missions: upsertMission(state.missions, mission), busy: false }));
      return true;
    } catch (error) {
      set({ busy: false, actionError: describe(error, "Could not record the decision.") });
      return false;
    }
  },
}));

// Going live ends a replay, so pausing later does not bring its half-filled hotspots back.
useSimClockStore.subscribe((clock) => {
  if (clock.live && useMissionStore.getState().replayId !== null) {
    useMissionStore.setState({ replayId: null });
  }
});

/**
 * The display sim time, in minutes, while the open mission is being replayed; null otherwise.
 * Hotspots with a later first capture are still drawn outlined.
 */
export function replayClockMin(): number | null {
  const { replayId, openId } = useMissionStore.getState();
  if (replayId === null || replayId !== openId) return null;
  const clock = useSimClockStore.getState();
  return clock.live ? null : clock.currentSimTimeMin();
}

/** The open mission, or undefined if none is open or it is not loaded yet. */
export function selectOpenMission(state: MissionState): Mission | undefined {
  return state.missions?.find((m) => m.id === state.openId);
}
