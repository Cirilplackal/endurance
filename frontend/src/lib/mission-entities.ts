// Maps an open mission to what the globe draws: its region outline and its planned targets.
import type { Bbox, Hotspot } from "@/types/hotspot";
import type { Mission, MissionPlan, Observation } from "@/types/mission";

/**
 * Returns the region as a closed ring of longitude and latitude pairs, in degrees, ready for
 * `Cartesian3.fromDegreesArray`. A box that crosses the antimeridian gets an east longitude past
 * 180 so the outline runs the short way round.
 */
export function regionRing(bbox: Bbox): number[] {
  const [west, south, east, north] = bbox;
  const farEast = east < west ? east + 360 : east;
  return [west, south, farEast, south, farEast, north, west, north, west, south];
}

/** Returns the distinct hotspot IDs a plan observes, in plan order. */
export function plannedTargetIds(plan: MissionPlan | null): number[] {
  if (!plan) return [];
  return [...new Set(plan.assignments.map((assignment) => assignment.hotspot_id))];
}

/** Returns a key that changes only when the outline or the targets change. */
export function missionLayerKey(mission: Mission | undefined): string {
  if (!mission) return "";
  return `${mission.id}:${mission.region_bbox.join(",")}:${plannedTargetIds(mission.plan).join(",")}`;
}

/** How far the camera frames beyond a region, as a fraction of its size on each side. */
const FRAMING_MARGIN = 0.6;

/**
 * The box to frame so the whole region fits a canvas, as [west, south, east, north] in degrees.
 * Cesium fits a rectangle by its width, so on a wide canvas the width is stretched until the
 * height fits too. East may exceed 180 for a region across the antimeridian.
 */
export function framingBox(
  bbox: Bbox,
  canvas: { clientWidth: number; clientHeight: number },
): [number, number, number, number] {
  const [west, south, east, north] = bbox;
  const farEast = east < west ? east + 360 : east;
  const midLat = (north + south) / 2;
  const heightDeg = (north - south) * (1 + 2 * FRAMING_MARGIN);
  const aspect = canvas.clientWidth / Math.max(1, canvas.clientHeight);
  // A degree of longitude is shorter than a degree of latitude away from the equator.
  const needDeg = (heightDeg * aspect) / Math.max(0.2, Math.cos((midLat * Math.PI) / 180));
  const widthDeg = Math.max((farEast - west) * (1 + 2 * FRAMING_MARGIN), needDeg);
  const midLon = (west + farEast) / 2;
  return [midLon - widthDeg / 2, midLat - heightDeg / 2, midLon + widthDeg / 2, midLat + heightDeg / 2];
}

/** Returns the distinct IDs of the satellites a plan uses, in plan order. */
export function assignedSatelliteIds(plan: MissionPlan | null): number[] {
  if (!plan) return [];
  return [...new Set(plan.assignments.map((assignment) => assignment.satellite_id))];
}

/** Returns the sim minute of each hotspot's first capture in `observations`, by hotspot ID. */
export function firstCaptureByHotspot(observations: readonly Observation[]): Map<number, number> {
  const first = new Map<number, number>();
  for (const capture of observations) {
    const known = first.get(capture.hotspot_id);
    if (known === undefined || capture.captured_at_min < known) {
      first.set(capture.hotspot_id, capture.captured_at_min);
    }
  }
  return first;
}

/**
 * Returns the sim minute a hotspot was first captured, from any mission, or null if never. The
 * server's value covers every mission; `open` adds the open mission's captures, which may be
 * newer than the last hotspot refresh.
 */
export function observedAtMin(hotspot: Hotspot, open: ReadonlyMap<number, number>): number | null {
  const times = [hotspot.observed_at_min, open.get(hotspot.id)].filter(
    (time): time is number => time !== null && time !== undefined,
  );
  return times.length === 0 ? null : Math.min(...times);
}

/**
 * Whether a hotspot is drawn filled. Outside a replay (`replayMin` null) a captured hotspot is
 * filled at once; in a replay it fills when the display clock reaches its first capture.
 */
export function isObserved(observedAt: number | null, replayMin: number | null): boolean {
  if (observedAt === null) return false;
  return replayMin === null || observedAt <= replayMin;
}

/** Counts the hotspots drawn filled; see `isObserved`. */
export function observedCount(
  hotspots: readonly Hotspot[],
  open: ReadonlyMap<number, number>,
  replayMin: number | null,
): number {
  return hotspots.filter((h) => isObserved(observedAtMin(h, open), replayMin)).length;
}

/** The largest clock step, in sim minutes, that still counts as playing through a capture. */
export const MAX_PLAYED_STEP_MIN = 10;

/**
 * Returns the captures whose time the display clock passed going from `fromMin` to `toMin`
 * (sim minutes): after `fromMin`, up to and including `toMin`. A jump larger than
 * `MAX_PLAYED_STEP_MIN`, or backwards, plays nothing, so seeking never flashes every capture.
 */
export function capturesPassed(
  observations: readonly Observation[],
  fromMin: number,
  toMin: number,
): Observation[] {
  if (toMin <= fromMin || toMin - fromMin > MAX_PLAYED_STEP_MIN) return [];
  return observations.filter((c) => c.captured_at_min > fromMin && c.captured_at_min <= toMin);
}

/** How long a replay runs before the first capture, in real seconds. */
export const REPLAY_LEAD_S = 2;

/** The longest a replay should take, in real seconds, when a speed is chosen for it. */
const REPLAY_TARGET_S = 40;

/** Where and how fast a replay of `observations` runs. */
export interface ReplayPlan {
  // Sim minutes since the epoch: `REPLAY_LEAD_S` of real time before the first capture.
  startMin: number;
  // Sim seconds per real second, one of the clock's speed options.
  speed: number;
}

/**
 * Returns the replay start and speed for `observations` (any order), or null if there are none.
 * The speed is the slowest of `speeds` that plays the whole run in about 40 real seconds, or the
 * fastest if none does. The start leaves two real seconds at that speed before the first capture.
 */
export function replayPlan(
  observations: readonly Observation[],
  speeds: readonly number[],
): ReplayPlan | null {
  if (observations.length === 0 || speeds.length === 0) return null;
  const times = observations.map((c) => c.captured_at_min);
  const first = Math.min(...times);
  const last = Math.max(...times);
  const runSimSeconds = (last - first) * 60;
  const ascending = [...speeds].sort((a, b) => a - b);
  const speed =
    ascending.find((option) => runSimSeconds / option + REPLAY_LEAD_S <= REPLAY_TARGET_S) ??
    ascending[ascending.length - 1];
  return { startMin: first - (REPLAY_LEAD_S * speed) / 60, speed };
}
