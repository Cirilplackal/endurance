// Copies the files the globe loads at runtime into public/, so nothing comes from a CDN:
// Cesium's workers, assets and widgets, and the Natural Earth land outline from data/.
import { cpSync, mkdirSync, rmSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const frontendDir = join(dirname(fileURLToPath(import.meta.url)), "..");
const cesiumBuild = join(frontendDir, "node_modules", "cesium", "Build", "Cesium");
const cesiumPublic = join(frontendDir, "public", "cesium");
const geoPublic = join(frontendDir, "public", "geo");

// Start clean so a Cesium upgrade never leaves stale workers behind.
rmSync(cesiumPublic, { recursive: true, force: true });
for (const folder of ["Workers", "Assets", "ThirdParty", "Widgets"]) {
  cpSync(join(cesiumBuild, folder), join(cesiumPublic, folder), { recursive: true });
}

mkdirSync(geoPublic, { recursive: true });
cpSync(
  join(frontendDir, "..", "data", "geographic", "ne_110m_land.geojson"),
  join(geoPublic, "ne_110m_land.geojson"),
);

console.log("Copied Cesium static assets and the land outline to public/.");
