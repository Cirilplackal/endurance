// Sensor footprints on the globe: a `signal-select` outline with an 8% fill under each satellite
// that the open mission assigns. Follows the satellites by the orbit formula and the sim clock.
// The fill is one circle mesh built once and turned into place each frame; rebuilding a polygon
// every frame cost about 12 ms per footprint.
import {
  CallbackProperty,
  Cartesian3,
  Color,
  ColorGeometryInstanceAttribute,
  EllipseGeometry,
  Entity,
  GeometryInstance,
  Matrix3,
  Matrix4,
  PerInstanceColorAppearance,
  Primitive,
  type Viewer,
} from "cesium";

import { footprintRadiusM, footprintRing, footprintRotation } from "@/lib/footprint";
import { fleetShapeKey } from "@/lib/globe-entities";
import { assignedSatelliteIds } from "@/lib/mission-entities";
import { position } from "@/lib/orbit";
import { useFleetStore } from "@/stores/fleet";
import { selectOpenMission, useMissionStore } from "@/stores/missions";
import { useSimClockStore } from "@/stores/sim-clock";
import type { FleetSatellite } from "@/types/fleet";

/** Outline width, in CSS pixels, and the fill opacity: 0.75 px and 8%, from the design system. */
const OUTLINE_WIDTH_PX = 0.75;
const FILL_ALPHA = 0.08;
/** Segments in the circle; 64 keeps an 8 degree radius smooth. */
const RING_STEPS = 64;

/** Colour for the layer, read from the design tokens by the caller. */
export interface FootprintLayerStyle {
  select: string;
}

/**
 * Draws a footprint under each satellite assigned by the open mission, and none when no mission
 * is open. Returns a function that removes everything it added.
 */
export function addFootprintLayer(viewer: Viewer, style: FootprintLayerStyle): () => void {
  const { scene, entities } = viewer;
  const outline = Color.fromCssColorString(style.select);
  const fill = outline.withAlpha(FILL_ALPHA);

  const rings = new Map<number, Cartesian3[]>();
  const fills = new Map<number, Primitive>();
  let tracked: FleetSatellite[] = [];
  let shapeKey = "";
  let added: Entity[] = [];

  /** Moves every footprint to where its satellite is at the display sim time. */
  const update = () => {
    const tMin = useSimClockStore.getState().currentSimTimeMin();
    if (tMin === null) return;
    for (const sat of tracked) {
      const here = position(sat, tMin);
      const ring = footprintRing(here.latDeg, here.lonDeg, sat.footprint_radius_deg, RING_STEPS);
      rings.set(sat.id, Cartesian3.fromDegreesArray(ring.flat()));
      const primitive = fills.get(sat.id);
      if (primitive) primitive.modelMatrix = turnTo(here.latDeg, here.lonDeg);
    }
  };

  /** The matrix that turns a circle built at latitude 0, longitude 0 to (`latDeg`, `lonDeg`). */
  const turnTo = (latDeg: number, lonDeg: number): Matrix4 => {
    const [a, b, c, d, e, f, g, h, i] = footprintRotation(latDeg, lonDeg);
    return Matrix4.fromRotationTranslation(new Matrix3(a, b, c, d, e, f, g, h, i), Cartesian3.ZERO);
  };

  const buildFill = (sat: FleetSatellite): Primitive =>
    new Primitive({
      geometryInstances: new GeometryInstance({
        geometry: new EllipseGeometry({
          center: Cartesian3.fromDegrees(0, 0),
          semiMajorAxis: footprintRadiusM(sat.footprint_radius_deg),
          semiMinorAxis: footprintRadiusM(sat.footprint_radius_deg),
          vertexFormat: PerInstanceColorAppearance.VERTEX_FORMAT,
        }),
        attributes: { color: ColorGeometryInstanceAttribute.fromColor(fill) },
      }),
      appearance: new PerInstanceColorAppearance({ translucent: true, closed: false, flat: true }),
      asynchronous: false,
      allowPicking: false,
    });

  const build = (sat: FleetSatellite): Entity[] => {
    const positions = () => rings.get(sat.id);
    return [
      new Entity({
        id: `footprint-outline-${sat.id}`,
        polyline: {
          positions: new CallbackProperty(() => positions() ?? [], false) as never,
          width: OUTLINE_WIDTH_PX,
          material: outline,
        },
      }),
    ];
  };

  const clearFills = () => {
    for (const primitive of fills.values()) scene.primitives.remove(primitive);
    fills.clear();
  };

  /** Rebuilds the footprints when the open mission, its satellites or their orbits change. */
  const sync = () => {
    const mission = selectOpenMission(useMissionStore.getState());
    const fleet = useFleetStore.getState().fleet?.satellites ?? [];
    const wanted = new Set(assignedSatelliteIds(mission?.plan ?? null));
    const satellites = fleet.filter((sat) => wanted.has(sat.id));
    const key = `${mission?.id ?? ""}|${fleetShapeKey(satellites)}`;
    if (key === shapeKey) return;
    shapeKey = key;

    for (const entity of added) entities.remove(entity);
    clearFills();
    rings.clear();
    tracked = satellites;
    for (const sat of satellites) {
      const primitive = scene.primitives.add(buildFill(sat)) as Primitive;
      fills.set(sat.id, primitive);
    }
    update();
    added = satellites.flatMap(build);
    for (const entity of added) entities.add(entity);
  };

  sync();
  const unsubscribeMissions = useMissionStore.subscribe(sync);
  const unsubscribeFleet = useFleetStore.subscribe(sync);
  const stopFrames = scene.preRender.addEventListener(update);

  return () => {
    stopFrames();
    unsubscribeMissions();
    unsubscribeFleet();
    for (const entity of added) entities.remove(entity);
    clearFills();
  };
}
