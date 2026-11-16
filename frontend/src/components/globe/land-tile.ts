// Draws one map tile of the globe's surface: land fill, graticule and coastline.
// Plain canvas code with no Cesium import, so it can be unit tested.

/** One closed ring of [longitude, latitude] points, in degrees. */
export type Ring = readonly (readonly [number, number])[];

/** A land polygon: the outer ring first, then any holes. */
export type LandPolygon = readonly Ring[];

/** The area a tile covers, in degrees. */
export interface TileBounds {
  west: number;
  south: number;
  east: number;
  north: number;
}

/** Design-system colours used on the globe surface, as CSS colour strings. */
export interface SurfaceColours {
  /** Ocean: the `canvas` token. */
  ocean: string;
  /** Land fill: the `raised` token. */
  land: string;
  /** Coastline: the `line-strong` token. */
  coast: string;
  /** Graticule: the `line-faint` token. */
  graticule: string;
}

/** The subset of the 2D canvas API the tile renderer uses. */
export type TileContext = Pick<
  CanvasRenderingContext2D,
  | "fillStyle"
  | "strokeStyle"
  | "lineWidth"
  | "fillRect"
  | "beginPath"
  | "moveTo"
  | "lineTo"
  | "closePath"
  | "fill"
  | "stroke"
>;

/** Spacing between graticule lines, in degrees. */
export const GRATICULE_STEP_DEG = 15;

/**
 * Makes a ring's longitudes continuous where it crosses the antimeridian, so it can be
 * drawn on a flat tile without a band across the whole map. Longitudes may leave ±180.
 * A ring that circles a pole (Antarctica) is closed through that pole.
 */
export function unwrapRing(ring: Ring): Ring {
  // 1. Undo each jump of more than half a turn between neighbours.
  let shiftDeg = 0;
  const points = ring.map(([lon, lat], index): [number, number] => {
    if (index > 0) {
      const stepDeg = lon - ring[index - 1][0];
      if (stepDeg > 180) shiftDeg -= 360;
      else if (stepDeg < -180) shiftDeg += 360;
    }
    return [lon + shiftDeg, lat];
  });

  // 2. A ring that ends a full turn from its start circles a pole.
  if (shiftDeg === 0) return points;
  const meanLatDeg = points.reduce((sum, [, lat]) => sum + lat, 0) / points.length;
  const poleLatDeg = meanLatDeg < 0 ? -90 : 90;
  const first = points[0];
  const last = points[points.length - 1];
  return [...points, [last[0], poleLatDeg], [first[0], poleLatDeg], first];
}

/**
 * Reads the polygons out of a GeoJSON FeatureCollection of Polygon and MultiPolygon
 * features, with every ring unwrapped (see `unwrapRing`).
 */
export function landPolygons(geojson: unknown): LandPolygon[] {
  const features = (geojson as { features?: { geometry?: { type: string; coordinates: unknown } }[] })
    .features;
  if (!Array.isArray(features)) {
    throw new Error("Land outline is not a GeoJSON FeatureCollection.");
  }
  const polygons = features.flatMap((feature) => {
    const geometry = feature.geometry;
    if (geometry?.type === "Polygon") return [geometry.coordinates as LandPolygon];
    if (geometry?.type === "MultiPolygon") return geometry.coordinates as LandPolygon[];
    return [];
  });
  return polygons.map((polygon) => polygon.map(unwrapRing));
}

/** Multiples of `stepDeg` strictly inside (`minDeg`, `maxDeg`), in degrees. */
export function graticuleLines(minDeg: number, maxDeg: number, stepDeg: number): number[] {
  const lines: number[] = [];
  for (let value = Math.ceil(minDeg / stepDeg) * stepDeg; value < maxDeg; value += stepDeg) {
    if (value > minDeg) lines.push(value);
  }
  return lines;
}

/**
 * True for an edge that exists only because the data is cut for a flat map: one that touches
 * a pole or runs along the antimeridian. Drawing it would put a false coast there.
 */
export function isSeamEdge(a: readonly [number, number], b: readonly [number, number]): boolean {
  const onAntimeridian = (lonDeg: number) => Math.abs(lonDeg) % 360 === 180;
  const atPole = Math.abs(a[1]) >= 90 || Math.abs(b[1]) >= 90;
  return atPole || (onAntimeridian(a[0]) && onAntimeridian(b[0]));
}

/** Longitude shifts, in degrees, that repeat an unwrapped ring on both sides of the map. */
const WORLD_COPIES_DEG = [-360, 0, 360] as const;

interface Placement {
  polygon: LandPolygon;
  shiftDeg: number;
}

/** Lists each polygon copy whose outer ring's bounding box touches the tile. */
function placements(polygons: readonly LandPolygon[], bounds: TileBounds): Placement[] {
  const visible: Placement[] = [];
  for (const polygon of polygons) {
    let west = Infinity;
    let east = -Infinity;
    let south = Infinity;
    let north = -Infinity;
    for (const [lon, lat] of polygon[0]) {
      west = Math.min(west, lon);
      east = Math.max(east, lon);
      south = Math.min(south, lat);
      north = Math.max(north, lat);
    }
    if (south > bounds.north || north < bounds.south) continue;
    for (const shiftDeg of WORLD_COPIES_DEG) {
      if (west + shiftDeg <= bounds.east && east + shiftDeg >= bounds.west) {
        visible.push({ polygon, shiftDeg });
      }
    }
  }
  return visible;
}

/** Paints one square tile of `sizePx` pixels covering `bounds` onto `context`. */
export function drawLandTile(
  context: TileContext,
  polygons: readonly LandPolygon[],
  bounds: TileBounds,
  sizePx: number,
  colours: SurfaceColours,
): void {
  const x = (lonDeg: number) => ((lonDeg - bounds.west) / (bounds.east - bounds.west)) * sizePx;
  const y = (latDeg: number) => ((bounds.north - latDeg) / (bounds.north - bounds.south)) * sizePx;
  const visible = placements(polygons, bounds);

  // 1. Ocean.
  context.fillStyle = colours.ocean;
  context.fillRect(0, 0, sizePx, sizePx);

  // 2. Land. The even-odd rule cuts the holes (lakes) out of the fill.
  context.fillStyle = colours.land;
  context.beginPath();
  for (const { polygon, shiftDeg } of visible) {
    for (const ring of polygon) {
      ring.forEach(([lon, lat], index) => {
        if (index === 0) context.moveTo(x(lon + shiftDeg), y(lat));
        else context.lineTo(x(lon + shiftDeg), y(lat));
      });
      context.closePath();
    }
  }
  context.fill("evenodd");

  // 3. Graticule, over the land so the grid reads as one layer.
  context.strokeStyle = colours.graticule;
  context.lineWidth = 1;
  context.beginPath();
  for (const lon of graticuleLines(bounds.west, bounds.east, GRATICULE_STEP_DEG)) {
    context.moveTo(x(lon), 0);
    context.lineTo(x(lon), sizePx);
  }
  for (const lat of graticuleLines(bounds.south, bounds.north, GRATICULE_STEP_DEG)) {
    context.moveTo(0, y(lat));
    context.lineTo(sizePx, y(lat));
  }
  context.stroke();

  // 4. Coastline, edge by edge so the flat-map seams can be left out.
  context.strokeStyle = colours.coast;
  context.beginPath();
  for (const { polygon, shiftDeg } of visible) {
    for (const ring of polygon) {
      for (let index = 1; index < ring.length; index += 1) {
        const from = ring[index - 1];
        const to = ring[index];
        if (isSeamEdge(from, to)) continue;
        context.moveTo(x(from[0] + shiftDeg), y(from[1]));
        context.lineTo(x(to[0] + shiftDeg), y(to[1]));
      }
    }
  }
  context.stroke();
}
