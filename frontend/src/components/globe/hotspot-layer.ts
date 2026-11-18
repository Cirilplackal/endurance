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
import { firstCaptureByHotspot, isObserved, observedAtMin } from "@/lib/mission-entities";
import { useHotspotStore } from "@/stores/hotspots";
import { replayClockMin, useMissionStore } from "@/stores/missions";
import type { Hotspot } from "@/types/hotspot";
import type { Observation } from "@/types/mission";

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
 * Adds a marker for every hotspot in the store and keeps them in step with it. A hotspot that has
 * been captured is drawn filled; during a replay it fills when the display clock reaches its
 * first capture. Returns a function that removes everything it added.
 */
export function addHotspotLayer(viewer: Viewer, style: HotspotLayerStyle): () => void {
  const { scene, entities } = viewer;
  const images = {
    normal: createSquareImage(style.fire, false),
    normalFilled: createSquareImage(style.fire, false, true),
    selected: createSquareImage(style.select, true),
    selectedFilled: createSquareImage(style.select, true, true),
  };

  let shapeKey = "";
  let added: Entity[] = [];
  // The latest hotspot rows by ID: entities outlive a refresh that only changes `observed_at_min`.
  let current = new Map<number, Hotspot>();
  // First capture of each hotspot by the open mission, and the replay time, set once per frame.
  let openCaptures: readonly Observation[] | undefined;
  let openFirst = new Map<number, number>();
  let replayMin: number | null = null;

  const update = () => {
    const { openId, observations } = useMissionStore.getState();
    const captures = openId === null ? undefined : observations[openId];
    if (captures !== openCaptures) {
      openCaptures = captures;
      openFirst = firstCaptureByHotspot(captures ?? []);
    }
    replayMin = replayClockMin();
  };

  const imageFor = (hotspot: Hotspot): MarkerImage => {
    const row = current.get(hotspot.id) ?? hotspot;
    const filled = isObserved(observedAtMin(row, openFirst), replayMin);
    const picked = hotspotMarker(row, useHotspotStore.getState().selectedHotspotId).selected;
    if (picked) return filled ? images.selectedFilled : images.selected;
    return filled ? images.normalFilled : images.normal;
  };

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
    current = new Map(hotspots.map((h) => [h.id, h]));
    const key = hotspotsKey(hotspots);
    if (key === shapeKey) return;
    shapeKey = key;
    for (const entity of added) entities.remove(entity);
    added = hotspots.map(build);
    for (const entity of added) entities.add(entity);
  };

  update();
  sync();
  const unsubscribe = useHotspotStore.subscribe(sync);
  const stopFrames = scene.preRender.addEventListener(update);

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
    stopFrames();
    unsubscribe();
    for (const entity of added) entities.remove(entity);
  };
}
