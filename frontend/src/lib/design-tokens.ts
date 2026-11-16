// Reads the globe's colours at runtime, for code that cannot use Tailwind classes (WebGL).
// The variables are declared in src/app/globals.css and point at design-system tokens.

/** Globe colours and the design token each one stands for (docs/design-system.md). */
export type GlobeColour =
  | "canvas" // `canvas`: background and ocean
  | "land" // `raised`: land fill
  | "outline" // `line-strong`: coastline and globe outline
  | "graticule"; // `line-faint`: latitude and longitude grid

/** Returns a globe colour as a CSS colour string, such as `#0a0c0f`. Browser only. */
export function readGlobeColour(colour: GlobeColour): string {
  const value = getComputedStyle(document.documentElement)
    .getPropertyValue(`--globe-${colour}`)
    .trim();
  if (!value) throw new Error(`CSS variable --globe-${colour} is not defined in globals.css.`);
  return value;
}
