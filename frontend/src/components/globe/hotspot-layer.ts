// Hotspots on the globe: 6 px outlined squares in `signal-fire`, selectable by click.
import {
  Cartesian2,
  Cartesian3,
  CallbackProperty,
  Entity,
  HorizontalOrigin,
  ScreenSpaceEventHandler,
  ScreenSpaceEventType,
  VerticalOrigin,
  type Viewer,
} from "cesium";

import { hotspotMarker, hotspotsKey } from "@/lib/hotspot-entities";
import { useHotspotStore } from "@/stores/hotspots";
import type { Hotspot } from "@/types/hotspot";

import { createSquareImage, type MarkerImage } from "./marker-image";

/** How far from a click, in CSS pixels, a hotspot still counts as clicked. */
const PICK_TOLERANCE_PX = 10;
const HOTSPOT_PREFIX = "hotspot-";

/** Colours for the layer, read from the design tokens by the caller. */
export interface HotspotLayerStyle {
  fire: string;
  select: string;
}

/**
 * Adds a marker for every hotspot in the store and keeps them in step with it.
 * Returns a function that removes everything it added.
 */
export function addHotspotLayer(viewer: Viewer, style: HotspotLayerStyle): () => void {
  const { scene, entities } = viewer;
  const normal = createSquareImage(style.fire, false);
  const selected = createSquareImage(style.select, true);

  let shapeKey = "";
  let added: Entity[] = [];

  const imageFor = (hotspot: Hotspot): MarkerImage =>
    hotspotMarker(hotspot, useHotspotStore.getState().selectedHotspotId).selected
      ? selected
      : normal;

  const build = (hotspot: Hotspot): Entity => {
    const { latDeg, lonDeg } = hotspotMarker(hotspot, null);
    return new Entity({
      id: `${HOTSPOT_PREFIX}${hotspot.id}`,
      position: Cartesian3.fromDegrees(lonDeg, latDeg),
      billboard: {
        image: new CallbackProperty(() => imageFor(hotspot).canvas, false) as never,
        scale: new CallbackProperty(() => imageFor(hotspot).scale, false) as never,
        verticalOrigin: VerticalOrigin.CENTER,
        horizontalOrigin: HorizontalOrigin.CENTER,
      },
    });
  };

  /** Rebuilds the entities when a hotspot is added, removed or moved. */
  const sync = () => {
    const hotspots = useHotspotStore.getState().hotspots ?? [];
    const key = hotspotsKey(hotspots);
    if (key === shapeKey) return;
    shapeKey = key;
    for (const entity of added) entities.remove(entity);
    added = hotspots.map(build);
    for (const entity of added) entities.add(entity);
  };

  sync();
  const unsubscribe = useHotspotStore.subscribe(sync);

  // Clicking a hotspot selects it. Satellites are handled by their own layer.
  const handler = new ScreenSpaceEventHandler(scene.canvas);
  handler.setInputAction((click: { position: Cartesian2 }) => {
    const hits = scene.drillPick(click.position, 10, PICK_TOLERANCE_PX, PICK_TOLERANCE_PX);
    for (const hit of hits) {
      const entity: unknown = hit.id;
      if (entity instanceof Entity && entity.id.startsWith(HOTSPOT_PREFIX)) {
        useHotspotStore.getState().select(Number(entity.id.slice(HOTSPOT_PREFIX.length)));
        return;
      }
    }
  }, ScreenSpaceEventType.LEFT_CLICK);

  return () => {
    handler.destroy();
    unsubscribe();
    for (const entity of added) entities.remove(entity);
  };
}
