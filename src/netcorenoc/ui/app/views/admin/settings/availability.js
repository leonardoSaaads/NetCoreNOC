/* Config → Availability: could this appliance be recovered, and who would know if it
 * stopped? (ADR #540; drawn as a picture by ADR #556.)
 *
 * Read the way someone who is not an operator asks it, before an outage:
 *
 *   * **Where it runs** — a picture (`availtopo.js`): on Kubernetes the cluster, its nodes and the
 *     pods on each, with their containers; on Docker Compose the containers in a row. What feeds it
 *     (brokers, an outside monitor) on the left; lines for who writes to and streams from whom.
 *     A click on anything shows its details beside it (`availdetail.js`): the database's failover,
 *     the monitors' calls, each broker's silence, the hand-over and the pods' size;
 *   * **Checks** — each with one state (*OK*, *Act now* — also on the banner —, *Not set up*,
 *     *Unknown*) and, when it is not OK, the one button that puts it right (`availfixes.js`);
 *   * **Backups and drills** and the **thresholds** that decide *overdue* (`availrecords.js`).
 *
 * Admin-only, as the routes are: it names the database hosts, the nodes' addresses and where
 * monitors call from.
 */

import { html, Component } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { Loading, Failed } from "../../../widgets/widgets.js";
import { Icon } from "../../../widgets/icons.js";
import { keepFresh } from "../../../core/live.js";
import { can } from "../../../core/session.js";
import { count, relative, timeTitle } from "../../../core/format.js";
import { SetCard } from "./setrows.js";
import { BackupRecords, Thresholds } from "./availrecords.js";
import { STATES, StateChip } from "./availcluster.js";
import { CheckList } from "./availfixes.js";
import { Topology, nodeTone, podTone } from "./availtopo.js";
import { Detail } from "./availdetail.js";

export { CheckList, STATES, StateChip };

/** What the server itself checks again no sooner than (`availability.FRESH_S`). */
const LOOK_MS = 10000;

/** How many checks are in each state, worst first. */
function Tally({ checks }) {
  const by = (state) => checks.filter((c) => c.state === state).length;
  const parts = ["warn", "unknown", "off", "ok"].filter((s) => by(s)).map((s) => html`<span key=${s}
    class=${`avl-tally avl-${STATES[s][0]}`}>${count(by(s))} ${STATES[s][1].toLowerCase()}</span>`);
  return html`<p class="avl-summary" role="status">${parts}</p>`;
}

/** What feeds the appliance, for the picture's left edge. */
export function inputsOf(data) {
  const checks = data.checks || [];
  const brokers = data.brokers || [];
  const probe = checks.find((c) => c.key === "probe") || {};
  const heard = brokers.filter((b) => b.last_trap).length;
  const quiet = checks.some((c) => c.key.startsWith("broker:") && c.state === "warn");
  const calls = Object.values(data.probes || {}).reduce((n, p) => n + (p.count || 0), 0);
  return [
    { id: "in:brokers", tone: quiet ? "warn" : heard ? "ok" : "off", icon: "network",
      title: "Brokers", sub: !heard ? "no trap yet"
        : `${count(heard)}${heard < brokers.length ? ` of ${count(brokers.length)}` : ""} sending traps`, line: "traps" },
    { id: "in:monitor", tone: probe.state || "unknown", icon: "eye", title: "Outside monitor",
      sub: calls ? `${count(calls)} calls` : "never called", line: "checks" },
  ];
}

/** What to show first: something that needs attention, else the appliance itself. */
export function firstPick(t, inputs) {
  if (!t) return null;
  if (t.platform === "kubernetes") {
    const node = (t.nodes || []).find((n) => nodeTone(n) === "warn");
    if (node) return `node:${node.name}`;
    const pod = (t.pods || []).find((p) => podTone(p) === "warn");
    if (pod) return `pod:${pod.name}`;
    return t.me ? `pod:${t.me}` : "cluster";
  }
  const warn = inputs.find((i) => i.tone === "warn");
  return warn ? warn.id : `c:${t.me}`;
}

/** Whether what somebody picked is still there: a pod or a node can go while the screen is open. */
function stands(t, pick) {
  if (!pick || !t) return false;
  const [kind, name] = [pick.slice(0, pick.indexOf(":")), pick.slice(pick.indexOf(":") + 1).split("/")[0]];
  const among = { node: t.nodes, pod: t.pods, ctr: t.pods, c: t.containers }[kind];
  return !among || among.some((x) => x.name === name);
}

export class AvailabilitySettings extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, error: null, busy: false, pick: null };
    this.reload = () => { this.setState({ busy: true }); return this.read(); };
    this.pick = (pick) => this.setState({ pick });
  }

  componentDidMount() {
    this.reload();
    this.stop = keepFresh(() => this.read(), LOOK_MS);  // while a leader or a node is replaced
  }

  componentWillUnmount() { this.stop(); }

  async read() {
    try {
      this.setState({ data: await get("/api/availability"), error: null, busy: false });
    } catch (error) {
      this.setState({ error, busy: false });
    }
  }

  render({ onDirty }, { data, error, busy, pick }) {
    if (error && !data) return html`<${Failed} error=${error} retry=${this.reload} what="the availability checks" />`;
    if (!data) return html`<${Loading} label="Checking availability" />`;
    const writable = can("config.write");
    const inputs = inputsOf(data);
    const picked = stands(data.topology, pick) ? pick : firstPick(data.topology, inputs);
    const backups = data.backups || {};
    return html`<div class="set-stack avl">
      <div class="avl-head">
        <${Tally} checks=${data.checks} />
        ${error ? html`<span class="avl-tally avl-warn" role="alert" title=${error.message}>No answer now</span>` : null}
        <span class="muted">Checked <span title=${timeTitle(data.at)}>${relative(data.at)}</span></span>
        <button type="button" disabled=${busy} onClick=${this.reload}><${Icon} name="pulse" />
          ${busy ? "Checking…" : "Check now"}</button>
      </div>
      ${data.topology ? html`<div class="avl-map">
        <${SetCard} id="avl-where" title="Where it runs">
          <${Topology} topology=${data.topology} inputs=${inputs} selected=${picked} onPick=${this.pick} />
        <//>
        <aside class="avl-detail set-card" aria-label="Details" aria-live="polite">
          <${Detail} id=${picked} data=${data} writable=${writable} onSaved=${this.reload} />
        </aside>
      </div>` : null}
      <div class="avl-lower">
        <${SetCard} id="avl-checks" title="Checks">
          <${CheckList} checks=${data.checks} requests=${data.requests || {}} lastGood=${backups.last_good || {}}
            onDone=${this.reload} />
        <//>
        <div class="set-stack">
          <${BackupRecords} backups=${backups} writable=${writable} onSaved=${this.reload} />
          <${Thresholds} thresholds=${data.thresholds} defaults=${data.defaults} bounds=${data.bounds}
            writable=${writable} onDirty=${onDirty} onSaved=${this.reload} />
        </div>
      </div>
    </div>`;
  }
}
