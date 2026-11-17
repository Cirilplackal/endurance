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
import type { CreateMissionBody, Mission, MissionEvent, Observation } from "@/types/mission";

interface MissionState {
  // Newest first; null until the first successful load.
  missions: Mission[] | null;
  openId: number | null;
  // The captures of each mission, in time order, by mission ID.
  observations: Record<number, Observation[]>;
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
    set({ openId: id, actionError: null });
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

/** The open mission, or undefined if none is open or it is not loaded yet. */
export function selectOpenMission(state: MissionState): Mission | undefined {
  return state.missions?.find((m) => m.id === state.openId);
}
