// Sim clock store: the sim time the globe and top bar show, live or on a local clock.
// Live mode follows the backend clock from one /sim/clock reading, with no polling.
import { create } from "zustand";

import { getFleet, getSimClock } from "@/lib/api";
import { SIM_EPOCH } from "@/lib/sim-constants";
import type { SimClockResponse } from "@/types/fleet";

/** Speeds offered in the top bar, as multiples of real time (sim seconds per real second). */
export const SPEED_OPTIONS = [1, 60, 300, 1200] as const;

/** Sim seconds per sim minute; backend speed is minutes per real second, the UI uses multiples. */
const SECONDS_PER_MIN = 60;

/** A backend reading: sim time (minutes) at a local instant (milliseconds), and its speed. */
interface LiveAnchor {
  simMin: number;
  atMs: number;
  // Simulated minutes per real second.
  minPerS: number;
}

/** A local-clock reading: sim time (minutes) at a local instant (milliseconds). */
interface LocalBase {
  simMin: number;
  atMs: number;
}

interface SimClockState {
  // Last time sampled by `tick`, minutes since the sim epoch; null until a time is known.
  simTimeMin: number | null;
  // Multiple of real time.
  speed: number;
  playing: boolean;
  live: boolean;
  liveAnchor: LiveAnchor | null;
  localBase: LocalBase | null;
  /** The sim time right now, in minutes, or null before the first backend reading. */
  currentSimTimeMin: () => number | null;
  /** Samples `currentSimTimeMin` into `simTimeMin`; called a few times a second by the top bar. */
  tick: () => void;
  /** Starts the view paused when the OS asks for reduced motion. Call once on mount. */
  start: () => void;
  /** Reads the backend clock once; returns whether it worked. */
  syncLive: () => Promise<boolean>;
  play: () => void;
  pause: () => void;
  togglePlay: () => void;
  setSpeed: (speed: number) => void;
  /** Leaves live mode and plays from `simMin` (minutes), at `speed` if given, else the current one. */
  seek: (simMin: number, speed?: number) => void;
  goLive: () => Promise<void>;
}

/** Things the store needs from outside, replaced by fakes in tests. */
export interface SimClockDeps {
  // Real clock in milliseconds.
  now: () => number;
  fetchClock: () => Promise<SimClockResponse>;
  // Whether the OS asks for reduced motion; read when the view starts.
  prefersReducedMotion: () => boolean;
}

/** Builds a sim clock store from its dependencies. */
export function createSimClockStore(deps: SimClockDeps) {
  return create<SimClockState>((set, get) => ({
    simTimeMin: null,
    speed: SECONDS_PER_MIN,
    playing: true,
    live: true,
    liveAnchor: null,
    localBase: null,

    currentSimTimeMin() {
      const { live, liveAnchor, playing, localBase, speed } = get();
      const now = deps.now();
      if (live) {
        return liveAnchor
          ? liveAnchor.simMin + ((now - liveAnchor.atMs) / 1000) * liveAnchor.minPerS
          : null;
      }
      if (!localBase) return null;
      if (!playing) return localBase.simMin;
      return localBase.simMin + ((now - localBase.atMs) / 1000) * (speed / SECONDS_PER_MIN);
    },

    tick() {
      set({ simTimeMin: get().currentSimTimeMin() });
    },

    start() {
      if (deps.prefersReducedMotion()) get().pause();
    },

    async syncLive() {
      // 1. Take the midpoint of the request as the instant the backend answered.
      const sentMs = deps.now();
      let reading: SimClockResponse;
      try {
        reading = await deps.fetchClock();
      } catch {
        return false;
      }
      const atMs = (sentMs + deps.now()) / 2;
      const liveAnchor = { simMin: reading.sim_time_min, atMs, minPerS: reading.speed };

      // 2. A view that started paused takes its first time from the backend.
      const state = get();
      const needsBase = !state.live && state.localBase === null;
      set({
        liveAnchor,
        ...(state.live ? { speed: reading.speed * SECONDS_PER_MIN } : {}),
        ...(needsBase ? { localBase: { simMin: reading.sim_time_min, atMs } } : {}),
      });
      get().tick();
      return true;
    },

    play() {
      const { live, playing } = get();
      if (live || playing) return;
      // Resume from the frozen time.
      const simMin = get().currentSimTimeMin();
      if (simMin === null) return;
      set({ localBase: { simMin, atMs: deps.now() }, playing: true });
    },

    pause() {
      const simMin = get().currentSimTimeMin();
      // Leaving live mode freezes the time where it is, so it never jumps.
      set({
        localBase: simMin === null ? null : { simMin, atMs: deps.now() },
        playing: false,
        live: false,
      });
      get().tick();
    },

    togglePlay() {
      const { live, playing } = get();
      if (live || playing) get().pause();
      else get().play();
    },

    setSpeed(speed) {
      const simMin = get().currentSimTimeMin();
      set({
        localBase: simMin === null ? null : { simMin, atMs: deps.now() },
        speed,
        playing: true,
        live: false,
      });
      get().tick();
    },

    seek(simMin, speed) {
      set({
        localBase: { simMin, atMs: deps.now() },
        ...(speed === undefined ? {} : { speed }),
        playing: true,
        live: false,
      });
      get().tick();
    },

    async goLive() {
      // Read the backend first so the jump lands on a fresh time.
      if (!(await get().syncLive())) return;
      const anchor = get().liveAnchor;
      if (!anchor) return;
      set({ live: true, playing: true, speed: anchor.minPerS * SECONDS_PER_MIN, localBase: null });
      get().tick();
    },
  }));
}

/** Backend speed assumed when only /fleet answers: the default SIM_SPEED, minutes per real second. */
const FALLBACK_MIN_PER_S = 1;

/** Reads /sim/clock; if that fails, takes the sim time from /fleet so older backends still work. */
export async function readBackendClock(
  api: { getSimClock: () => Promise<SimClockResponse>; getFleet: () => Promise<{ sim_time_min: number }> } = {
    getSimClock: () => getSimClock(),
    getFleet: () => getFleet(),
  },
): Promise<SimClockResponse> {
  try {
    return await api.getSimClock();
  } catch {
    const fleet = await api.getFleet();
    return {
      sim_time_min: fleet.sim_time_min,
      speed: FALLBACK_MIN_PER_S,
      epoch: SIM_EPOCH,
      simulated: true,
    };
  }
}

/** The app-wide sim clock. */
export const useSimClockStore = createSimClockStore({
  now: () => performance.now(),
  fetchClock: () => readBackendClock(),
  prefersReducedMotion: () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false,
});
