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
| `bg-canvas` | `#0A0C0F` | App background, globe area |
| `bg-panel` | `#101317` | Top bar, rail, inspector |
| `bg-raised` | `#171B21` | Hover rows, inputs |
| `bg-overlay` | `#1F242B` | Menus, dialogs |
| `line-faint` | `#1A1F25` | Row dividers, graticule |
| `line` | `#232930` | Panel borders |
| `line-strong` | `#343B45` | Control borders, globe outline |
| `text-1` | `#ECEEF1` | Primary text, primary button fill |
| `text-2` | `#A3ABB6` | Secondary text |
| `text-3` | `#7D8794` | Labels, metadata (not on overlays) |
| `signal-select` | `#5B9BFF` | Selection, focus ring, links |
| `signal-ok` | `#4CB782` | Nominal |
| `signal-warn` | `#E2A336` | Caution |
| `signal-alert` | `#EB5757` | Critical, destructive |
| `signal-fire` | `#FF6A3D` | Hotspots only |

Contrast (WCAG): `text-1` 13.4:1 or better on every surface; `text-2` 6.7:1 or better;
`text-3` 4.7:1 or better on canvas, panel and raised, 4.3:1 on overlay, so it is not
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
| Icons | `lucide-react`, 16 px, 1.5 px stroke, `text-3` until active |

## Layout

- Top bar, 40 px: wordmark, breadcrumb, sim clock, speed, link status.
- Icon rail, 44 px: one icon per module; the active item has a 2 px white bar on its left edge.
- Inspector, 232 to 320 px on the right: the selected satellite, mission or capture.
- The globe fills the remaining space on `bg-canvas`.
- Designed for 1280 px and wider.

## Components

| Component | Notes |
|---|---|
| `AgentStep` | A plain row: agent name, duration, output. No avatar or icon. |
| `ApprovalBar` | Blue 6 px square, plan summary, `Reject` (outline) and `Approve plan` (white). |
| `Button` | Primary: white fill, dark text, one per view. Secondary: outline. Ghost: text only. Danger: outline in `signal-alert`. |
| `CaptureRow` | Time, asset, target, reading, confidence, source. Mono for all values. |
| `DataTable` | 11 px headers in `text-3`, `line-faint` row dividers, no zebra stripes. |
| `KeyValue` | Label in `text-2` left, value right, `line-faint` divider. |
| `Meter` | 2 px bar, white fill on `line`. Turns `signal-warn` from 10% to 30%, `signal-alert` below 10% (battery only). |
| `MissionTimeline` | Mono timestamps, one line per event. |
| `Panel` | `bg-panel`, 1 px `line` border, 11 px label as header. |
| `ProvenanceTag` | 11 px text in a 1 px box, 2 px radius. Grey for `Simulated` and `Generated`; white with the source name for real data. |
| `SimClock` | Mono `SIM hh:mm:ssZ`, play, pause, speed. |
| `StatusMark` | 6 px square in a signal colour plus plain text. |

## Globe

- Canvas `bg-canvas`; graticule `line-faint`; globe outline `line-strong`.
- Orbit lines: white, 0.75 px, 45% opacity in front, 22% behind.
- Satellites: 7 px white diamonds with an 11 px mono callsign.
- Selected satellite: `signal-select` with corner brackets and a second label line for coordinates.
- Footprint: `signal-select` outline at 0.75 px with an 8% fill.
- Hotspots: 6 px squares in `signal-fire`, outlined until observed, then filled.

## Copy

Short and factual. Units always shown. Times in UTC; simulated times carry the `SIM`
prefix. Buttons start with a verb. Errors say what happened and what to do next.

## Tokens (`globals.css`, Tailwind 4 with shadcn/ui)

```css
:root {
  --background: #0A0C0F;  --foreground: #ECEEF1;
  --card: #101317;        --card-foreground: #ECEEF1;
  --popover: #1F242B;     --popover-foreground: #ECEEF1;
  --secondary: #171B21;   --secondary-foreground: #ECEEF1;
  --muted: #171B21;       --muted-foreground: #A3ABB6;
  --primary: #ECEEF1;     --primary-foreground: #0A0C0F;
  --destructive: #EB5757;
  --border: #232930;      --input: #343B45;  --ring: #5B9BFF;
  --radius: 0.1875rem;

  --line-faint: #1A1F25;  --text-3: #7D8794;
  --signal-select: #5B9BFF; --signal-ok: #4CB782;
  --signal-warn: #E2A336;   --signal-alert: #EB5757;
  --signal-fire: #FF6A3D;
}

@theme inline {
  --color-background: var(--background);
  --color-foreground: var(--foreground);
  --color-card: var(--card);
  --color-primary: var(--primary);
  --color-border: var(--border);
  --color-line-faint: var(--line-faint);
  --color-text-3: var(--text-3);
  --color-signal-select: var(--signal-select);
  --color-signal-ok: var(--signal-ok);
  --color-signal-warn: var(--signal-warn);
  --color-signal-alert: var(--signal-alert);
  --color-signal-fire: var(--signal-fire);
  --font-sans: var(--font-geist-sans);
  --font-mono: var(--font-geist-mono);
}
```

There is no light theme in Phase 1.
