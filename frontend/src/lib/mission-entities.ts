// Maps an open mission to what the globe draws: its region outline and its planned targets.
import type { Bbox } from "@/types/hotspot";
import type { Mission, MissionPlan } from "@/types/mission";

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
