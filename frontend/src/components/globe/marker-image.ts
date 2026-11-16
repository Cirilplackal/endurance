// Canvas images for satellite markers: a 7 px diamond, and a diamond inside corner brackets.

/** Diamond width and height, in CSS pixels. */
const DIAMOND_PX = 7;
/** Size of the selected marker bracket square, in CSS pixels. */
const BRACKET_BOX_PX = 19;
/** Length of each bracket arm, in CSS pixels. */
const BRACKET_ARM_PX = 4;

/** A marker image and the scale that makes it the intended CSS size on a high-density screen. */
export interface MarkerImage {
  canvas: HTMLCanvasElement;
  scale: number;
}

/** Draws a 7 px diamond in `colour`; with `selected`, adds corner brackets around it. */
export function createMarkerImage(colour: string, selected: boolean): MarkerImage {
  const density = Math.max(1, Math.ceil(window.devicePixelRatio || 1));
  const size = selected ? BRACKET_BOX_PX : DIAMOND_PX + 2;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size * density;
  const ctx = canvas.getContext("2d");
  if (!ctx) return { canvas, scale: 1 / density };

  ctx.scale(density, density);
  const centre = size / 2;
  const half = DIAMOND_PX / 2;
  ctx.fillStyle = colour;
  ctx.beginPath();
  ctx.moveTo(centre, centre - half);
  ctx.lineTo(centre + half, centre);
  ctx.lineTo(centre, centre + half);
  ctx.lineTo(centre - half, centre);
  ctx.closePath();
  ctx.fill();

  if (selected) {
    ctx.strokeStyle = colour;
    ctx.lineWidth = 1;
    const lo = 0.5;
    const hi = size - 0.5;
    const arm = BRACKET_ARM_PX;
    ctx.beginPath();
    // Four corners, each an L made of two arms.
    for (const [x, y, dx, dy] of [
      [lo, lo, 1, 1],
      [hi, lo, -1, 1],
      [lo, hi, 1, -1],
      [hi, hi, -1, -1],
    ] as const) {
      ctx.moveTo(x + dx * arm, y);
      ctx.lineTo(x, y);
      ctx.lineTo(x, y + dy * arm);
    }
    ctx.stroke();
  }
  return { canvas, scale: 1 / density };
}
