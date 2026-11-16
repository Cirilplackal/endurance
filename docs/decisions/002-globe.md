# 002 — 3D globe in Next.js with offline imagery

- Date: 2026-11-16
- Issue: E2.1 (#14)
- Status: accepted

## Question
Does a 3D globe run inside our Next.js 16 app with no token and no network calls, in
the graphite design system, so that the rest of Sprint 2 can build on it?

## Result
Yes, within the 1.5 hour budget. The fallback (a hand-drawn orthographic globe with
`d3-geo`) is not needed; the remaining Sprint 2 tickets build on CesiumJS.

| Check | Result |
|---|---|
| Renders on Overview; rotate and zoom | Works in `next dev` and in a production build |
| Requests to hosts other than `localhost` | None (70 requests in dev, 26 in production, all `localhost`) |
| Console errors or warnings from Cesium | None in dev or production |
| Default widgets | All removed; no ion token is set or needed |

## Decisions
1. **CesiumJS 1.147 with Resium 1.28.** Resium's peer range is `react >= 18.2`, and it
   runs on React 19.3 with no warnings. Later tickets use its components for
   satellites and orbit lines.
2. **Browser only.** `globe-view.tsx` loads `globe-scene.tsx` through `next/dynamic`
   with `ssr: false`. Cesium is not in the server bundle or the first page load.
3. **Static assets are copied, not committed.** `frontend/scripts/copy-static-assets.mjs`
   copies Cesium's `Workers`, `Assets`, `ThirdParty` and `Widgets` folders to
   `public/cesium/` and the land outline to `public/geo/`. It runs before `pnpm dev` and
   `pnpm build`; both folders are in `.gitignore`. `CESIUM_BASE_URL` is `/cesium`.
4. **The surface is drawn locally as imagery tiles.** A small imagery provider
   (`land-imagery.ts`) paints each tile on a canvas from the Natural Earth outline:
   ocean in `canvas`, land in `raised`, coast in `line-strong`, a 15° graticule in
   `line-faint`. Lines stay one tile pixel wide at every zoom level, up to level 7.
5. **Globe outline.** Ocean and background are both `canvas`, so the disc gets a
   `line-strong` hairline (`limb-outline.ts`): a sphere slightly larger than the Earth
   with only its inside faces drawn, resized each frame to stay about 1 px wide.
6. **Colours come from CSS.** `globals.css` declares four `--globe-*` variables that
   point at design tokens; `lib/design-tokens.ts` reads them. No hex value is repeated
   in TypeScript.
7. **Render on demand.** `requestRenderMode` is on, so the globe draws only when the
   camera moves. E2.3 must call `scene.requestRender()` (or turn the mode off) when
   satellites start to move.
8. **Credits hidden.** Cesium's credit box is attached to a detached element. No ion
   service is used, and Natural Earth is public domain, so nothing has to be shown.

## Land data
`data/geographic/ne_110m_land.geojson` (97 KB): Natural Earth 1:110m land, version 4.1.0,
public domain. Source and conversion are recorded in `data/geographic/README.md`.

## Bundle size (production build)

| Item | Size |
|---|---|
| Globe chunk (Cesium, Resium, our code), loaded only when the globe mounts | 4.7 MB, 1.24 MB gzipped |
| Static files in `public/cesium/` (workers and assets, fetched on demand) | 7.6 MB on disk |
| First-load JavaScript for the app shell | Unchanged; the globe chunk is separate |

On first load the globe fetched three files from `public/cesium/` besides its workers.

## What did not work
- **Polygon entities for land.** Not used. Polygons draped on the globe cannot have
  outlines (Cesium logs a warning), and Antarctica's ring circles the pole, which
  Cesium's triangulation does not handle reliably. Canvas tiles avoid both.
- **Rings across the antimeridian.** The first version drew Russia, Fiji and Antarctica
  as bands around the whole globe, because their rings jump from +180° to −180°.
  `unwrapRing` makes longitudes continuous and closes Antarctica through the pole.
- **Reading design tokens directly.** Tailwind 4 only emits a theme variable that
  something uses, so `--color-line-strong` and `--color-line-faint` were missing at
  runtime. `@theme static` did not change the output of `@tailwindcss/turbopack` in dev.
  Referencing the tokens from the `--globe-*` variables makes Tailwind emit them.
- **ESLint** linted the copied Cesium workers (2,366 problems) until `public/cesium/`
  was added to its ignore list.

## Limits and follow-ups
- The 110m outline is coarse: small islands are missing and coasts are angular when
  zoomed in. Zoom is limited to 400 km above the surface.
- Near the poles the tiles are squeezed, so the coast line looks thinner there.
- The outline ring assumes a perspective camera; the 2D and Columbus views are disabled.
- Only tested in Chromium on Windows with a discrete GPU. WebGL must be available;
  there is no non-WebGL fallback.
