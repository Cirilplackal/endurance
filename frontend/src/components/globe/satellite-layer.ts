// Satellites and orbit lines on the globe, drawn from the fleet store and the orbit formula.
// Positions are computed every frame from orbital elements; no request is made per frame.
import {
  ArcType,
  CallbackProperty,
  Cartesian2,
  Cartesian3,
  Color,
  Entity,
  HorizontalOrigin,
  LabelStyle,
  ScreenSpaceEventHandler,
  ScreenSpaceEventType,
  VerticalOrigin,
  type Viewer,
} from "cesium";

import { displaySimTimeMin } from "@/lib/display-clock";
import { fleetShapeKey, orbitLine, satelliteMarker, type SatelliteMarker } from "@/lib/globe-entities";
import { useFleetStore } from "@/stores/fleet";
import type { FleetSatellite } from "@/types/fleet";

import { createMarkerImage, type MarkerImage } from "./marker-image";

/** Orbit line width, in CSS pixels. */
const ORBIT_WIDTH_PX = 0.75;
/** Orbit line opacity in front of the globe and behind it. */
const ORBIT_ALPHA_FRONT = 0.45;
const ORBIT_ALPHA_BEHIND = 0.22;
/** Label size in CSS pixels, and its offset to the right of the marker. */
const LABEL_FONT_PX = 11;
const LABEL_OFFSET = new Cartesian2(14, 0);
/** How far from a click, in CSS pixels, a satellite still counts as clicked. */
const PICK_TOLERANCE_PX = 12;

const SAT_PREFIX = "sat-";

/** Colours and font for the layer, read from the design tokens by the caller. */
export interface SatelliteLayerStyle {
  ink: string;
  select: string;
  font: string;
}

/**
 * Adds satellites and orbit lines to `viewer` and keeps them in step with the fleet store.
 * Returns a function that removes everything it added.
 */
export function addSatelliteLayer(viewer: Viewer, style: SatelliteLayerStyle): () => void {
  const { scene, entities } = viewer;
  const white = createMarkerImage(style.ink, false);
  const blue = createMarkerImage(style.select, true);
  const inkColour = Color.fromCssColorString(style.ink);
  const selectColour = Color.fromCssColorString(style.select);

  const markers = new Map<number, SatelliteMarker>();
  const lines = new Map<number, Cartesian3[]>();
  let satellites: FleetSatellite[] = [];
  let shapeKey = "";
  let anchor: { simMin: number; startMs: number } | null = null;
  let added: Entity[] = [];

  /** Recomputes every marker and orbit line for the display sim time. */
  const update = () => {
    if (!anchor) return;
    const tMin = displaySimTimeMin(anchor.simMin, performance.now() - anchor.startMs);
    const selectedId = useFleetStore.getState().selectedSatelliteId;
    for (const sat of satellites) {
      markers.set(sat.id, satelliteMarker(sat, tMin, sat.id === selectedId));
      lines.set(
        sat.id,
        orbitLine(sat, tMin).map((p) => Cartesian3.fromDegrees(p.lonDeg, p.latDeg, p.altitudeM)),
      );
    }
  };

  const imageFor = (id: number): MarkerImage => (markers.get(id)?.selected ? blue : white);

  const build = (sat: FleetSatellite): Entity[] => {
    const marker = new Entity({
      id: `${SAT_PREFIX}${sat.id}`,
      position: new CallbackProperty(() => {
        const m = markers.get(sat.id);
        return m ? Cartesian3.fromDegrees(m.lonDeg, m.latDeg, m.altitudeM) : undefined;
      }, false) as never,
      billboard: {
        image: new CallbackProperty(() => imageFor(sat.id).canvas, false) as never,
        scale: new CallbackProperty(() => imageFor(sat.id).scale, false) as never,
        verticalOrigin: VerticalOrigin.CENTER,
        horizontalOrigin: HorizontalOrigin.CENTER,
      },
      label: {
        text: new CallbackProperty(() => markers.get(sat.id)?.label ?? sat.callsign, false) as never,
        font: `${LABEL_FONT_PX}px ${style.font}`,
        fillColor: new CallbackProperty(
          () => (markers.get(sat.id)?.selected ? selectColour : inkColour),
          false,
        ) as never,
        style: LabelStyle.FILL,
        horizontalOrigin: HorizontalOrigin.LEFT,
        verticalOrigin: VerticalOrigin.CENTER,
        pixelOffset: LABEL_OFFSET,
      },
    });
    const orbit = new Entity({
      id: `orbit-${sat.id}`,
      polyline: {
        positions: new CallbackProperty(() => lines.get(sat.id) ?? [], false) as never,
        width: ORBIT_WIDTH_PX,
        arcType: ArcType.NONE,
        material: inkColour.withAlpha(ORBIT_ALPHA_FRONT),
        // Drawn where the globe hides the line.
        depthFailMaterial: inkColour.withAlpha(ORBIT_ALPHA_BEHIND),
      },
    });
    return [marker, orbit];
  };

  /** Rebuilds the entities when the satellites or their orbits change. */
  const sync = () => {
    const fleet = useFleetStore.getState().fleet;
    if (!fleet) return;
    if (!anchor) anchor = { simMin: fleet.sim_time_min, startMs: performance.now() };
    satellites = fleet.satellites;
    const key = fleetShapeKey(satellites);
    if (key === shapeKey) return;
    shapeKey = key;
    for (const entity of added) entities.remove(entity);
    added = satellites.flatMap(build);
    update();
    for (const entity of added) entities.add(entity);
  };

  sync();
  const unsubscribe = useFleetStore.subscribe(sync);
  const stopFrames = scene.preRender.addEventListener(update);

  // Clicking a satellite selects it in the fleet store.
  const handler = new ScreenSpaceEventHandler(scene.canvas);
  handler.setInputAction((click: { position: Cartesian2 }) => {
    // The orbit line runs through the marker and can be picked first, so look at every hit.
    const hits = scene.drillPick(click.position, 10, PICK_TOLERANCE_PX, PICK_TOLERANCE_PX);
    for (const hit of hits) {
      const entity: unknown = hit.id;
      if (entity instanceof Entity && entity.id.startsWith(SAT_PREFIX)) {
        useFleetStore.getState().select(Number(entity.id.slice(SAT_PREFIX.length)));
        return;
      }
    }
  }, ScreenSpaceEventType.LEFT_CLICK);

  return () => {
    handler.destroy();
    stopFrames();
    unsubscribe();
    for (const entity of added) entities.remove(entity);
  };
}
