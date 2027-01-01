/* A concentrator's sessions as a picture to send on (`picture.js`): how many were online, what
 * fell, when and why. It names no subscriber, as the screen does not. */

import { drawable, moment, scale, worst } from "../../../charts/sessions.js";
import { count } from "../../../core/format.js";
import { HEIGHT, INK, LEFT, LINE, RIGHT, WIDTH, download, sheet } from "./picture.js";

/** The three inks of the screen's light theme: a picture is always on white. */
const INKS = ["#0b62d0", "#b85c00", "#008f72"];
const FIRST = 190, LAST = HEIGHT - 60, HEAD = 46;

/** Draw it on `canvas`, which may be any that has a 2D context. */
export function draw(canvas, seen, about, name) {
  const fell = worst(about);
  const days = [about.first, about.last].map((at) => moment(at, { zoned: about.zoned, step: 60 }, true)).join(" to ");
  const { g, say, rule } = sheet(canvas, fell ? `${fell.when}: ${fell.what}` : name,
    [fell && `${fell.why}, ${fell.back}`, fell && name, days, about.zoned ? null : "clock of who wrote it"].filter(Boolean).join(" · "));
  const charts = drawable(seen);
  // The first is the one that is read: it takes two shares of the height.
  const share = (LAST - FIRST) / (charts.length + 1);
  const many = seen.at.length, wide = (WIDTH - LEFT - RIGHT) / many;
  let top = FIRST;
  charts.forEach(({ title, parts, line }, which) => {
    const foot = top + share * (which ? 1 : 2) - HEAD - 16;
    const { up, high } = scale(parts);
    const y = (n) => foot - (n / high) * (foot - top);
    let along = LEFT;
    say(title, along, top - 16, { ink: INK, weight: 600 });
    along += g.measureText(title).width + 30;
    parts.forEach(([part, ink, values]) => {
      const total = line ? `at most ${count(Math.max(...values))}` : `${part} ${count(values.reduce((a, b) => a + b, 0))}`;
      if (!line) { g.fillStyle = INKS[ink]; g.fillRect(along, top - 30, 16, 16); along += 24; }
      say(total, along, top - 16);
      along += g.measureText(total).width + 30;
    });
    for (let v = 0; v <= high; v += up) {
      rule(LEFT, y(v), WIDTH - RIGHT, y(v), LINE);
      say(count(v), LEFT - 14, y(v) + 7, { align: "right" });
    }
    const under = seen.at.map(() => 0);
    parts.forEach(([, ink, values]) => {
      g.fillStyle = INKS[ink];
      values.forEach((v, i) => {
        if (v) g.fillRect(LEFT + i * wide + (line ? 0 : 1), y(under[i] + v), wide - (line ? -0.5 : 2), y(under[i]) - y(under[i] + v));
        under[i] += v;
      });
    });
    top = foot + HEAD + 16;
  });
  [0, 1, 2, 3].forEach((i) => say(moment(seen.at[Math.round((i * (many - 1)) / 3)], seen), LEFT + (i * (WIDTH - LEFT - RIGHT)) / 3, HEIGHT - 24, { align: ["left", "center", "center", "right"][i] }));
}

/** Save it as a PNG beside the file's own name. */
export const save = (seen, about, name) => download((canvas) => draw(canvas, seen, about, name), name);
