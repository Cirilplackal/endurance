// Unit tests for the mission outline and target helpers.
import { describe, expect, it } from "vitest";

import { makeAssignment, makeMission, makePlan } from "./mission-factory";
import { framingBox, missionLayerKey, plannedTargetIds, regionRing } from "./mission-entities";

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
