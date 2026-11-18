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

  if (selected) drawCornerBrackets(ctx, size, colour);
  return { canvas, scale: 1 / density };
}

/** Draws four corner brackets, one pixel wide, around a square of `size` CSS pixels. */
export function drawCornerBrackets(
  ctx: CanvasRenderingContext2D,
  size: number,
  colour: string,
): void {
  ctx.strokeStyle = colour;
  ctx.lineWidth = 1;
  const lo = 0.5;
  const hi = size - 0.5;
  ctx.beginPath();
  // Four corners, each an L made of two arms.
  for (const [x, y, dx, dy] of [
    [lo, lo, 1, 1],
    [hi, lo, -1, 1],
    [lo, hi, 1, -1],
    [hi, hi, -1, -1],
  ] as const) {
    ctx.moveTo(x + dx * BRACKET_ARM_PX, y);
    ctx.lineTo(x, y);
    ctx.lineTo(x, y + dy * BRACKET_ARM_PX);
  }
  ctx.stroke();
}

/** Square width and height of a hotspot marker, in CSS pixels. */
const SQUARE_PX = 6;

/**
 * Draws a hotspot: a 6 px square, outlined until observed and filled after. With `selected`, the
 * square sits inside corner brackets.
 */
export function createSquareImage(colour: string, selected: boolean, filled = false): MarkerImage {
  const density = Math.max(1, Math.ceil(window.devicePixelRatio || 1));
  const size = selected ? BRACKET_BOX_PX : SQUARE_PX + 2;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size * density;
  const ctx = canvas.getContext("2d");
  if (!ctx) return { canvas, scale: 1 / density };

  ctx.scale(density, density);
  const offset = (size - SQUARE_PX) / 2;
  ctx.strokeStyle = colour;
  ctx.lineWidth = 1;
  // Inset by half a pixel so the one-pixel outline is crisp and stays inside the square.
  ctx.fillStyle = colour;
  if (filled) ctx.fillRect(offset, offset, SQUARE_PX, SQUARE_PX);
  ctx.strokeRect(offset + 0.5, offset + 0.5, SQUARE_PX - 1, SQUARE_PX - 1);
  if (selected) drawCornerBrackets(ctx, size, colour);
  return { canvas, scale: 1 / density };
}
