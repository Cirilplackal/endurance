// Unit tests for the mission outline and target helpers.
import { describe, expect, it } from "vitest";

import { makeSatellite } from "./fleet-factory";
import { makeHotspot } from "./hotspot-factory";
import {
  assignedSatelliteIds,
  capturesPassed,
  firstCaptureByHotspot,
  framingBox,
  isObserved,
  MAX_PLAYED_STEP_MIN,
  missionLayerKey,
  observedAtMin,
  observedCount,
  plannedTargetIds,
  regionRing,
  REPLAY_LEAD_S,
  replayPlan,
} from "./mission-entities";
import { makeAssignment, makeMission, makeObservation, makePlan } from "./mission-factory";
import { position } from "./orbit";

describe("regionRing", () => {
  it("is a closed ring of longitude and latitude pairs", () => {
    expect(regionRing([-130, 34, -114, 46])).toEqual([
      -130, 34, -114, 34, -114, 46, -130, 46, -130, 34,
    ]);
  });

  it("runs the short way across the antimeridian", () => {
    const ring = regionRing([170, -10, -170, 10]);

    expect(ring.slice(2, 4)).toEqual([190, -10]);
    expect(ring.slice(0, 2)).toEqual(ring.slice(-2));
  });
});

describe("plannedTargetIds", () => {
  it("lists each hotspot once, in plan order", () => {
    const plan = makePlan({
      assignments: [
        makeAssignment({ hotspot_id: 5 }),
        makeAssignment({ hotspot_id: 2 }),
        makeAssignment({ hotspot_id: 5, satellite_id: 1 }),
      ],
    });

    expect(plannedTargetIds(plan)).toEqual([5, 2]);
  });

  it("is empty without a plan", () => {
    expect(plannedTargetIds(null)).toEqual([]);
  });
});

describe("missionLayerKey", () => {
  it("is empty when no mission is open", () => {
    expect(missionLayerKey(undefined)).toBe("");
  });

  it("changes when the plan gets a new target and not when only the status changes", () => {
    const before = missionLayerKey(makeMission());

    expect(missionLayerKey(makeMission({ status: "executing" }))).toBe(before);
    expect(missionLayerKey(makeMission({ plan: makePlan({ assignments: [] }) }))).not.toBe(before);
  });
});

describe("framingBox", () => {
  const wide = { clientWidth: 916, clientHeight: 396 };

  it("keeps the region in the middle", () => {
    const [west, south, east, north] = framingBox([-130, 34, -114, 46], wide);

    expect((west + east) / 2).toBeCloseTo(-122);
    expect((south + north) / 2).toBeCloseTo(40);
  });

  it("is tall enough for the region plus a margin on both sides", () => {
    const [, south, , north] = framingBox([-130, 34, -114, 46], wide);

    expect(north - south).toBeCloseTo(12 * 2.2);
  });

  it("stretches the width on a wide canvas so the height fits too", () => {
    const [west, , east] = framingBox([-130, 34, -114, 46], wide);

    // The region is 16 degrees wide; the box is wider than its own margin would make it.
    expect(east - west).toBeGreaterThan(16 * 2.2);
  });

  it("does not shrink below the region plus its margin on a tall canvas", () => {
    const [west, , east] = framingBox([-130, 34, -114, 46], { clientWidth: 300, clientHeight: 900 });

    expect(east - west).toBeCloseTo(16 * 2.2);
  });

  it("runs the short way across the antimeridian", () => {
    const [west, , east] = framingBox([170, -10, -170, 10], wide);

    expect(east).toBeGreaterThan(180);
    expect(west).toBeLessThan(170);
  });

  it("copes with a canvas that has no height yet", () => {
    const box = framingBox([-130, 34, -114, 46], { clientWidth: 0, clientHeight: 0 });

    expect(box.every(Number.isFinite)).toBe(true);
  });
});

describe("assignedSatelliteIds", () => {
  it("lists each satellite once, in plan order", () => {
    const plan = makePlan({
      assignments: [
        makeAssignment({ satellite_id: 3 }),
        makeAssignment({ satellite_id: 1 }),
        makeAssignment({ satellite_id: 3, hotspot_id: 9 }),
      ],
    });

    expect(assignedSatelliteIds(plan)).toEqual([3, 1]);
  });

  it("is empty without a plan", () => {
    expect(assignedSatelliteIds(null)).toEqual([]);
  });
});

describe("firstCaptureByHotspot", () => {
  it("keeps the earliest capture time of each hotspot", () => {
    const first = firstCaptureByHotspot([
      makeObservation({ id: 1, hotspot_id: 5, captured_at_min: 300 }),
      makeObservation({ id: 2, hotspot_id: 5, captured_at_min: 200 }),
      makeObservation({ id: 3, hotspot_id: 6, captured_at_min: 250 }),
    ]);

    expect([...first]).toEqual([
      [5, 200],
      [6, 250],
    ]);
  });
});

describe("observedAtMin", () => {
  it("is null for a hotspot nothing captured", () => {
    expect(observedAtMin(makeHotspot({ id: 5 }), new Map())).toBeNull();
  });

  it("takes the server value, the open mission value, or the earlier of the two", () => {
    const served = makeHotspot({ id: 5, observed_at_min: 400 });

    expect(observedAtMin(served, new Map())).toBe(400);
    expect(observedAtMin(makeHotspot({ id: 5 }), new Map([[5, 300]]))).toBe(300);
    expect(observedAtMin(served, new Map([[5, 300]]))).toBe(300);
    expect(observedAtMin(served, new Map([[5, 500]]))).toBe(400);
  });
});

describe("isObserved", () => {
  it("is false for a hotspot nothing captured, replay or not", () => {
    expect(isObserved(null, null)).toBe(false);
    expect(isObserved(null, 1000)).toBe(false);
  });

  it("is true at once outside a replay", () => {
    expect(isObserved(500, null)).toBe(true);
  });

  it("fills in a replay once the clock reaches the capture, and stays filled", () => {
    expect(isObserved(500, 499.9)).toBe(false);
    expect(isObserved(500, 500)).toBe(true);
    expect(isObserved(500, 9000)).toBe(true);
  });
});

describe("observedCount", () => {
  const hotspots = [
    makeHotspot({ id: 1, observed_at_min: 100 }),
    makeHotspot({ id: 2 }),
    makeHotspot({ id: 3 }),
  ];

  it("counts the hotspots with a capture, from the server or the open mission", () => {
    expect(observedCount(hotspots, new Map([[3, 200]]), null)).toBe(2);
  });

  it("counts only the captures the replay clock has reached", () => {
    const open = new Map([[3, 200]]);

    expect(observedCount(hotspots, open, 150)).toBe(1);
    expect(observedCount(hotspots, open, 200)).toBe(2);
  });

  it("equals the number of distinct hotspots in the mission captures", () => {
    const captures = [
      makeObservation({ id: 1, hotspot_id: 2, captured_at_min: 10 }),
      makeObservation({ id: 2, hotspot_id: 2, captured_at_min: 90 }),
      makeObservation({ id: 3, hotspot_id: 3, captured_at_min: 50 }),
    ];

    expect(observedCount(hotspots.slice(1), firstCaptureByHotspot(captures), null)).toBe(2);
  });
});

describe("capturesPassed", () => {
  const captures = [
    makeObservation({ id: 1, captured_at_min: 100 }),
    makeObservation({ id: 2, captured_at_min: 104 }),
    makeObservation({ id: 3, captured_at_min: 200 }),
  ];

  it("returns the captures between two clock readings, the later end included", () => {
    expect(capturesPassed(captures, 99, 100).map((c) => c.id)).toEqual([1]);
    expect(capturesPassed(captures, 100, 105).map((c) => c.id)).toEqual([2]);
    expect(capturesPassed(captures, 99, 105).map((c) => c.id)).toEqual([1, 2]);
  });

  it("returns nothing when the clock did not move or went backwards", () => {
    expect(capturesPassed(captures, 100, 100)).toEqual([]);
    expect(capturesPassed(captures, 110, 90)).toEqual([]);
  });

  it("returns nothing for a jump, so seeking does not flash every capture", () => {
    expect(capturesPassed(captures, 0, 1000)).toEqual([]);
    expect(capturesPassed(captures, 99, 99 + MAX_PLAYED_STEP_MIN + 1)).toEqual([]);
  });
});

describe("replayPlan", () => {
  const speeds = [1, 60, 300, 1200];
  const at = (...times: number[]) =>
    times.map((captured_at_min, id) => makeObservation({ id, captured_at_min }));

  it("is null without captures", () => {
    expect(replayPlan([], speeds)).toBeNull();
  });

  it("starts two real seconds before the first capture, whatever the order of the list", () => {
    const plan = replayPlan(at(500, 300, 400), speeds);

    expect(plan?.startMin).toBe(300 - (REPLAY_LEAD_S * (plan?.speed ?? 0)) / 60);
  });

  it("picks the slowest speed that plays the run in about 40 real seconds", () => {
    // 10 sim minutes = 600 s: 60 plays it in 10 s.
    expect(replayPlan(at(100, 110), speeds)?.speed).toBe(60);
    // 100 sim minutes = 6000 s: 300 plays it in 20 s, 60 would take 100 s.
    expect(replayPlan(at(100, 200), speeds)?.speed).toBe(300);
  });

  it("uses the fastest speed for a run too long for any", () => {
    expect(replayPlan(at(0, 5000), speeds)?.speed).toBe(1200);
  });

  it("gives the lead in real time at the chosen speed", () => {
    expect(replayPlan(at(100, 110), speeds)?.startMin).toBe(100 - 2);
    expect(replayPlan(at(0, 5000), speeds)?.startMin).toBe(0 - 40);
  });

  it("plays a single capture, or captures at one instant, at the slowest speed", () => {
    expect(replayPlan(at(100), speeds)?.speed).toBe(1);
    expect(replayPlan(at(100, 100, 100), speeds)?.speed).toBe(1);
  });
});

describe("a stored capture on the globe", () => {
  // Stored by the backend engine for a satellite with these elements; the globe computes the
  // same position from the sim time alone, so replay shows each capture where it happened.
  const pegasus = makeSatellite({ id: 3, inclination_deg: 60, raan_deg: 0, period_min: 92, phase_rad: 0 });

  it.each([
    { at: 27705121.1, lat: -36.54237320687948, lon: -34.94204110279679 },
    { at: 27711399.5, lat: -40.748099757464175, lon: -39.70600403100252 },
  ])("puts the satellite within 0.1 degrees of the stored position at minute $at", ({ at, lat, lon }) => {
    const capture = makeObservation({ satellite_id: 3, captured_at_min: at, footprint_lat: lat, footprint_lon: lon });

    const here = position(pegasus, capture.captured_at_min);

    expect(Math.abs(here.latDeg - capture.footprint_lat)).toBeLessThan(0.1);
    expect(Math.abs(here.lonDeg - capture.footprint_lon)).toBeLessThan(0.1);
  });
});
