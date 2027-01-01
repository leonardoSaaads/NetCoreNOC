/* An OTDR trace as a picture to send on (`picture.js`): the curve, its events, the fibre, the date
 * and where the light ends. */

import { bounds, km } from "../../../charts/otdr.js";
import { absolute } from "../../../core/format.js";
import { ALARM, BOTTOM, HEIGHT, LEFT, LINE, QUIET, RIGHT, TOP, WIDTH, download, sheet } from "./picture.js";

const CURVE = "#2563eb";

/** Draw it on `canvas`, which may be any that has a 2D context. */
export function draw(canvas, { points, events, end_km: end }, about, name) {
  const ends = [about.a_end, about.z_end].filter(Boolean).join(" to ");
  const { g, say, rule } = sheet(canvas, [about.fibre, ends].filter(Boolean).join(" · ") || name,
    `${absolute(about.taken_at)} · ${about.wavelength_nm} nm · pulse ${about.pulse_ns} ns${about.loss_db == null ? "" : ` · loss ${about.loss_db} dB`}`);
  const { width, across, top, up } = bounds(points);
  const x = (v) => LEFT + (v / width) * (WIDTH - LEFT - RIGHT);
  const y = (v) => HEIGHT - BOTTOM - (v / top) * (HEIGHT - TOP - BOTTOM);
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
    rule(x(end), TOP, x(end), HEIGHT - BOTTOM, ALARM, 3);
    const left = end > width * 0.6;
    say(`Ends at ${km(end)}`, x(end) + (left ? -14 : 14), TOP + 26, { size: 28, ink: ALARM, weight: 600, align: left ? "right" : "left" });
  }
}

/** Save it as a PNG beside the trace's own name. */
export const save = (trace, about, name) => download((canvas) => draw(canvas, trace, about, name), name.replace(/\.sor$/i, ""));
