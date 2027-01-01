/* A chart as a picture to send on (ADR #595): to a carrier's ticket, to the team in the field.
 *
 * Drawn on a canvas in the reader's own browser from the numbers already on the screen, white
 * whatever the console's theme is, with what it is and when written on it, because a picture that
 * is forwarded leaves everything else behind. Nothing is uploaded and nothing is kept. What is
 * drawn is the caller's: a trace (`otdrpicture.js`), the sessions of a concentrator
 * (`sessionspicture.js`).
 */

export const WIDTH = 1600, HEIGHT = 900, LEFT = 90, TOP = 130, RIGHT = 40, BOTTOM = 80;
export const INK = "#17171c", QUIET = "#62626c", LINE = "#e2e2e8", ALARM = "#c8261b";

/** The white sheet with its two lines of heading, and the two strokes a chart is made of. */
export function sheet(canvas, title, under) {
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const g = canvas.getContext("2d");
  const say = (text, at, down, { size = 22, ink = QUIET, align = "left", weight = 400 } = {}) => {
    g.font = `${weight} ${size}px Inter, system-ui, sans-serif`;
    g.fillStyle = ink;
    g.textAlign = align;
    g.fillText(text, at, down);
  };
  const rule = (x1, y1, x2, y2, ink, thick = 1) => {
    g.strokeStyle = ink;
    g.lineWidth = thick;
    g.beginPath();
    g.moveTo(x1, y1);
    g.lineTo(x2, y2);
    g.stroke();
  };
  g.fillStyle = "#ffffff";
  g.fillRect(0, 0, WIDTH, HEIGHT);
  say(title, LEFT, 52, { size: 34, ink: INK, weight: 600 });
  say(under, LEFT, 90);
  return { g, say, rule };
}

/** Save what `draw` puts on a canvas as `name`.png. */
export function download(draw, name) {
  const canvas = globalThis.document.createElement("canvas");
  draw(canvas);
  canvas.toBlob((blob) => {
    if (!blob) return;
    const link = globalThis.document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `${name}.png`;
    link.click();
    globalThis.setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
  }, "image/png");
}
