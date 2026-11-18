// Unit tests for the sim clock store, driven by a fake real clock and a fake backend reading.
import { describe, expect, it, vi } from "vitest";

import type { SimClockResponse } from "@/types/fleet";

import { createSimClockStore, readBackendClock } from "./sim-clock";

/** Backend reading: sim minute 1000 at 1 simulated minute per real second. */
function reading(simTimeMin = 1000, speed = 1): SimClockResponse {
  return { sim_time_min: simTimeMin, speed, epoch: "2026-01-01T00:00:00Z", simulated: true };
}

/** A store on a fake clock; `advance(s)` moves real time forward by `s` seconds. */
function setup({ reducedMotion = false, backend = reading() } = {}) {
  let nowMs = 0;
  const fetchClock = vi.fn(() => Promise.resolve(backend));
  const store = createSimClockStore({
    now: () => nowMs,
    fetchClock,
    prefersReducedMotion: () => reducedMotion,
  });
  return {
    store,
    fetchClock,
    advance: (seconds: number) => {
      nowMs += seconds * 1000;
    },
    time: () => store.getState().currentSimTimeMin(),
  };
}

describe("live mode", () => {
  it("has no time before the backend has answered", () => {
    expect(setup().time()).toBeNull();
  });

  it("follows the backend clock at its speed without polling", async () => {
    const { store, advance, time, fetchClock } = setup();
    await store.getState().syncLive();

    advance(30);

    expect(time()).toBe(1030);
    expect(fetchClock).toHaveBeenCalledOnce();
  });

  it("shows the backend speed as a multiple of real time", async () => {
    const { store } = setup({ backend: reading(1000, 5) });

    await store.getState().syncLive();

    expect(store.getState().speed).toBe(300);
  });

  it("takes the midpoint of the request as the moment of the reading", async () => {
    let nowMs = 0;
    const store = createSimClockStore({
      now: () => nowMs,
      fetchClock: () => {
        nowMs += 400;
        return Promise.resolve(reading(1000, 1));
      },
      prefersReducedMotion: () => false,
    });

    await store.getState().syncLive();

    // The reading is 200 ms old by the time the request returns.
    expect(store.getState().currentSimTimeMin()).toBeCloseTo(1000 + 0.2 * 1, 6);
  });

  it("stays without a time when the backend is unreachable", async () => {
    const { store } = setup();
    const failing = createSimClockStore({
      now: () => 0,
      fetchClock: () => Promise.reject(new Error("down")),
      prefersReducedMotion: () => false,
    });

    await expect(failing.getState().syncLive()).resolves.toBe(false);
    expect(failing.getState().currentSimTimeMin()).toBeNull();
    expect(store.getState().live).toBe(true);
  });
});

describe("pause and play", () => {
  it("freezes the time when paused", async () => {
    const { store, advance, time } = setup();
    await store.getState().syncLive();
    advance(10);

    store.getState().pause();
    const frozen = time();
    advance(60);

    expect(frozen).toBe(1010);
    expect(time()).toBe(1010);
    expect(store.getState().playing).toBe(false);
    expect(store.getState().live).toBe(false);
  });

  it("resumes from the same sim time when played", async () => {
    const { store, advance, time } = setup();
    await store.getState().syncLive();
    advance(10);
    store.getState().pause();
    advance(60);

    store.getState().play();
    advance(5);

    expect(time()).toBe(1015);
  });

  it("toggles between playing and paused", async () => {
    const { store } = setup();
    await store.getState().syncLive();

    store.getState().togglePlay();
    expect(store.getState().playing).toBe(false);

    store.getState().togglePlay();
    expect(store.getState().playing).toBe(true);
  });

  it("does not move the displayed time backwards when pausing or resuming", async () => {
    const { store, advance, time } = setup();
    await store.getState().syncLive();
    const samples: number[] = [];

    for (const action of ["pause", "play", "pause", "play"] as const) {
      advance(1);
      store.getState()[action]();
      samples.push(time() as number);
    }

    expect(samples).toEqual([...samples].sort((a, b) => a - b));
  });
});

describe("speed", () => {
  it("leaves live mode and runs on the local clock at the chosen speed", async () => {
    const { store, advance, time } = setup();
    await store.getState().syncLive();

    store.getState().setSpeed(300);
    advance(2);

    expect(store.getState().live).toBe(false);
    // 300x is 5 sim minutes per real second.
    expect(time()).toBe(1010);
  });

  it("takes effect on the next frame without a jump", async () => {
    const { store, advance, time } = setup();
    await store.getState().syncLive();
    advance(10);
    const before = time() as number;

    store.getState().setSpeed(1200);
    expect(time()).toBe(before);
    advance(1);

    // 1200x is 20 sim minutes per real second.
    expect(time()).toBe(before + 20);
  });

  it("resumes playing when a speed is chosen while paused", async () => {
    const { store, advance, time } = setup();
    await store.getState().syncLive();
    store.getState().pause();

    store.getState().setSpeed(60);
    advance(3);

    expect(store.getState().playing).toBe(true);
    expect(time()).toBe(1003);
  });
});

describe("return to live", () => {
  it("brings the time back to the backend clock", async () => {
    const { store, advance, time } = setup();
    await store.getState().syncLive();
    store.getState().setSpeed(1200);
    advance(30);
    expect(time()).toBe(1000 + 30 * 20);

    await store.getState().goLive();

    // The fake backend still answers sim minute 1000 at this instant.
    expect(store.getState().live).toBe(true);
    expect(time()).toBe(1000);
    advance(10);
    expect(time()).toBe(1010);
  });

  it("stays on the local clock when the backend cannot be read", async () => {
    let fail = false;
    const store = createSimClockStore({
      now: () => 0,
      fetchClock: () => (fail ? Promise.reject(new Error("down")) : Promise.resolve(reading())),
      prefersReducedMotion: () => false,
    });
    await store.getState().syncLive();
    store.getState().setSpeed(60);
    fail = true;

    await store.getState().goLive();

    expect(store.getState().live).toBe(false);
  });
});

describe("reduced motion", () => {
  it("starts paused at the backend time", async () => {
    const { store, advance, time } = setup({ reducedMotion: true });

    store.getState().start();
    await store.getState().syncLive();
    advance(60);

    expect(store.getState().playing).toBe(false);
    expect(store.getState().live).toBe(false);
    expect(time()).toBe(1000);
  });

  it("starts live and playing when motion is not reduced", () => {
    const { store } = setup();

    store.getState().start();

    expect(store.getState().playing).toBe(true);
    expect(store.getState().live).toBe(true);
  });
});

describe("tick", () => {
  it("samples the current time into simTimeMin", async () => {
    const { store, advance } = setup();
    await store.getState().syncLive();
    advance(4);

    store.getState().tick();

    expect(store.getState().simTimeMin).toBe(1004);
  });
});

describe("readBackendClock", () => {
  it("uses /sim/clock when it answers", async () => {
    const getFleet = vi.fn();

    const result = await readBackendClock({ getSimClock: () => Promise.resolve(reading(500, 5)), getFleet });

    expect(result.sim_time_min).toBe(500);
    expect(result.speed).toBe(5);
    expect(getFleet).not.toHaveBeenCalled();
  });

  it("falls back to the sim time in /fleet when /sim/clock is missing", async () => {
    const result = await readBackendClock({
      getSimClock: () => Promise.reject(new Error("404")),
      getFleet: () => Promise.resolve({ sim_time_min: 777 }),
    });

    expect(result.sim_time_min).toBe(777);
    expect(result.speed).toBe(1);
  });

  it("fails when neither endpoint answers", async () => {
    await expect(
      readBackendClock({
        getSimClock: () => Promise.reject(new Error("down")),
        getFleet: () => Promise.reject(new Error("down")),
      }),
    ).rejects.toThrow("down");
  });
});

describe("seek", () => {
  it("leaves live mode and plays on from the given time", async () => {
    const { store, advance, time } = setup();
    await store.getState().syncLive();

    store.getState().seek(500);
    advance(10);

    expect(store.getState().live).toBe(false);
    expect(store.getState().playing).toBe(true);
    // The live speed was 1 minute per second, shown as a speed of 60.
    expect(time()).toBe(510);
  });

  it("plays at the speed it is given", () => {
    const { store, advance, time } = setup();

    store.getState().seek(500, 300);
    advance(10);

    expect(time()).toBe(550);
    expect(store.getState().speed).toBe(300);
  });

  it("starts playing even when the clock was paused", async () => {
    const { store, advance, time } = setup();
    await store.getState().syncLive();
    store.getState().pause();

    store.getState().seek(500);
    advance(60);

    expect(time()).toBe(560);
  });

  it("can go live again afterwards", async () => {
    const { store } = setup();
    store.getState().seek(500);

    await store.getState().goLive();

    expect(store.getState().live).toBe(true);
  });
});
