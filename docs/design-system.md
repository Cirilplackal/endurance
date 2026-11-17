# Design system

A graphite, typography-led interface for a mission-control tool: dense, quiet and
almost colourless. This file is the only source for colours, type, spacing and
components. Tokens live in `frontend/src/app/globals.css`.

## Principles

1. **Monochrome first.** The interface is shades of graphite. Colour appears only as a signal.
2. **One signal at a time.** At most one blue element and one white button on screen.
3. **Structure from hairlines.** 1 px lines and alignment, not filled cards or shadows.
4. **Numbers in mono.** Coordinates, timestamps, IDs and readings use the monospace font with tabular figures.
5. **Provenance is always visible.** Every record shows whether it is simulated, real or generated.

## Never

- Gradients, glows, shadows, glass effects or coloured backgrounds
- Purple or cyan accents, sparkle or robot icons
- Rounded pills or chips; status is a 6 px square beside plain text
- Emoji, exclamation marks, illustrations or empty-state artwork
- Colour-coding satellites; they are white markers with mono callsigns

## Colour tokens

| Token | Value | Use |
|---|---|---|
| `canvas` | `#0A0C0F` | App background, globe area |
| `panel` | `#101317` | Top bar, rail, inspector |
| `raised` | `#171B21` | Hover rows, inputs |
| `overlay` | `#1F242B` | Menus, dialogs |
| `line-faint` | `#1A1F25` | Row dividers, graticule |
| `line` | `#232930` | Panel borders |
| `line-strong` | `#343B45` | Control borders, globe outline |
| `ink-1` | `#ECEEF1` | Primary text, primary button fill |
| `ink-2` | `#A3ABB6` | Secondary text |
| `ink-3` | `#7D8794` | Labels, metadata (not on overlays) |
| `signal-select` | `#5B9BFF` | Selection, focus ring, links |
| `signal-ok` | `#4CB782` | Nominal |
| `signal-warn` | `#E2A336` | Caution |
| `signal-alert` | `#EB5757` | Critical, destructive |
| `signal-fire` | `#FF6A3D` | Hotspots only |

Contrast (WCAG): `ink-1` 13.4:1 or better on every surface; `ink-2` 6.7:1 or better;
`ink-3` 4.7:1 or better on canvas, panel and raised, 4.3:1 on overlay, so it is not
used there. Every signal colour is 4.5:1 or better on every surface.

## Typography

- Sans: Geist. Mono: Geist Mono. Both loaded through `next/font`.
- Weights: 400 body, 500 buttons, 600 titles.

| Role | Size / line height |
|---|---|
| Label, metadata, table header | 11 / 16 |
| Button | 12 / 16 |
| Body, table cell | 13 / 18 |
| Panel title | 15 / 22 |
| Page heading | 20 / 28 |

Sentence case everywhere. Callsigns and the wordmark are the only uppercase text.
The wordmark is `ENDURANCE`, 12 px, weight 600, letter spacing 0.18em.

## Spacing, shape and motion

| Group | Values |
|---|---|
| Spacing | 4, 8, 12, 16, 24, 32 px |
| Radius | 2 px tags, 3 px controls, 6 px windows and dialogs |
| Borders | 1 px, `line`; `line-strong` on controls |
| Row heights | 28 px table rows, 34 px rail items, 40 px top bar |
| Motion | 120 ms on hover and selection. Nothing else animates except the simulation. Respect reduced motion. |
| Icons | `lucide-react`, 16 px, 1.5 px stroke, `ink-3` until active |

## Layout

- Top bar, 40 px: wordmark, breadcrumb, sim clock, speed, link status.
- Icon rail, 44 px: one icon per module; the active item has a 2 px white bar on its left edge.
- Inspector, 232 to 320 px on the right: the selected satellite, mission or capture.
- The globe fills the remaining space on `canvas`.
- Designed for 1280 px and wider.

## Components

No component kit. Simple components are hand-written in `frontend/src/components/ui/`.
Radix Primitives (unstyled) supply behaviour for dialog, select, tooltip and toast only.

| Component | Notes |
|---|---|
| `AgentStep` | A plain row: agent name, duration, output. No avatar or icon. |
| `ApprovalBar` | Blue 6 px square, plan summary, `Reject` (outline) and `Approve plan` (white). |
| `Button` | Primary: white fill, dark text, one per view. Secondary: outline. Ghost: text only. Danger: outline in `signal-alert`. |
| `CaptureRow` | Time, asset, target, reading, confidence, source. Mono for all values. |
| `DataTable` | 11 px headers in `ink-3`, `line-faint` row dividers, no zebra stripes. |
| `KeyValue` | Label in `ink-2` left, value right, `line-faint` divider. |
| `Meter` | 2 px bar, white fill on `line`. Turns `signal-warn` from 10% to 30%, `signal-alert` below 10% (battery only). |
| `MissionTimeline` | Mono timestamps, one line per event. |
| `Panel` | `panel` background, 1 px `line` border, 11 px label as header. |
| `ProvenanceTag` | 11 px text in a 1 px box, 2 px radius. Grey for `Simulated`, `Generated` (a plan the model chose) and `Rule-based` (a plan the fallback planner made); white with the source name for real data. |
| `Dialog` | Radix Dialog on `overlay`, 6 px radius, over a `canvas` scrim at 80%. Closing returns focus to the control that opened it. Used to confirm a rejection. |
| `SimClock` | Mono `SIM hh:mm:ssZ`, play, pause, speed. |
| `Select` | Radix Select, styled: 28 px trigger on `raised` with a `line-strong` border, menu on `overlay`. Keyboard only works; focus shows the `signal-select` ring. |
| `StatusMark` | 6 px square in a signal colour plus plain text. |

## Globe

- Canvas `canvas`; graticule `line-faint`; globe outline `line-strong`.
- Orbit lines: white, 0.75 px, 45% opacity in front, 22% behind.
- Satellites: 7 px white diamonds with an 11 px mono callsign.
- Selected satellite: `signal-select` with corner brackets and a second label line for coordinates.
- Footprint: `signal-select` outline at 0.75 px with an 8% fill.
- Hotspots: 6 px squares in `signal-fire`, outlined until observed, then filled.

## Copy

Short and factual. Units always shown. Times in UTC; simulated times carry the `SIM`
prefix. Buttons start with a verb. Errors say what happened and what to do next.

## Tokens (`globals.css`, Tailwind 4)

Token names are used directly as Tailwind classes: `bg-canvas`, `bg-panel`,
`border-line`, `text-ink-2`, `bg-signal-ok`, `rounded-control`.

```css
@import "tailwindcss";

@theme {
  /* Surfaces */
  --color-canvas: #0A0C0F;
  --color-panel: #101317;
  --color-raised: #171B21;
  --color-overlay: #1F242B;

  /* Lines */
  --color-line-faint: #1A1F25;
  --color-line: #232930;
  --color-line-strong: #343B45;

  /* Text */
  --color-ink-1: #ECEEF1;
  --color-ink-2: #A3ABB6;
  --color-ink-3: #7D8794;

  /* Signals: the only colour in the interface */
  --color-signal-select: #5B9BFF;
  --color-signal-ok: #4CB782;
  --color-signal-warn: #E2A336;
  --color-signal-alert: #EB5757;
  --color-signal-fire: #FF6A3D;

  /* Shape */
  --radius-tag: 2px;
  --radius-control: 3px;
  --radius-window: 6px;

  /* Type: variables are set by next/font in the root layout */
  --font-sans: var(--font-geist-sans), system-ui, sans-serif;
  --font-mono: var(--font-geist-mono), ui-monospace, monospace;
}

body {
  background: var(--color-canvas);
  color: var(--color-ink-1);
  font: 400 13px/18px var(--font-sans);
}
```

There is no light theme in Phase 1; `:root` sets `color-scheme: dark` so scrollbars follow it.
