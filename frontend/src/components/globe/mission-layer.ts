// The open mission on the globe: its region outlined in `signal-select`, its planned targets marked.
import { Cartesian3, Color, Entity, HorizontalOrigin, Rectangle, VerticalOrigin, type Viewer } from "cesium";

import { framingBox, missionLayerKey, plannedTargetIds, regionRing } from "@/lib/mission-entities";
import { useHotspotStore } from "@/stores/hotspots";
import { selectOpenMission, useMissionStore } from "@/stores/missions";

import { createSquareImage } from "./marker-image";

/** Width of the region outline, in CSS pixels. */
const OUTLINE_WIDTH_PX = 1.5;

/** Colours for the layer, read from the design tokens by the caller. */
export interface MissionLayerStyle {
  select: string;
}

/**
 * Draws the open mission and keeps it in step with the stores. Opening a mission frames its region
 * once. Returns a function that removes everything it added.
 */
export function addMissionLayer(viewer: Viewer, style: MissionLayerStyle): () => void {
  const { entities, camera } = viewer;
  const marker = createSquareImage(style.select, true);
  const outlineColour = Color.fromCssColorString(style.select);

  let shapeKey = "";
  let framedId: number | null = null;
  let added: Entity[] = [];

  const sync = () => {
    const mission = selectOpenMission(useMissionStore.getState());
    const hotspots = useHotspotStore.getState().hotspots ?? [];
    const targets = plannedTargetIds(mission?.plan ?? null);
    // The hotspot list can arrive after the plan, so the key covers which targets are known.
    const known = hotspots.filter((h) => targets.includes(h.id)).map((h) => h.id);
    const key = `${missionLayerKey(mission)}|${known.join(",")}`;
    if (key === shapeKey) return;
    shapeKey = key;

    for (const entity of added) entities.remove(entity);
    added = [];
    if (!mission) {
      framedId = null;
      return;
    }

    added.push(
      new Entity({
        id: `mission-region-${mission.id}`,
        polyline: {
          positions: Cartesian3.fromDegreesArray(regionRing(mission.region_bbox)),
          width: OUTLINE_WIDTH_PX,
          material: outlineColour,
        },
      }),
    );
    for (const hotspot of hotspots.filter((h) => targets.includes(h.id))) {
      added.push(
        new Entity({
          id: `mission-target-${hotspot.id}`,
          position: Cartesian3.fromDegrees(hotspot.lon, hotspot.lat),
          billboard: {
            image: marker.canvas as never,
            scale: marker.scale,
            verticalOrigin: VerticalOrigin.CENTER,
            horizontalOrigin: HorizontalOrigin.CENTER,
          },
        }),
      );
    }
    for (const entity of added) entities.add(entity);

    // Frame the region once per mission, instantly: nothing but the simulation animates.
    if (framedId !== mission.id) {
      framedId = mission.id;
      const [west, south, east, north] = framingBox(mission.region_bbox, viewer.canvas);
      camera.setView({ destination: Rectangle.fromDegrees(west, south, east, north) });
    }
  };

  sync();
  const unsubscribeMissions = useMissionStore.subscribe(sync);
  const unsubscribeHotspots = useHotspotStore.subscribe(sync);

  return () => {
    unsubscribeMissions();
    unsubscribeHotspots();
    for (const entity of added) entities.remove(entity);
  };
}
