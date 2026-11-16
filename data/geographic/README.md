# Geographic data

Static map data for the globe. Nothing here is simulated; it is real reference data.

| File | Content | Source | Licence | Retrieved |
|---|---|---|---|---|
| `ne_110m_land.geojson` | Land polygons, 1:110m scale, longitude and latitude in degrees | Natural Earth 4.1.0 land boundaries (naturalearthdata.com), through the `world-atlas` 2.0.2 npm package (`land-110m.json`) | Public domain | 2026-11-16 |

## How the file was made
`world-atlas` ships the outline as TopoJSON. It was converted to a GeoJSON
FeatureCollection with `topojson-client` (`feature(topology, topology.objects.land)`),
and coordinates were rounded to 4 decimal places (about 11 metres).

Rings that cross the antimeridian jump from +180° to −180° and are not split.
`frontend/src/components/globe/land-tile.ts` unwraps them when it loads the file.
