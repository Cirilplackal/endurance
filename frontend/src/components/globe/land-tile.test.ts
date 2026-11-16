// Unit tests for the globe surface tile renderer, using a recording stand-in for the canvas.
import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import {
  drawLandTile,
  graticuleLines,
  isSeamEdge,
  landPolygons,
  unwrapRing,
  type LandPolygon,
  type Ring,
  type SurfaceColours,
  type TileContext,
} from "./land-tile";

const COLOURS: SurfaceColours = {
  ocean: "ocean",
  land: "land",
  coast: "coast",
  graticule: "graticule",
};

/** The western hemisphere tile at level 0: 180 degrees wide and tall. */
const WEST_TILE = { west: -180, south: -90, east: 0, north: 90 };
const EAST_TILE = { west: 0, south: -90, east: 180, north: 90 };
const TILE_SIZE_PX = 180;

/** A 10 degree square with its south-west corner at the given point. */
function square(westDeg: number, southDeg: number): LandPolygon {
  return [
    [
      [westDeg, southDeg],
      [westDeg + 10, southDeg],
      [westDeg + 10, southDeg + 10],
      [westDeg, southDeg + 10],
      [westDeg, southDeg],
    ],
  ];
}

/** Records every call as `name(args)`, tagged with the fill or stroke colour in use. */
function recordingContext(): { context: TileContext; calls: string[] } {
  const calls: string[] = [];
  const context: TileContext = {
    fillStyle: "",
    strokeStyle: "",
    lineWidth: 0,
    fillRect: (...args) => calls.push(`fillRect(${args.join(",")}) ${String(context.fillStyle)}`),
    beginPath: () => calls.push("beginPath()"),
    moveTo: (x, y) => calls.push(`moveTo(${x},${y})`),
    lineTo: (x, y) => calls.push(`lineTo(${x},${y})`),
    closePath: () => calls.push("closePath()"),
    fill: () => calls.push(`fill() ${String(context.fillStyle)}`),
    stroke: () => calls.push(`stroke() ${String(context.strokeStyle)}`),
  };
  return { context, calls };
}

function draw(polygons: LandPolygon[], bounds = WEST_TILE): string[] {
  const { context, calls } = recordingContext();
  drawLandTile(context, polygons, bounds, TILE_SIZE_PX, COLOURS);
  return calls;
}

describe("graticuleLines", () => {
  it("returns the multiples of the step inside the range", () => {
    expect(graticuleLines(-20, 40, 15)).toEqual([-15, 0, 15, 30]);
  });

  it("leaves out lines on the range edges", () => {
    expect(graticuleLines(0, 30, 15)).toEqual([15]);
  });
});

describe("isSeamEdge", () => {
  it("is true for an edge along the antimeridian", () => {
    expect(isSeamEdge([180, 10], [180, 20])).toBe(true);
  });

  it("is true for an edge that touches a pole", () => {
    expect(isSeamEdge([40, -80], [40, -90])).toBe(true);
  });

  it("is false for an ordinary coast edge", () => {
    expect(isSeamEdge([10, 10], [12, 11])).toBe(false);
  });

  it("is false for an edge that only ends on the antimeridian", () => {
    expect(isSeamEdge([178, 10], [180, 11])).toBe(false);
  });
});

describe("unwrapRing", () => {
  it("leaves a ring that stays on one side unchanged", () => {
    const ring = square(10, 10)[0];

    expect(unwrapRing(ring)).toEqual(ring);
  });

  it("makes longitudes continuous across the antimeridian", () => {
    const ring: Ring = [
      [175, 0],
      [-175, 0],
      [-175, 10],
      [175, 10],
      [175, 0],
    ];

    expect(unwrapRing(ring).map(([lon]) => lon)).toEqual([175, 185, 185, 175, 175]);
  });

  it("closes a ring that circles the south pole through the pole", () => {
    const ring: Ring = [
      [-90, -70],
      [0, -70],
      [90, -70],
      [170, -70],
      [-100, -70],
      [-90, -70],
    ];

    expect(unwrapRing(ring).slice(-4)).toEqual([
      [270, -70],
      [270, -90],
      [-90, -90],
      [-90, -70],
    ]);
  });
});

describe("landPolygons", () => {
  it("reads Polygon and MultiPolygon features", () => {
    const geojson = {
      type: "FeatureCollection",
      features: [
        { geometry: { type: "Polygon", coordinates: square(0, 0) } },
        { geometry: { type: "MultiPolygon", coordinates: [square(20, 0), square(40, 0)] } },
      ],
    };

    expect(landPolygons(geojson)).toHaveLength(3);
  });

  it("rejects data that is not a FeatureCollection", () => {
    expect(() => landPolygons({ type: "Feature" })).toThrow("FeatureCollection");
  });

  it("reads the repository land file into rings with no jump across the antimeridian", () => {
    const file = join(__dirname, "../../../../data/geographic/ne_110m_land.geojson");

    const polygons = landPolygons(JSON.parse(readFileSync(file, "utf8")));

    const jumpsDeg = polygons.flatMap((polygon) =>
      polygon.flatMap((ring) =>
        ring.slice(1).map(([lon], index) => Math.abs(lon - ring[index][0])),
      ),
    );
    expect(polygons.length).toBeGreaterThan(100);
    // The only full-turn step is Antarctica's closing edge along the south pole.
    expect(jumpsDeg.filter((jump) => jump > 180)).toEqual([360]);
  });
});

describe("drawLandTile", () => {
  it("paints the ocean over the whole tile first", () => {
    expect(draw([])[0]).toBe("fillRect(0,0,180,180) ocean");
  });

  it("fills land in the land colour at the projected position", () => {
    // 1 pixel per degree: longitude -100 is x 80, latitude 20 is y 70.
    const calls = draw([square(-100, 10)]);

    expect(calls).toContain("moveTo(80,80)");
    expect(calls).toContain("lineTo(90,70)");
    expect(calls).toContain("fill() land");
  });

  it("skips a polygon outside the tile", () => {
    const calls = draw([square(50, 10)]);

    expect(calls.filter((call) => call.startsWith("closePath"))).toHaveLength(0);
  });

  it("draws the graticule every 15 degrees in the graticule colour", () => {
    const calls = draw([]);

    // 11 meridians and 11 parallels lie strictly inside a 180 degree tile.
    expect(calls.filter((call) => call.startsWith("moveTo"))).toHaveLength(22);
    expect(calls).toContain("stroke() graticule");
  });

  it("strokes the coast in the coast colour", () => {
    expect(draw([square(-100, 10)]).at(-1)).toBe("stroke() coast");
  });

  it("leaves seam edges out of the coast", () => {
    const withSeam: LandPolygon = [
      [
        [-180, 10],
        [-170, 10],
        [-170, 20],
        [-180, 20],
        [-180, 10],
      ],
    ];

    const calls = draw([withSeam]);
    const coast = calls.slice(calls.lastIndexOf("beginPath()"));

    // Three coast edges are drawn; the fourth runs along the antimeridian.
    expect(coast.filter((call) => call.startsWith("moveTo"))).toHaveLength(3);
  });

  it("draws a ring that crosses the antimeridian on both sides of the map", () => {
    const crossing: LandPolygon = [
      unwrapRing([
        [175, 0],
        [-175, 0],
        [-175, 10],
        [175, 10],
        [175, 0],
      ]),
    ];

    const west = draw([crossing], WEST_TILE);
    const east = draw([crossing], EAST_TILE);

    expect(west.filter((call) => call.startsWith("closePath"))).toHaveLength(1);
    expect(east.filter((call) => call.startsWith("closePath"))).toHaveLength(1);
  });
});
