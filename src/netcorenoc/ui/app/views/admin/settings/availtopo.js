/* Config → Availability: where the appliance runs, drawn (ADRs #556, #592).
 *
 * One picture, read left to right: **what sends** (the brokers' traps, an outside monitor) → **the
 * appliance** (its leader, its standbys) → **the database** (primary, replicas) → what streams from
 * it. Around the middle, where it runs:
 *
 *   * **Kubernetes** (k3s or any other) — the cluster, a lane per node, and in each lane the
 *     release's pods in their column, with their containers. A managed database stands outside.
 *     Nodes with no pod of this release are a line of their own, not empty boxes;
 *   * **Docker Compose, or a host** — the containers, in the same columns.
 *
 * Lines are the relations the server reported (`availroutes.js`), turning only in the gaps between
 * the columns; a resize redraws them, and the selected box's lines are drawn strong. **Every box is
 * a button**: a click opens its details beside the picture (`availdetail.js`); colour is never
 * alone, every state is also a word in the button's name.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";
import { lineList, routes } from "./availroutes.js";

const ROLE = { leader: "Leader", standby: "Standby", primary: "Primary", replica: "Replica",
  receiver: "Backup" };
const ICON = { appliance: "box", database: "database", backup: "download" };
const WORD = { ok: "healthy", warn: "needs attention", off: "not set up", unknown: "unknown" };

/** A node's state: Ready, NotReady (under pressure, or closed to new pods), or unknown (no
 *  permission to read it). */
export function nodeTone(n) {
  if (n.ready === null || n.ready === undefined) return "unknown";
  return n.ready && !n.unschedulable && !(n.pressure || []).length ? "ok" : "warn";
}

export function podTone(p) {
  if (p.deleting || p.lost) return "unknown";
  return p.ready ? "ok" : "warn";
}

export function ctrTone(c, pod) { return pod?.lost ? "unknown" : c.ready ? "ok" : c.state === "terminated" ? "unknown" : "warn"; }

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

/** A column: its name above, its boxes below. */
function Tier({ name, className, children }) {
  return html`<div class=${cx("topo-tier", className)}><span class="topo-tier-name">${name}</span>${children}</div>`;
}

/** "Replica · sync": the server's word for a replica the primary waits for. A pod whose node is
 *  gone, or that is being taken away, has no role left to play. */
function badgeOf(t, item) {
  if (item.lost) return "No answer";
  if (item.deleting) return "Stopping";
  const link = (t.links || []).find((l) => l.to === item.name && l.kind === "streams");
  const waits = link && (link.sync === "sync" || link.sync === "quorum");
  return `${ROLE[item.role] || item.role || ""}${waits ? " · sync" : ""}` || null;
}

function Pod({ pod, badge, selected, onPick }) {
  return html`<div class=${cx("topo-pod", `topo-${pod.kind}`)} data-topo-box=${`pod:${pod.name}`}>
    <${Box} id=${`pod:${pod.name}`} tone=${podTone(pod)} icon=${ICON[pod.kind]} title=${pod.name} badge=${badge}
      selected=${selected} onPick=${onPick} className="topo-pod-head" />
    <div class="topo-ctrs">${(pod.containers || []).map((c) => html`<${Box} key=${c.name}
      id=${`ctr:${pod.name}/${c.name}`} tone=${ctrTone(c, pod)} title=${c.name}
      badge=${c.restarts ? `${c.restarts}×` : null} selected=${selected} onPick=${onPick}
      className="topo-ctr" />`)}</div>
  </div>`;
}

function Cluster({ t, selected, onPick }) {
  const outside = t.pods.some((p) => p.external);
  const tiers = outside ? ["appliance"] : ["appliance", "database"];
  const kind = t.distribution === "k3s" ? "k3s" : "Kubernetes";
  // "control plane" only tells nodes apart where some are not: k3s's servers all are (ADR #557).
  const plane = (n) => (n.roles || []).includes("control-plane");
  const mixed = t.nodes.some(plane) && !t.nodes.every(plane);
  const busy = t.nodes.filter((n) => t.pods.some((p) => p.node === n.name));
  const idle = t.nodes.filter((n) => !busy.includes(n));
  const loose = t.pods.filter((p) => !p.node && !p.external);
  const head = (n) => html`<${Box} key=${n.name} id=${`node:${n.name}`} tone=${nodeTone(n)} icon="server" title=${n.name}
    badge=${n.ready === false ? "Not ready" : n.unschedulable ? "Cordoned" : mixed && plane(n) ? "control plane" : null} sub=${shortOs(n.os)} selected=${selected} onPick=${onPick}
    className="topo-node-head" />`;
  const cells = (pods) => html`<div class="topo-cells">${tiers.map((tier) => html`<div class="topo-cell" key=${tier}>
    ${pods.filter((p) => p.kind === tier).map((p) => html`<${Pod} key=${p.name} pod=${p} badge=${badgeOf(t, p)}
      selected=${selected} onPick=${onPick} />`)}</div>`)}</div>`;
  return html`<div class="topo-frame">
    <${Box} id="cluster" tone=${t.error ? "unknown" : "ok"} icon="network"
      title=${`Cluster · ${kind}`} sub=${[t.version, `${t.nodes.length} node${t.nodes.length === 1 ? "" : "s"}`,
        t.namespace].filter(Boolean).join(" · ")} selected=${selected} onPick=${onPick}
      className="topo-frame-head" />
    <div class="topo-lanes">
      <div class="topo-cells topo-cell-names" aria-hidden="true">${tiers.map((tier) => html`<span key=${tier}
        class="topo-tier-name">${tier === "appliance" ? "Appliance" : "Database"}</span>`)}</div>
      ${busy.map((n) => html`<div key=${n.name} class=${cx("topo-node", `topo-${nodeTone(n)}`)}>
        ${head(n)}${cells(t.pods.filter((p) => p.node === n.name))}</div>`)}
      ${loose.length ? html`<div class="topo-node topo-unknown"><p class="topo-empty">Not placed yet</p>${cells(loose)}</div>` : null}
    </div>
    ${idle.length ? html`<div class="topo-idle"><span class="topo-tier-name">No pod of this release</span>${idle.map(head)}</div>` : null}
  </div>`;
}

/** Compose, or a host: the containers of each column; what streams from the database after it. */
function Containers({ t, selected, onPick }) {
  const host = t.platform === "containers" ? "This host · Docker" : "This host";
  const written = new Set((t.links || []).filter((l) => l.kind === "writes").map((l) => l.to));
  const box = (c) => html`<${Box} key=${c.name} id=${`c:${c.name}`}
    tone=${c.ready ? "ok" : c.role ? "warn" : "unknown"} icon=${ICON[c.kind] || "box"} title=${c.name}
    badge=${badgeOf(t, c)} sub=${c.version ? `v${String(c.version).replace(/^v/, "")}` : c.state}
    selected=${selected} onPick=${onPick} className="topo-ctr-box" />`;
  const columns = [["Appliance", t.containers.filter((c) => c.kind === "appliance")],
    ["Database", t.containers.filter((c) => written.has(c.name))],
    ["Copies", t.containers.filter((c) => c.kind !== "appliance" && !written.has(c.name))]].filter(([, all]) => all.length);
  return html`<div class="topo-frame">
    <${Box} id="cluster" tone="ok" icon="server" title=${host} selected=${selected} onPick=${onPick}
      className="topo-frame-head" />
    <div class="topo-cells topo-cells-only">${columns.map(([name, all]) => html`<div class="topo-cell" key=${name}>
      <span class="topo-tier-name">${name}</span>${all.map(box)}</div>`)}</div>
  </div>`;
}

const WORDS = { writes: "writes", streams: "streams" };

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

  /** Measures the boxes and asks for the lines' paths; the gap of each is the space between the
   *  columns its boxes stand in — the frame's edge, where one of them is outside it. */
  draw() {
    const root = this.box;
    if (!root || !root.getBoundingClientRect) return;
    const origin = root.getBoundingClientRect();
    if (!origin.width) return;
    const rect = (e) => {
      const r = e && e.getBoundingClientRect();
      return r && r.width ? { left: r.left - origin.left, right: r.right - origin.left, top: r.top - origin.top,
        bottom: r.bottom - origin.top, height: r.height } : null;
    };
    const box = (id) => root.querySelector(`[data-topo-box="${id}"]`) || root.querySelector(`[data-topo="${id}"]`);
    const frame = rect(root.querySelector(".topo-frame"));
    const lines = lineList(this.props.topology, this.props.inputs).map((l) => {
      const [from, to] = [box(l.from), box(l.to)];
      const [a, b] = [rect(from), rect(to)];
      if (!a || !b || !frame) return null;
      const [ca, cb] = [from, to].map((e) => rect(e.closest(".topo-cell")));
      const back = Math.abs(a.left - b.left) < 2;
      const gap = back ? [Math.max(a.right, b.right), Math.max(a.right, b.right) + 44]
        : [ca ? (cb ? ca.right : frame.right) : a.right, cb ? (ca ? cb.left : frame.left) : b.left];
      return { ...l, a, b, gap, back };
    }).filter(Boolean);
    const heads = [...root.querySelectorAll(".topo-node-head")].map(rect).filter(Boolean);
    const paths = routes(lines, heads).map((r, i) => ({ ...r, kind: lines[i].kind, ends: [lines[i].from, lines[i].to] }));
    if (JSON.stringify(paths) !== JSON.stringify(this.state.paths)) this.setState({ paths });
  }

  render({ topology: t, inputs, selected, onPick }, { paths }) {
    const Body = t.platform === "kubernetes" ? Cluster : Containers;
    const outside = (t.pods || []).filter((p) => p.external);
    const on = (p) => p.ends.includes(selected);
    // The strong ones last: they are drawn over the others.
    const drawn = [...paths].sort((p, q) => on(p) - on(q));
    return html`<div class=${cx("topo", outside.length && "topo-has-out")} ref=${(el) => { this.box = el; }}>
      <svg class="topo-lines" aria-hidden="true" focusable="false">
        <defs>${["", "-on"].map((end) => html`<marker key=${end} id=${`topo-arrow${end}`} viewBox="0 0 8 8" refX="7"
          refY="4" markerWidth="7" markerHeight="7" markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path
          d="M0 0 8 4 0 8Z" /></marker>`)}</defs>
        ${drawn.map((p) => html`<g key=${p.ends.join(">")} class=${cx(`topo-line-${p.kind}`, on(p) && "topo-line-on")}>
          <path d=${p.d} marker-end=${`url(#topo-arrow${on(p) ? "-on" : ""})`} />
          ${p.word && WORDS[p.kind] ? html`<text x=${p.x} y=${p.y} text-anchor="middle">${WORDS[p.kind]}</text>` : null}</g>`)}
      </svg>
      <${Tier} name="Sends" className="topo-inputs">${inputs.map((i) => html`<${Box} key=${i.id} ...${i}
        selected=${selected} onPick=${onPick} className="topo-input" />`)}<//>
      <${Body} t=${t} selected=${selected} onPick=${onPick} />
      ${outside.length ? html`<${Tier} name="Outside the cluster" className="topo-outside">${outside.map((p) => html`<${Box}
        key=${p.name} id=${`pod:${p.name}`} tone=${podTone(p)} icon="database" title=${p.name}
        badge=${ROLE[p.role] || p.role} sub=${p.version && `v${p.version}`} selected=${selected} onPick=${onPick}
        className="topo-ctr-box" />`)}<//>` : null}
    </div>`;
  }
}
