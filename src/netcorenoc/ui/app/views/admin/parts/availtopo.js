/* Settings → System → Availability: where the appliance runs, drawn (ADR #556).
 *
 * One picture for each way it is deployed, from `GET /api/availability`'s `topology`:
 *
 *   * **Kubernetes** (k3s or any other) — the cluster, a box per node, and in each node the
 *     release's pods, each with its containers: the appliance's (leader, standby) and the
 *     database's (primary, replica);
 *   * **Docker Compose, or a host** — the containers in a row, as data flows through them.
 *
 * On the left, what feeds it: the brokers' traps and an outside monitor. Lines are the relations
 * the server reported — the leader writes to the primary, the primary streams to each replica and
 * to the backup — drawn after layout, so a resize redraws them. **Every box is a button**: a click
 * opens its details beside the picture (`availdetail.js`); colour is never alone, every state is
 * also a word in the button's name.
 */

import { html, Component, cx } from "../../../dom.js";
import { Icon } from "../../../icons.js";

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

/** "Debian GNU/Linux 13 (trixie)" → "Debian 13"; "Ubuntu 24.04.3 LTS" → "Ubuntu 24.04". */
export function shortOs(os) {
  const text = String(os || "");
  const m = text.match(/^(\w+)[^\d]*(\d+(?:\.\d+)?)/);
  return m ? `${m[1]} ${m[2]}` : text;
}

function Dot({ tone }) { return html`<span class=${`topo-dot topo-${tone}`} aria-hidden="true"></span>`; }

function Box({ id, tone, icon, title, sub, badge, selected, onPick, className }) {
  return html`<button type="button" data-topo=${id} aria-pressed=${selected === id ? "true" : "false"}
      class=${cx("topo-box", `topo-${tone}`, className, selected === id && "topo-on")}
      aria-label=${`${title}${badge ? `, ${badge}` : ""}: ${WORD[tone] || tone}`}
      onClick=${() => onPick(id)}>
    <${Dot} tone=${tone} />${icon ? html`<${Icon} name=${icon} />` : null}
    <span class="topo-name">${title}</span>${badge ? html`<span class="topo-badge">${badge}</span>` : null}
    ${sub ? html`<small class="topo-sub">${sub}</small>` : null}
  </button>`;
}

/** What feeds the appliance: the brokers' traps and an outside monitor. */
function Inputs({ inputs, selected, onPick }) {
  return html`<div class="topo-inputs">${inputs.map((i) => html`<${Box} key=${i.id} ...${i}
    selected=${selected} onPick=${onPick} className="topo-input" />`)}</div>`;
}

function Pod({ pod, selected, onPick }) {
  const id = `pod:${pod.name}`;
  return html`<div class=${cx("topo-pod", `topo-${pod.kind}`)}>
    <${Box} id=${id} tone=${podTone(pod)} icon=${pod.kind === "database" ? "database" : "box"}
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
  const loose = t.pods.filter((p) => !p.node);
  const kind = t.distribution === "k3s" ? "k3s" : "Kubernetes";
  return html`<div class="topo-frame">
    <${Box} id="cluster" tone=${t.error ? "unknown" : "ok"} icon="network"
      title=${`Cluster · ${kind}`} sub=${[t.version, `${t.nodes.length} node${t.nodes.length === 1 ? "" : "s"}`,
        t.namespace].filter(Boolean).join(" · ")} selected=${selected} onPick=${onPick}
      className="topo-frame-head" />
    <div class="topo-nodes">${t.nodes.map((n) => html`<div key=${n.name} class=${cx("topo-node", `topo-${nodeTone(n)}`)}>
      <${Box} id=${`node:${n.name}`} tone=${nodeTone(n)} icon="server" title=${n.name}
        badge=${(n.roles || []).includes("control-plane") ? "control plane" : null}
        sub=${shortOs(n.os)} selected=${selected} onPick=${onPick} className="topo-node-head" />
      <div class="topo-pods">${byNode(n.name).map((p) => html`<${Pod} key=${p.name} pod=${p}
        selected=${selected} onPick=${onPick} />`)}
        ${byNode(n.name).length ? null : html`<p class="topo-empty">No pod of this release</p>`}</div>
    </div>`)}
    ${loose.length ? html`<div class="topo-node topo-unknown"><p class="topo-empty">Not placed yet</p>
      <div class="topo-pods">${loose.map((p) => html`<${Pod} key=${p.name} pod=${p} selected=${selected}
        onPick=${onPick} />`)}</div></div>` : null}
    </div>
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
    <div class="topo-cols">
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
    for (const i of inputs) lines.push({ from: i.id, to: prefix + leader, label: i.line });
  }
  return lines;
}

/** One curve from the side of `a` facing `b`, as an SVG path, in `origin`'s coordinates. */
export function curve(a, b, origin) {
  const ay = a.top + a.height / 2 - origin.top;
  const by = b.top + b.height / 2 - origin.top;
  let x1; let x2;
  if (b.left >= a.right) { x1 = a.right; x2 = b.left; } else if (b.right <= a.left) { x1 = a.left; x2 = b.right; } else {
    const x = Math.min(a.right, b.right) - Math.min(a.width, b.width) / 2 - origin.left;
    const [y1, y2] = b.top >= a.bottom ? [a.bottom, b.top] : [a.top, b.bottom];
    const top = y1 - origin.top; const bottom = y2 - origin.top;
    return { d: `M${x} ${top} L${x} ${bottom}`, x: x + 4, y: (top + bottom) / 2 };
  }
  x1 -= origin.left; x2 -= origin.left;
  const mid = (x1 + x2) / 2;
  return { d: `M${x1} ${ay} C${mid} ${ay}, ${mid} ${by}, ${x2} ${by}`, x: mid, y: (ay + by) / 2 - 4 };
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
    const at = (id) => box.querySelector(`[data-topo="${id}"]`)?.getBoundingClientRect();
    const paths = lineList(this.props.topology, this.props.inputs).map((l) => {
      const a = at(l.from); const b = at(l.to);
      return a && b && a.width && b.width ? { ...curve(a, b, origin), label: l.label, key: `${l.from}>${l.to}` } : null;
    }).filter(Boolean);
    if (JSON.stringify(paths) !== JSON.stringify(this.state.paths)) this.setState({ paths });
  }

  render({ topology: t, inputs, selected, onPick }, { paths }) {
    const Body = t.platform === "kubernetes" ? Cluster : Containers;
    return html`<div class="topo" ref=${(el) => { this.box = el; }}>
      <svg class="topo-lines" aria-hidden="true" focusable="false">
        <defs><marker id="topo-arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7"
          orient="auto-start-reverse"><path d="M0 0 8 4 0 8Z" /></marker></defs>
        ${paths.map((p) => html`<g key=${p.key}><path d=${p.d} marker-end="url(#topo-arrow)" />
          <text x=${p.x} y=${p.y}>${p.label}</text></g>`)}
      </svg>
      <${Inputs} inputs=${inputs} selected=${selected} onPick=${onPick} />
      <${Body} t=${t} selected=${selected} onPick=${onPick} />
    </div>`;
  }
}
