// Cesium imagery provider that draws the globe surface locally, tile by tile, from the
// Natural Earth land outline. It replaces remote imagery, so the globe needs no network.
import {
  Credit,
  Event,
  GeographicTilingScheme,
  Math as CesiumMath,
  type ImageryProvider,
  type ImageryTypes,
} from "cesium";

import { drawLandTile, type LandPolygon, type SurfaceColours } from "./land-tile";

/** Tile edge in pixels. */
const TILE_SIZE_PX = 256;

/** Deepest tile level; the 110m outline has no more detail to show beyond it. */
const MAXIMUM_LEVEL = 7;

/** Builds the imagery provider for the land, coastline and graticule. */
export function createLandImageryProvider(
  polygons: readonly LandPolygon[],
  colours: SurfaceColours,
): ImageryProvider {
  const tilingScheme = new GeographicTilingScheme();

  const requestImage = (x: number, y: number, level: number): Promise<ImageryTypes> => {
    const rectangle = tilingScheme.tileXYToRectangle(x, y, level);
    const canvas = document.createElement("canvas");
    canvas.width = TILE_SIZE_PX;
    canvas.height = TILE_SIZE_PX;
    const context = canvas.getContext("2d");
    if (!context) return Promise.reject(new Error("2D canvas is not available."));
    drawLandTile(
      context,
      polygons,
      {
        west: CesiumMath.toDegrees(rectangle.west),
        south: CesiumMath.toDegrees(rectangle.south),
        east: CesiumMath.toDegrees(rectangle.east),
        north: CesiumMath.toDegrees(rectangle.north),
      },
      TILE_SIZE_PX,
      colours,
    );
    return Promise.resolve(canvas);
  };

  // Cesium accepts any object with the provider's shape; there is no base class to extend.
  const provider = {
    rectangle: tilingScheme.rectangle,
    tileWidth: TILE_SIZE_PX,
    tileHeight: TILE_SIZE_PX,
    minimumLevel: 0,
    maximumLevel: MAXIMUM_LEVEL,
    tilingScheme,
    tileDiscardPolicy: undefined,
    errorEvent: new Event(),
    credit: new Credit("Land outline: Natural Earth"),
    proxy: undefined,
    hasAlphaChannel: false,
    getTileCredits: () => [],
    requestImage,
    pickFeatures: () => undefined,
  };
  return provider as unknown as ImageryProvider;
}
