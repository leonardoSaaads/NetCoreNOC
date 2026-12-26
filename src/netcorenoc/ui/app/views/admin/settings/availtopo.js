/* Settings → System → Availability: where the appliance runs, drawn (ADR #556).
 *
 * One picture for each way it is deployed, from `GET /api/availability`'s `topology`:
 *
 *   * **Kubernetes** (k3s or any other) — the cluster, a box per node, and in each node the
 *     release's pods, each with its containers: the appliance's (leader, standby) and the
 *     database's (primary, replica) — or, beside the cluster, the managed database it writes to;
 *   * **Docker Compose, or a host** — the containers in a row, as data flows through them.
 *
 * Above it, what feeds it: the brokers' traps and an outside monitor. Lines are the relations the
 * server reported — the leader writes to the primary, the primary streams to each replica and to
 * the backup — routed through the gaps between the nodes and along a lane below them, never across
 * a box (ADR #557); a resize redraws them, and the selected box's lines are the ones drawn strong.
 * **Every box is a button**: a click opens its details beside the picture (`availdetail.js`);
 * colour is never alone, every state is also a word in the button's name.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";

const ROLE = { leader: "Leader", standby: "Standby", primary: "Primary", replica: "Replica",
  receiver: "Backup", writes: "writes", streams: "streams" };
const WORD = { ok: "healthy", warn: "needs attention", off: "not set up", unknown: "unknown" };

/** A node's state: Ready, NotReady (or under pressure), or unknown (no permission to read it). */
export function nodeTone(n) {
  if (n.ready === null || n.ready === undefined) return "unknown";
  return n.ready && !(n.pressure || []).length ? "ok" : "warn";
}

export function podTone(p) {
  if (p.deleting) return "unknown";
  return p.ready ? "ok" : "warn";
}

export function ctrTone(c) { return c.ready ? "ok" : c.state === "terminated" ? "unknown" : "warn"; }

/** "Debian GNU/Linux 13 (trixie)" → "Debian 13"; "Ubuntu 24.04.3 LTS" → "Ubuntu 24.04";
 * "Red Hat Enterprise Linux 10.1 (Coughlan)" → "RHEL 10.1". */
export function shortOs(os) {
  const text = String(os || "").replace(/^Red Hat Enterprise Linux/, "RHEL");
  const m = text.match(/^(\w+)[^\d]*(\d+(?:\.\d+)?)/);
  return m ? `${m[1]} ${m[2]}` : text;
}

function Dot({ tone }) { return html`<span class=${`topo-dot topo-${tone}`} aria-hidden="true"></span>`; }

function Box({ id, tone, icon, title, sub, badge, selected, onPick, className }) {
  return html`<button type="button" data-topo=${id} aria-pressed=${selected === id ? "true" : "false"}
      class=${cx("topo-box", `topo-${tone}`, className, selected === id && "topo-on")} title=${title}
      aria-label=${`${title}${badge ? `, ${badge}` : ""}: ${WORD[tone] || tone}`}
      onClick=${() => onPick(id)}>
    <${Dot} tone=${tone} />${icon ? html`<${Icon} name=${icon} />` : null}
    <span class="topo-name">${title}</span>${badge ? html`<span class="topo-badge">${badge}</span>` : null}
    ${sub ? html`<small class="topo-sub">${sub}</small>` : null}
  </button>`;
}

/** What feeds the appliance: the brokers' traps and an outside monitor. */
function Inputs({ inputs, selected, onPick }) {
  return html`<div class="topo-inputs" style=${`--lanes:${inputs.length}`}>${inputs.map((i) => html`<${Box} key=${i.id} ...${i}
    selected=${selected} onPick=${onPick} className="topo-input" />`)}</div>`;
}

function Pod({ pod, selected, onPick }) {
  const id = `pod:${pod.name}`;
  return html`<div class=${cx("topo-pod", `topo-${pod.kind}`)}>
    <${Box} id=${id} tone=${podTone(pod)}
      title=${pod.name} badge=${ROLE[pod.role] || pod.role} selected=${selected} onPick=${onPick}
      className="topo-pod-head" />
    <div class="topo-ctrs">${(pod.containers || []).map((c) => html`<${Box} key=${c.name}
      id=${`ctr:${pod.name}/${c.name}`} tone=${ctrTone(c)} title=${c.name}
      badge=${c.restarts ? `${c.restarts}×` : null} selected=${selected} onPick=${onPick}
      className="topo-ctr" />`)}</div>
  </div>`;
}

function Cluster({ t, selected, onPick }) {
  const byNode = (name) => t.pods.filter((p) => p.node === name);
  const loose = t.pods.filter((p) => !p.node && !p.external);
  const outside = t.pods.filter((p) => p.external);
  const kind = t.distribution === "k3s" ? "k3s" : "Kubernetes";
  // "control plane" only tells nodes apart where some are not: k3s's servers all are (ADR #557).
  const plane = (n) => (n.roles || []).includes("control-plane");
  const mixed = t.nodes.some(plane) && !t.nodes.every(plane);
  return html`<div class=${cx("topo-site", outside.length && "topo-site-out")}><div class="topo-frame">
    <${Box} id="cluster" tone=${t.error ? "unknown" : "ok"} icon="network"
      title=${`Cluster · ${kind}`} sub=${[t.version, `${t.nodes.length} node${t.nodes.length === 1 ? "" : "s"}`,
        t.namespace].filter(Boolean).join(" · ")} selected=${selected} onPick=${onPick}
      className="topo-frame-head" />
    <div class="topo-nodes" style=${`--lanes:${(t.links || []).length}`}>${t.nodes.map((n) => html`<div key=${n.name} class=${cx("topo-node", `topo-${nodeTone(n)}`)}>
      <${Box} id=${`node:${n.name}`} tone=${nodeTone(n)} icon="server" title=${n.name}
        badge=${mixed && plane(n) ? "control plane" : null}
        sub=${shortOs(n.os)} selected=${selected} onPick=${onPick} className="topo-node-head" />
      <div class="topo-pods">${byNode(n.name).map((p) => html`<${Pod} key=${p.name} pod=${p}
        selected=${selected} onPick=${onPick} />`)}
        ${byNode(n.name).length ? null : html`<p class="topo-empty">No pod of this release</p>`}</div>
    </div>`)}
    ${loose.length ? html`<div class="topo-node topo-unknown"><p class="topo-empty">Not placed yet</p>
      <div class="topo-pods">${loose.map((p) => html`<${Pod} key=${p.name} pod=${p} selected=${selected}
        onPick=${onPick} />`)}</div></div>` : null}
    </div></div>
    ${outside.length ? html`<div class="topo-node topo-outside"><p class="topo-empty">Outside the cluster</p>
      ${outside.map((p) => html`<${Box} key=${p.name} id=${`pod:${p.name}`} tone=${podTone(p)} icon="database"
        title=${p.name} badge=${ROLE[p.role] || p.role} sub=${p.version && `v${p.version}`} selected=${selected}
        onPick=${onPick} className="topo-out-box" />`)}</div>` : null}
  </div>`;
}

const ICON = { appliance: "box", database: "database", backup: "download" };

/** Compose: the appliances in one column, the database and what streams from it in the next. */
function Containers({ t, selected, onPick }) {
  const host = t.platform === "containers" ? "This host · Docker" : "This host";
  const box = (c) => html`<${Box} key=${c.name} id=${`c:${c.name}`}
    tone=${c.ready ? "ok" : c.role ? "warn" : "unknown"} icon=${ICON[c.kind] || "box"} title=${c.name}
    badge=${ROLE[c.role] || c.role} sub=${c.version ? `v${String(c.version).replace(/^v/, "")}` : c.state}
    selected=${selected} onPick=${onPick} className="topo-ctr-box" />`;
  return html`<div class="topo-frame">
    <${Box} id="cluster" tone="ok" icon="server" title=${host} selected=${selected} onPick=${onPick}
      className="topo-frame-head" />
    <div class="topo-cols" style=${`--lanes:${(t.links || []).length}`}>
      <div class="topo-col">${t.containers.filter((c) => c.kind === "appliance").map(box)}</div>
      <div class="topo-col">${t.containers.filter((c) => c.kind !== "appliance").map(box)}</div>
    </div>
  </div>`;
}

/** The element ids a line joins: the server's links, and the inputs to whoever receives. */
export function lineList(t, inputs) {
  const prefix = t.platform === "kubernetes" ? "pod:" : "c:";
  const leader = t.platform === "kubernetes"
    ? (t.pods.find((p) => p.kind === "appliance" && p.role === "leader") || {}).name : t.me;
  const waits = (l) => (l.sync === "sync" || l.sync === "quorum" ? " · waits" : "");
  const lines = (t.links || []).map((l) => ({ from: prefix + l.from, to: prefix + l.to,
    label: `${ROLE[l.kind] || l.kind}${l.kind === "streams" ? waits(l) : ""}` }));
  if (leader) {
    for (const i of inputs) lines.push({ from: i.id, to: prefix + leader, label: i.line, input: true });
  }
  return lines;
}

const GAP = 6; // a line's distance from its column, and from the next line in the same gap
const LANE = 12; // between two lanes (the stylesheet keeps --lanes of them free)

/** The routes, as SVG paths in the picture's own coordinates (ADR #557). Each `line` carries the
 * rects of its two boxes (`a`, `b`) and of the columns they stand in (`ca`, `cb`: a node, or a
 * Compose column); `below` is the bottom of the lowest column and `above` the bottom of the inputs.
 * A line leaves its box by the side facing the other, runs in the gap beside its column to a lane
 * of its own, along it, and up the gap beside the other column into its side. From an input it
 * drops to a lane above the columns. Two lines in one gap keep apart. Between two columns side by
 * side (none `between` them) with room for its label (Compose's), a line crosses the gap straight. */
export function routes(lines, below, above) {
  const used = new Map();
  const gap = (col, side) => {
    const key = `${Math.round(col.left)}:${side}`;
    const k = used.get(key) || 0;
    used.set(key, k + 1);
    return side === "left" ? col.left - GAP - k * 4 : col.right + GAP + k * 4;
  };
  let low = 0; let high = 0;
  return lines.map((l) => {
    const { a, b, ca, cb } = l;
    const by = b.top + b.height / 2;
    if (l.input) {
      const lane = above + GAP + LANE * high++;
      const x1 = a.left + a.width / 2; const gx = gap(cb, "left");
      return { d: `M${x1} ${a.bottom} V${lane} H${gx} V${by} H${b.left}`, x: gx < x1 ? x1 - GAP : x1 + GAP,
        y: lane - 3, anchor: gx < x1 ? "end" : "start" };
    }
    const room = cb.left - ca.right;
    if (!l.between && room >= 6 * l.label.length + 2 * GAP && a.right <= cb.left) {
      const mid = (ca.right + cb.left) / 2; const ay = a.top + a.height / 2;
      return { d: `M${a.right} ${ay} H${mid} V${by} H${b.left}`, x: mid, y: Math.min(ay, by) - 4 };
    }
    const same = ca.left === cb.left;
    const sa = same || cb.left < ca.left ? "left" : "right";
    const sb = same ? "right" : sa === "left" ? "right" : "left";
    const gx1 = gap(ca, sa); const gx2 = gap(cb, sb);
    const lane = below + GAP + LANE * low++;
    const x1 = sa === "left" ? a.left : a.right; const x2 = sb === "left" ? b.left : b.right;
    return { d: `M${x1} ${a.top + a.height / 2} H${gx1} V${lane} H${gx2} V${by} H${x2}`,
      x: (gx1 + gx2) / 2, y: lane - 3 };
  });
}

export class Topology extends Component {
  constructor(props) {
    super(props);
    this.state = { paths: [] };
    this.box = null;
    this.redraw = () => this.draw();
  }

  componentDidMount() {
    this.draw();
    if (globalThis.ResizeObserver && this.box) {
      this.observer = new globalThis.ResizeObserver(this.redraw);
      this.observer.observe(this.box);
    } else globalThis.addEventListener?.("resize", this.redraw);
  }

  componentDidUpdate(previous) { if (previous.topology !== this.props.topology) this.draw(); }

  componentWillUnmount() {
    this.observer?.disconnect();
    globalThis.removeEventListener?.("resize", this.redraw);
  }

  draw() {
    const box = this.box;
    if (!box || !box.getBoundingClientRect) return;
    const origin = box.getBoundingClientRect();
    if (!origin.width) return;
    const here = (r) => r && { left: r.left - origin.left, right: r.right - origin.left, top: r.top - origin.top,
      bottom: r.bottom - origin.top, width: r.width, height: r.height };
    const el = (id) => box.querySelector(`[data-topo="${id}"]`);
    const col = (e) => here(e?.closest(".topo-node, .topo-col")?.getBoundingClientRect());
    const cols = [...box.querySelectorAll(".topo-node, .topo-col")].map((e) => here(e.getBoundingClientRect()));
    const ins = [...box.querySelectorAll(".topo-input")].map((e) => here(e.getBoundingClientRect()));
    const lines = lineList(this.props.topology, this.props.inputs).map((l) => {
      const a = here(el(l.from)?.getBoundingClientRect()); const b = here(el(l.to)?.getBoundingClientRect());
      const ca = col(el(l.from)); const cb = col(el(l.to));
      const between = ca && cb && cols.some((c) => c.left >= ca.right && c.right <= cb.left);
      return a && b && a.width && b.width && cb && (ca || l.input) ? { ...l, a, b, ca, cb, between } : null;
    }).filter(Boolean);
    const below = Math.max(0, ...cols.map((c) => c.bottom));
    const above = Math.max(0, ...ins.map((c) => c.bottom));
    const paths = routes(lines, below, above).map((r, i) => ({ ...r, label: lines[i].label,
      key: `${lines[i].from}>${lines[i].to}`, ends: [lines[i].from, lines[i].to] }));
    if (JSON.stringify(paths) !== JSON.stringify(this.state.paths)) this.setState({ paths });
  }

  render({ topology: t, inputs, selected, onPick }, { paths }) {
    const Body = t.platform === "kubernetes" ? Cluster : Containers;
    return html`<div class="topo" ref=${(el) => { this.box = el; }}>
      <svg class="topo-lines" aria-hidden="true" focusable="false">
        <defs><marker id="topo-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7"
          orient="auto-start-reverse"><path d="M0 0 8 4 0 8Z" /></marker>
          <marker id="topo-arrow-on" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7"
          orient="auto-start-reverse"><path d="M0 0 8 4 0 8Z" /></marker></defs>
        ${paths.map((p) => html`<g key=${p.key} class=${cx(p.ends.includes(selected) && "topo-line-on")}><path d=${p.d}
          marker-end=${p.ends.includes(selected) ? "url(#topo-arrow-on)" : "url(#topo-arrow)"} />
          <text x=${p.x} y=${p.y} text-anchor=${p.anchor || "middle"}>${p.label}</text></g>`)}
      </svg>
      <${Inputs} inputs=${inputs} selected=${selected} onPick=${onPick} />
      <${Body} t=${t} selected=${selected} onPick=${onPick} />
    </div>`;
  }
}
