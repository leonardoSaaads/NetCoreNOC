/* The trace as a picture to send on (ADR #595): to a carrier's ticket, to the team in the field.
 *
 * Drawn on a canvas in the reader's own browser from the numbers already on the screen, white
 * whatever the console's theme is, with the fibre, the date and the end written on it, because a
 * picture that is forwarded leaves everything else behind. Nothing is uploaded and nothing is kept.
 */

import { bounds, km } from "../../../charts/otdr.js";
import { absolute } from "../../../core/format.js";

const WIDTH = 1600, HEIGHT = 900, LEFT = 90, TOP = 130, RIGHT = 40, BOTTOM = 80;
const INK = "#17171c", QUIET = "#62626c", LINE = "#e2e2e8", CURVE = "#2563eb", END = "#c8261b";

/** Draw it on `canvas`, which may be any that has a 2D context. */
export function draw(canvas, { points, events, end_km: end }, about, name) {
  canvas.width = WIDTH;
  canvas.height = HEIGHT;
  const g = canvas.getContext("2d");
  const { width, across, top, up } = bounds(points);
  const x = (v) => LEFT + (v / width) * (WIDTH - LEFT - RIGHT);
  const y = (v) => HEIGHT - BOTTOM - (v / top) * (HEIGHT - TOP - BOTTOM);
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
  const ends = [about.a_end, about.z_end].filter(Boolean).join(" to ");
  say([about.fibre, ends].filter(Boolean).join(" · ") || name, LEFT, 52, { size: 34, ink: INK, weight: 600 });
  say(`${absolute(about.taken_at)} · ${about.wavelength_nm} nm · pulse ${about.pulse_ns} ns${about.loss_db == null ? "" : ` · loss ${about.loss_db} dB`}`, LEFT, 90);
  for (let v = 0; v <= top + up / 2; v += up) {
    rule(LEFT, y(v), WIDTH - RIGHT, y(v), LINE);
    say(String(v), LEFT - 14, y(v) + 7, { align: "right" });
  }
  for (let v = 0; v <= width; v += across) say(String(v), x(v), HEIGHT - BOTTOM + 34, { align: "center" });
  say("km", WIDTH - RIGHT, HEIGHT - 14, { align: "right" });
  say("dB", LEFT - 14, TOP - 18, { align: "right" });
  events.filter((e) => e.kind !== "end" && e.km <= (end ?? width))
    .forEach((e) => rule(x(e.km), HEIGHT - BOTTOM, x(e.km), HEIGHT - BOTTOM - 26, QUIET, 3));
  g.strokeStyle = CURVE;
  g.lineWidth = 3;
  g.lineJoin = "round";
  g.beginPath();
  points.forEach(([a, b], i) => (i ? g.lineTo(x(a), y(b)) : g.moveTo(x(a), y(b))));
  g.stroke();
  if (end != null) {
    rule(x(end), TOP, x(end), HEIGHT - BOTTOM, END, 3);
    const left = end > width * 0.6;
    say(`Ends at ${km(end)}`, x(end) + (left ? -14 : 14), TOP + 26, { size: 28, ink: END, weight: 600, align: left ? "right" : "left" });
  }
}

/** Save it as a PNG beside the trace's own name. */
export function save(trace, about, name) {
  const canvas = globalThis.document.createElement("canvas");
  draw(canvas, trace, about, name);
  canvas.toBlob((blob) => {
    if (!blob) return;
    const link = globalThis.document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `${name.replace(/\.sor$/i, "")}.png`;
    link.click();
    globalThis.setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
  }, "image/png");
}
