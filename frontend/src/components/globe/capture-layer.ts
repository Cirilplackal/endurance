// Capture flashes on the globe: when the display clock passes a capture of the open mission, a thin
// line joins the satellite, where it was at that time, to the hotspot for half a second. The
// capture selected in the table keeps its line.
import { CallbackProperty, Cartesian3, Color, Entity, type Viewer } from "cesium";

import { capturesPassed } from "@/lib/mission-entities";
import { useFleetStore } from "@/stores/fleet";
import { useMissionStore } from "@/stores/missions";
import { useSimClockStore } from "@/stores/sim-clock";
import type { Observation } from "@/types/mission";

/** How long a capture line stays, in real milliseconds. */
export const FLASH_MS = 500;
/** Line width in CSS pixels. */
const LINE_WIDTH_PX = 1;
/** Altitude used if a satellite is not in the fleet store, in kilometres. */
const FALLBACK_ALTITUDE_KM = 500;

/** Colour for the layer, read from the design tokens by the caller. */
export interface CaptureLayerStyle {
  select: string;
}

/** True when the OS asks for reduced motion; the lines are then never drawn. */
function prefersReducedMotion(): boolean {
  return window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
}

/**
 * Keeps a hidden line for each capture of the open mission and shows it for `FLASH_MS` when the
 * display clock passes the capture. The line runs from the position stored in the capture
 * (degrees, at the satellite altitude) to the hotspot, so it matches the observation however
 * fast the clock runs. Returns a function that removes everything it added.
 */
export function addCaptureLayer(viewer: Viewer, style: CaptureLayerStyle): () => void {
  const { scene, entities } = viewer;
  const colour = Color.fromCssColorString(style.select);

  // When each capture line stops showing, by observation ID, as a `performance.now()` reading.
  const shownUntil = new Map<number, number>();
  let captures: readonly Observation[] = [];
  let shapeKey = "";
  let added: Entity[] = [];
  let previousMin: number | null = null;

  const build = (capture: Observation): Entity => {
    const satellite = useFleetStore
      .getState()
      .fleet?.satellites.find((s) => s.id === capture.satellite_id);
    const altitudeM = (satellite?.altitude_km ?? FALLBACK_ALTITUDE_KM) * 1000;
    return new Entity({
      id: `capture-line-${capture.id}`,
      polyline: {
        positions: [
          Cartesian3.fromDegrees(capture.footprint_lon, capture.footprint_lat, altitudeM),
          Cartesian3.fromDegrees(capture.hotspot_lon, capture.hotspot_lat),
        ],
        width: LINE_WIDTH_PX,
        material: colour,
        // The selected capture keeps its line, so the table row and the globe show the same one.
        show: new CallbackProperty(
          () =>
            useMissionStore.getState().selectedCaptureId === capture.id ||
            performance.now() < (shownUntil.get(capture.id) ?? 0),
          false,
        ) as never,
      },
    });
  };

  const sync = () => {
    const { openId, observations } = useMissionStore.getState();
    captures = openId === null ? [] : (observations[openId] ?? []);
    const key = `${openId ?? ""}|${captures.map((c) => c.id).join(",")}`;
    if (key === shapeKey) return;
    shapeKey = key;
    for (const entity of added) entities.remove(entity);
    shownUntil.clear();
    added = captures.map(build);
    for (const entity of added) entities.add(entity);
  };

  /** Each frame: start the lines of the captures the clock just passed. */
  const frame = () => {
    const nowMin = useSimClockStore.getState().currentSimTimeMin();
    if (nowMin === null) return;
    if (previousMin !== null && !prefersReducedMotion()) {
      const until = performance.now() + FLASH_MS;
      for (const capture of capturesPassed(captures, previousMin, nowMin)) {
        shownUntil.set(capture.id, until);
      }
    }
    previousMin = nowMin;
  };

  sync();
  const unsubscribe = useMissionStore.subscribe(sync);
  const stopFrames = scene.preRender.addEventListener(frame);

  return () => {
    stopFrames();
    unsubscribe();
    for (const entity of added) entities.remove(entity);
  };
}
