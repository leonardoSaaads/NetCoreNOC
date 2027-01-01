/* The lines of the picture in Config → Availability: which there are, and where they run (ADR #592).
 *
 * The picture reads left to right — what sends, the appliance, the database, what streams from it —
 * so a line only ever turns in the **gap** between two columns, where no box stands. Pure functions
 * over measured rectangles: `availtopo.js` measures and draws, the tests call these alone.
 *
 *   * lines that leave one box for the same reason share one trunk: one line that branches, not
 *     several on top of each other;
 *   * trunks that share a gap stand apart, in the order that keeps them from crossing;
 *   * lines that arrive at one side of a box arrive at different heights;
 *   * where the two boxes stand level, the line is straight;
 *   * a trunk's word stands on its longest stretch clear of other lines and of the nodes' names.
 */

/** The lines: the server's relations, and what is sent to whoever receives. */
export function lineList(t, inputs) {
  const cluster = t.platform === "kubernetes";
  const prefix = cluster ? "pod:" : "c:";
  const leader = cluster ? (t.pods.find((p) => p.kind === "appliance" && p.role === "leader") || {}).name : t.me;
  const lines = (t.links || []).map((l) => ({ from: prefix + l.from, to: prefix + l.to, kind: l.kind }));
  if (leader) for (const i of inputs) lines.push({ from: i.id, to: prefix + leader, kind: i.line });
  return lines;
}

const PORT = 12; // between two lines arriving at the same side of a box
const EDGE = 9; // how near a box's corner a line may leave or arrive
const TURN = 7; // a corner's radius
const WORD = 20; // half the width of a word

const middle = (r) => r.top + r.height / 2;
const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), Math.max(lo, hi));

/** An orthogonal path through `points`, its corners rounded. */
export function rounded(points) {
  let d = `M${points[0][0]} ${points[0][1]}`;
  for (let i = 1; i < points.length - 1; i += 1) {
    const [px, py] = points[i - 1]; const [x, y] = points[i]; const [nx, ny] = points[i + 1];
    const into = Math.abs(x - px) + Math.abs(y - py); const out = Math.abs(nx - x) + Math.abs(ny - y);
    const r = Math.min(TURN, into / 2, out / 2);
    d += ` L${x - Math.sign(x - px) * r} ${y - Math.sign(y - py) * r}`;
    d += ` Q${x} ${y} ${x + Math.sign(nx - x) * r} ${y + Math.sign(ny - y) * r}`;
  }
  const [x, y] = points[points.length - 1];
  return `${d} L${x} ${y}`;
}

/** The middle of the longest stretch of a trunk where no line leaves it and no name (`names`, each
 *  its top and bottom) is written over it: where its word may stand. */
function clearing(turns, names) {
  const [top, end] = [Math.min(...turns), Math.max(...turns)];
  let at = top; let best = [top, top];
  for (const [from, to] of [...turns.map((y) => [y, y]), ...names].sort((p, q) => p[0] - q[0])) {
    const until = Math.min(from, end);
    if (until - at > best[1] - best[0]) best = [at, until];
    at = Math.max(at, to);
  }
  return (best[0] + best[1]) / 2;
}

/** Each line's path. A line brings the rectangles of its boxes (`a`, `b`) and its gap (`gap`: the
 *  two x between which it may turn); `back` says that both boxes stand in the same column, so it
 *  leaves and arrives by the right. The first line of a trunk carries the trunk's word, kept off
 *  the rectangles of `heads`. */
export function routes(lines, heads = []) {
  // Where each line arrives: side by side, in the order they come from, one above the other.
  const arriving = new Map();
  for (const l of lines) arriving.set(l.to, [...(arriving.get(l.to) || []), l]);
  const portOf = new Map();
  for (const group of arriving.values()) {
    [...group].sort((p, q) => middle(p.a) - middle(q.a)).forEach((l, i) => {
      const at = middle(l.b) + (i - (group.length - 1) / 2) * PORT;
      portOf.set(l, clamp(at, l.b.top + EDGE, l.b.bottom - EDGE));
    });
  }
  // The trunks of each gap: one per box and reason.
  const gaps = new Map();
  for (const l of lines) {
    const gap = `${Math.round(l.gap[0])}:${Math.round(l.gap[1])}`;
    if (!gaps.has(gap)) gaps.set(gap, new Map());
    const key = `${l.from} ${l.kind}`;
    gaps.get(gap).set(key, [...(gaps.get(gap).get(key) || []), l]);
  }
  const trunkOf = new Map(); const spoken = new Map();
  for (const trunks of gaps.values()) {
    const ordered = [...trunks.values()].sort((p, q) => middle(p[0].a) - middle(q[0].a));
    const fall = ordered.reduce((n, g) => n + portOf.get(g[0]) - middle(g[0].a), 0);
    if (fall >= 0) ordered.reverse(); // going down, the lower one turns first
    ordered.forEach((group, i) => {
      const [x0, x1] = group[0].gap;
      const x = Math.round(x0 + ((i + 1) * (x1 - x0)) / (ordered.length + 1));
      for (const l of group) trunkOf.set(l, x);
      const over = heads.filter((h) => h.left < x + WORD && h.right > x - WORD).map((h) => [h.top, h.bottom]);
      spoken.set(group[0], clearing([middle(group[0].a), ...group.map((l) => portOf.get(l))], over));
    });
  }
  return lines.map((l) => {
    const x = trunkOf.get(l); const to = Math.round(portOf.get(l));
    const level = !l.back && lines.filter((o) => o.from === l.from && o.kind === l.kind).length === 1
      && to >= l.a.top + EDGE && to <= l.a.bottom - EDGE;
    const from = level ? to : Math.round(middle(l.a));
    const end = Math.round(l.back ? l.b.right : l.b.left);
    const start = Math.round(l.a.right);
    const d = level ? `M${start} ${to} L${end} ${to}`
      : rounded([[start, from], [x, from], [x, to], [end, to]]);
    return { d, word: spoken.has(l), x: level ? (l.gap[0] + l.gap[1]) / 2 : x,
      y: level ? to - 6 : (spoken.get(l) || 0) + 4 };
  });
}
