// Mission store: the missions, the open one, and the actions that create and decide them.
import { create } from "zustand";

import {
  ApiError,
  createMission,
  decideMission,
  getMission,
  getMissions,
  getObservations,
} from "@/lib/api";
import { replayPlan } from "@/lib/mission-entities";
import { SPEED_OPTIONS, useSimClockStore } from "@/stores/sim-clock";
import type { CreateMissionBody, Mission, MissionEvent, Observation } from "@/types/mission";

interface MissionState {
  // Newest first; null until the first successful load.
  missions: Mission[] | null;
  openId: number | null;
  // The captures of each mission, in time order, by mission ID.
  observations: Record<number, Observation[]>;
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
  setStreaming: (streaming: boolean) => void;
  /** Sets the display clock to just before the open mission's first capture and plays on. */
  startReplay: () => void;
  stopReplay: () => void;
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

// Whether a refresh of the open mission is running, and whether another was asked for meanwhile.
let refreshing = false;
let refreshQueued = false;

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
      const [mission, captures] = await Promise.all([getMission(id), getObservations(id)]);
      set((state) => ({
        missions: upsertMission(state.missions, mission),
        observations: { ...state.observations, [id]: captures.observations },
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

  applyEvent(missionId, event) {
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
