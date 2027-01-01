/* Config → Availability: the details of what is picked in the picture (ADR #556).
 *
 * What was a card of its own is now the detail of the thing it describes, shown beside the
 * picture when that thing is picked: the database's failover on the database, the outside
 * monitors' calls on the monitor, each broker's silence on the brokers, the hand-over and the
 * pods' size on the appliance (`availcluster.js`), a node's OS, version and size on the node.
 */

import { html, cx } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";
import { count, plural, relative, timeTitle } from "../../../core/format.js";
import { partHref } from "../../../core/brokers.js";
import { HandOver, PodSize, StateChip, seconds } from "./availcluster.js";
import { CopyFix, Fix } from "./availfixes.js";
import { ctrTone, nodeTone, podTone, shortOs } from "./availtopo.js";

const mib = (m) => (m == null ? "—" : m >= 1024 ? `${(m / 1024).toFixed(1)} GiB` : `${m} MiB`);
const cores = (m) => (m == null ? "—" : `${(m / 1000).toFixed(m % 1000 ? 1 : 0)} CPU`);
const when = (t) => (t ? html`<span title=${timeTitle(t)}>${relative(t)}</span>` : "—");

function Facts({ rows }) {
  return html`<dl class="topo-facts">${rows.filter((r) => r && r[1] != null && r[1] !== "" && r[1] !== false)
    .map(([k, v]) => html`<div key=${k}><dt>${k}</dt><dd>${v}</dd></div>`)}</dl>`;
}

function Head({ icon, title, tone, words }) {
  return html`<div class="avl-detail-head"><${Icon} name=${icon} /><h4>${title}</h4>
    <${StateChip} state=${tone === "unknown" ? "unknown" : tone} />${words ? html`<span class="muted">${words}</span>` : null}</div>`;
}

function Database({ database }) {
  const failover = database.failover || {};
  const server = database.server || {};
  const replicas = server.replicas || [];
  return html`<${Facts} rows=${[
    ["Role", database.error ? `did not answer (${database.error})` : server.standby ? "Standby (read-only)" : "Primary"],
    ["Version", server.version && `PostgreSQL ${server.version}`],
    ["Commits", server.synchronous_commit && html`<code>${server.synchronous_commit}</code>${server.synchronous_standby_names
      ? html` · waits for <code>${server.synchronous_standby_names}</code>` : " · waits for no standby"}`],
    ["Hosts", (failover.hosts || []).join(", ")],
    ["Reconnects", `${failover.reconnects || 0} · ${plural(failover.switches || 0, "switch", "switches")} of primary`],
  ]} />
  ${replicas.length ? html`<table class="data avl-table"><thead><tr><th scope="col">Streams to</th>
      <th scope="col">Sync</th><th scope="col" class="num">Lag</th></tr></thead>
    <tbody>${replicas.map((r, i) => html`<tr key=${r.name || i}><td class="mono">${r.name || "—"}</td>
      <td>${r.sync_state || r.state || (server.monitor === false ? "hidden" : "unknown")}</td><td class="num">${seconds(r.lag_s)}</td></tr>`)}</tbody></table>` : null}`;
}

function Probes({ probes, fix }) {
  const rows = Object.entries(probes || {});
  return html`${rows.length ? html`<table class="data avl-table"><thead><tr><th scope="col">Probe</th>
      <th scope="col" class="num">Calls</th><th scope="col">Last</th><th scope="col">From</th></tr></thead>
    <tbody>${rows.map(([path, p]) => html`<tr key=${path}><td class="mono">${path}</td><td class="num">${count(p.count)}</td>
      <td>${when(p.last_at)}</td><td class="mono">${p.last_from}</td></tr>`)}</tbody></table>`
    : html`<p class="muted">Never called from outside.</p>`}
    <${CopyFix} label="Copy the address to monitor" text=${`${globalThis.location?.origin || ""}${fix?.monitor || "/readyz"}`} />`;
}

function Brokers({ brokers, checks }) {
  const warned = new Set(checks.filter((c) => c.key.startsWith("broker:") && c.state === "warn").map((c) => c.key));
  return html`<table class="data avl-table"><thead><tr><th scope="col">Broker</th><th scope="col">Last trap</th>
      <th scope="col">Silence alert</th><th scope="col">State</th></tr></thead>
    <tbody>${brokers.map((b) => html`<tr key=${b.id} class=${cx(!b.enabled && "row-muted")}>
      <td><a href=${partHref(b.id, "availability")}>${b.name}</a></td>
      <td>${b.last_trap ? when(b.last_trap) : html`<span class="muted">never</span>`}</td>
      <td>${b.silence_alert_s ? `after ${Math.round(b.silence_alert_s / 60)} min` : html`<span class="muted">off</span>`}</td>
      <td><${StateChip} state=${!b.enabled ? "off" : warned.has(`broker:${b.id}`) ? "warn" : "ok"} /></td></tr>`)}</tbody></table>`;
}

function Container({ c }) {
  return html`<${Facts} rows=${[
    ["Image", c.image && html`<code>${c.image}</code>`],
    ["State", `${c.state}${c.reason ? ` (${c.reason})` : ""}`],
    ["Running since", c.since && when(c.since)],
    ["Restarts", `${c.restarts}${c.last_reason ? ` · last: ${c.last_reason}` : ""}`],
  ]} />`;
}

/** The details of `id`: a node, a pod, a container, a compose container, an input or the frame. */
export function Detail({ id, data, writable, onSaved }) {
  const t = data.topology || {};
  const checks = data.checks || [];
  const fixOf = (key) => (checks.find((c) => c.key === key) || {}).fix;
  if (!id) return null;
  if (id === "in:brokers") {
    return html`<${Head} icon="network" title="Brokers" tone=${checks.some((c) => c.key.startsWith("broker:") && c.state === "warn") ? "warn" : "ok"} />
      <${Brokers} brokers=${data.brokers || []} checks=${checks} />`;
  }
  if (id === "in:monitor") {
    const probe = checks.find((c) => c.key === "probe") || {};
    return html`<${Head} icon="eye" title="Outside monitor" tone=${probe.state || "unknown"} />
      <${Probes} probes=${data.probes} fix=${probe.fix} />`;
  }
  if (id === "cluster") {
    return html`<${Head} icon=${t.platform === "kubernetes" ? "network" : "server"} title=${t.platform === "kubernetes"
      ? `Cluster · ${t.distribution === "k3s" ? "k3s" : "Kubernetes"}` : "This host"} tone=${t.error ? "unknown" : "ok"} />
      <${Facts} rows=${[["Version", t.version], ["Nodes", t.nodes && t.nodes.length], ["Namespace", t.namespace],
        ["Not shown", t.error && html`<span class="muted">${t.error}</span>`]]} />
      ${fixOf("failover") ? html`<${Fix} fix=${fixOf("failover")} onDone=${onSaved} />` : null}`;
  }
  if (id.startsWith("node:")) {
    const n = (t.nodes || []).find((x) => `node:${x.name}` === id);
    if (!n) return null;
    return html`<${Head} icon="server" title=${n.name} tone=${nodeTone(n)} words=${n.ready === false ? "Not ready" : n.unschedulable ? "Cordoned" : null} />
      <${Facts} rows=${[["System", n.os && `${shortOs(n.os)} · ${n.arch}`], ["Kubernetes", n.kubelet],
        ["Runtime", n.runtime], ["Address", n.address && html`<code>${n.address}</code>`], ["Zone", n.zone],
        ["Size", n.cpu_m != null && `${cores(n.cpu_m)} · ${mib(n.memory_mib)}`],
        ["Roles", (n.roles || []).join(", ")], ["Pressure", (n.pressure || []).join(", ")]]} />
      ${n.ready && n.unschedulable ? html`<p class="muted">No new pod starts here until its maintenance is over:</p>
        <${CopyFix} label="Open it again" text=${`kubectl uncordon ${n.name}`} />` : null}
      ${n.ready === false ? html`<p class="muted">Its pods stay where they are until it answers. If it is off for good,
        let them start elsewhere:</p><${CopyFix} label="Only once it is really off"
        text=${`kubectl taint nodes ${n.name} node.kubernetes.io/out-of-service=nodeshutdown:NoExecute`} />` : null}`;
  }
  if (id.startsWith("ctr:")) {
    const [pod, name] = id.slice(4).split("/");
    const of = (t.pods || []).find((p) => p.name === pod) || {};
    const c = (of.containers || []).find((x) => x.name === name);
    return c ? html`<${Head} icon="box" title=${`${pod} / ${name}`} tone=${ctrTone(c, of)} /><${Container} c=${c} />` : null;
  }
  const pod = (t.pods || []).find((p) => `pod:${p.name}` === id);
  const box = (t.containers || []).find((c) => `c:${c.name}` === id);
  const item = pod || box;
  if (!item) return null;
  const tone = pod ? podTone(pod) : item.ready ? "ok" : "warn";
  const kind = item.kind;
  const leads = kind === "appliance" && (item.role === "leader" || item.name === t.me);
  return html`<${Head} icon=${kind === "database" ? "database" : kind === "backup" ? "download" : "box"}
      title=${item.name} tone=${tone} words=${item.lost ? "its node does not answer" : item.role} />
    <${Facts} rows=${[["Node", pod && pod.node], ["Waits for", pod && pod.waits_for], ["Since", item.since && when(item.since)],
      ["Version", kind === "database" ? null : item.version], ["Size", pod && pod.cpu_m != null && `${cores(pod.cpu_m)} · ${mib(pod.memory_mib)}`],
      ["Containers", pod && (pod.containers || []).map((c) => `${c.name}${c.restarts ? ` (${c.restarts} restarts)` : ""}`).join(", ")]]} />
    ${kind === "database" && (!pod || item.role === "primary") ? html`<${Database} database=${data.database || {}} />` : null}
    ${kind === "backup" ? html`<${Facts} rows=${[["Streaming", item.state || "unknown"],
      ...Object.entries((data.backups || {}).last_good || {}).map(([k, r]) => [`Last ${k.replace("_", " ")}`, when(r.finished_at)])]} />` : null}
    ${leads && data.cluster ? html`<${HandOver} key=${item.name} cluster=${data.cluster} writable=${writable} />` : null}
    ${leads && data.cluster?.resources?.available ? html`<${PodSize} resources=${data.cluster.resources}
      writable=${writable} onSaved=${onSaved} />` : null}`;
}
