// Mission store: the missions, the open one, and the actions that create and decide them.
import { create } from "zustand";

import { ApiError, createMission, decideMission, getMission, getMissions } from "@/lib/api";
import type { CreateMissionBody, Mission } from "@/types/mission";

interface MissionState {
  // Newest first; null until the first successful load.
  missions: Mission[] | null;
  openId: number | null;
  // True while a create or a decision is on its way.
  busy: boolean;
  // One line for the operator about loading or refreshing; null when the last one worked.
  error: string | null;
  // One line about the last create or decision that failed; null otherwise.
  actionError: string | null;
  loadList: () => Promise<void>;
  open: (id: number | null) => void;
  refreshOpen: () => Promise<void>;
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
    const id = get().openId;
    if (id === null) return;
    try {
      const mission = await getMission(id);
      set((state) => ({ missions: upsertMission(state.missions, mission), error: null }));
    } catch (error) {
      set({ error: describe(error, "Could not refresh the mission.") });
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
