// The Cesium scene behind GlobeView: a graphite globe drawn from local data only.
// Loaded in the browser only; Cesium needs WebGL and `window`.
"use client";

import { Color, ImageryLayer, Viewer as CesiumViewer } from "cesium";
import { useEffect, useMemo, useState } from "react";
import { Viewer, type CesiumComponentRef } from "resium";

import { readGlobeColour, readMonoFont } from "@/lib/design-tokens";

import { createLandImageryProvider } from "./land-imagery";
import { landPolygons, type LandPolygon } from "./land-tile";
import { addCaptureLayer } from "./capture-layer";
import { addFootprintLayer } from "./footprint-layer";
import { addHotspotLayer } from "./hotspot-layer";
import { addLimbOutline } from "./limb-outline";
import { addMissionLayer } from "./mission-layer";
import { addSatelliteLayer } from "./satellite-layer";

import "cesium/Build/Cesium/Widgets/widgets.css";

/** Where scripts/copy-static-assets.mjs puts Cesium's workers and assets. */
const CESIUM_BASE_URL = "/cesium";

/** Where the same script puts the Natural Earth land outline. */
const LAND_URL = "/geo/ne_110m_land.geojson";

/** Closest and farthest camera distance from the surface, in metres. */
const MIN_ZOOM_M = 400_000;
const MAX_ZOOM_M = 40_000_000;

// Cesium reads this global the first time it loads a worker or an asset.
(window as unknown as { CESIUM_BASE_URL: string }).CESIUM_BASE_URL = CESIUM_BASE_URL;

/** Applies the design-system look and the camera limits to a new viewer. */
function styleScene(viewer: CesiumViewer): () => void {
  const { scene } = viewer;
  const canvasColour = Color.fromCssColorString(readGlobeColour("canvas"));

  // 1. Flat graphite: no sun, moon, atmosphere, fog or lighting.
  scene.backgroundColor = canvasColour;
  scene.globe.baseColor = canvasColour;
  scene.globe.showGroundAtmosphere = false;
  scene.globe.enableLighting = false;
  scene.fog.enabled = false;
  if (scene.sun) scene.sun.show = false;
  if (scene.moon) scene.moon.show = false;

  // 2. Keep the camera between a regional view and the whole Earth.
  scene.screenSpaceCameraController.minimumZoomDistance = MIN_ZOOM_M;
  scene.screenSpaceCameraController.maximumZoomDistance = MAX_ZOOM_M;

  // 3. Globe outline in `line-strong`.
  return addLimbOutline(scene, Color.fromCssColorString(readGlobeColour("outline")));
}

/** The 3D globe. Fills its parent. Rotate by dragging, zoom with the wheel. */
export default function GlobeScene() {
  const [polygons, setPolygons] = useState<LandPolygon[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [viewer, setViewer] = useState<CesiumViewer | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetch(LAND_URL)
      .then((response) => {
        if (!response.ok) throw new Error(`Land outline request failed: ${response.status}`);
        return response.json();
      })
      .then((geojson: unknown) => {
        if (!cancelled) setPolygons(landPolygons(geojson));
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const baseLayer = useMemo(() => {
    if (!polygons) return null;
    return new ImageryLayer(
      createLandImageryProvider(polygons, {
        ocean: readGlobeColour("canvas"),
        land: readGlobeColour("land"),
        coast: readGlobeColour("outline"),
        graticule: readGlobeColour("graticule"),
      }),
    );
  }, [polygons]);

  // Cesium wants an element for its credits; a detached one keeps them off the page.
  const creditContainer = useMemo(() => document.createElement("div"), []);

  useEffect(() => (viewer ? styleScene(viewer) : undefined), [viewer]);

  useEffect(() => {
    if (!viewer) return undefined;
    const removeSatellites = addSatelliteLayer(viewer, {
      ink: readGlobeColour("ink"),
      select: readGlobeColour("select"),
      font: readMonoFont(),
    });
    const removeHotspots = addHotspotLayer(viewer, {
      fire: readGlobeColour("hotspot"),
      select: readGlobeColour("select"),
    });
    const removeMission = addMissionLayer(viewer, { select: readGlobeColour("select") });
    const removeFootprints = addFootprintLayer(viewer, { select: readGlobeColour("select") });
    const removeCaptures = addCaptureLayer(viewer, { select: readGlobeColour("select") });
    return () => {
      removeCaptures();
      removeFootprints();
      removeMission();
      removeHotspots();
      removeSatellites();
    };
  }, [viewer]);

  if (failed) {
    return (
      <p role="alert" className="p-6 text-ink-2">
        The globe could not load its land outline. Restart the frontend with `pnpm dev` and reload.
      </p>
    );
  }
  if (!baseLayer) return null;

  return (
    <Viewer
      full
      ref={(ref: CesiumComponentRef<CesiumViewer> | null) => setViewer(ref?.cesiumElement ?? null)}
      baseLayer={baseLayer}
      creditContainer={creditContainer}
      skyBox={false}
      skyAtmosphere={false}
      scene3DOnly
      animation={false}
      timeline={false}
      baseLayerPicker={false}
      geocoder={false}
      homeButton={false}
      fullscreenButton={false}
      sceneModePicker={false}
      navigationHelpButton={false}
      infoBox={false}
      selectionIndicator={false}
    />
  );
}
