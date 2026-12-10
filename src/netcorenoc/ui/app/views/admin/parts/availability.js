/* Settings → System → Availability: could this appliance be recovered, and who would know if it
 * stopped? (ADR #540, phases 1 and 2 of docs/plans/high-availability.md.)
 *
 * One screen, read top to bottom as an operator asks before an outage:
 *
 *   * **Checks** — each with one state: *OK*, *Act now* (also on the banner), *Not set up* (a gap,
 *     named, never shown as healthy) and *Unknown* (the database did not answer);
 *   * **Database failover** — the hosts in the URL, the one written to, its role and standbys;
 *   * **Backups and drills** — the newest good of each kind, the recent runs, and a record of one
 *     run outside (`availrecords.js`); the thresholds that decide *overdue* sit beside them;
 *   * **Outside monitors** — which probe an outside system called last, and from where;
 *   * **Brokers** — each network's intake and silence alert, a link to its own part.
 *
 * Admin-only, as the routes are: it names the database hosts and where monitors call from.
 */

import { html, Component, cx } from "../../../dom.js";
import { get } from "../../../api.js";
import { Loading, Failed } from "../../../widgets.js";
import { Icon } from "../../../icons.js";
import { can } from "../../../session.js";
import { count, plural, relative, timeTitle } from "../../../format.js";
import { partHref } from "../../../brokers.js";
import { SetCard, SetRow, Value } from "./setrows.js";
import { BackupRecords, Thresholds } from "./availrecords.js";

/** A check's state: tone, words, icon. */
export const STATES = {
  ok: ["ok", "OK", "check"],
  warn: ["warn", "Act now", "warn"],
  off: ["off", "Not set up", "info"],
  unknown: ["unknown", "Unknown", "info"],
};

/** One state, as words with a dot — never colour alone. */
export function StateChip({ state }) {
  const [tone, words] = STATES[state] || STATES.unknown;
  return html`<span class=${`avl-state avl-${tone}`}><span class="agent-dot" aria-hidden="true"></span>${words}</span>`;
}

/** Checks as a list: the state, what is checked, and the sentence that says what to do. */
export function CheckList({ checks, label = "Availability checks", empty = "Nothing to check here." }) {
  if (!checks.length) return html`<p class="set-note">${empty}</p>`;
  return html`<ul class="avl-checks" aria-label=${label}>${checks.map((c) => html`<li key=${c.key}
      class=${cx("avl-check", `avl-check-${(STATES[c.state] || STATES.unknown)[0]}`)}>
      <${StateChip} state=${c.state} />
      <div><b>${c.label}</b><p>${c.detail}</p></div></li>`)}</ul>`;
}

/** How many checks are in each state, worst first. */
function Tally({ checks }) {
  const by = (state) => checks.filter((c) => c.state === state).length;
  const parts = ["warn", "unknown", "off", "ok"].filter((s) => by(s)).map((s) => html`<span key=${s}
    class=${`avl-tally avl-${STATES[s][0]}`}>${count(by(s))} ${STATES[s][1].toLowerCase()}</span>`);
  return html`<p class="avl-summary" role="status">${parts}</p>`;
}

const seconds = (s) => (s == null ? "—" : s < 1 ? `${Math.round(s * 1000)} ms` : `${s.toFixed(1)} s`);

function Failover({ database }) {
  const failover = database.failover || {};
  const server = database.server || {};
  const hosts = failover.hosts || [];
  const replicas = server.replicas || [];
  return html`<${SetCard} id="avl-db" title="Database failover"
      note="The appliance tries each host in turn and writes only to the one that accepts writes.">
    <${SetRow} label="Hosts in the URL" help="Several hosts and target_session_attrs=read-write let the appliance follow a failover.">
      <ul class="set-chips" aria-label="Database hosts">${hosts.map((h) => html`<li key=${h}
        class=${cx("mono", h === failover.server && "avl-current")}>${h}${h === failover.server
          ? html` <small>(writing)</small>` : null}</li>`)}</ul>
    <//>
    <${SetRow} label="Server role" help="A standby refuses writes: /readyz answers 503 while the appliance is on one.">
      ${database.error ? html`<${Value} tone="warn">The database did not answer (${database.error})<//>`
        : html`<${Value} tone=${server.standby ? "warn" : null}>${server.standby ? "Standby (read-only)" : "Primary"} ·
          PostgreSQL ${server.version || "?"}<//>`}
    <//>
    <${SetRow} label="Synchronous commit"
      help="With a synchronous standby, a failover loses no committed trap.">
      <${Value}><code>${server.synchronous_commit || "?"}</code>${server.synchronous_standby_names
        ? html` · standbys <code>${server.synchronous_standby_names}</code>` : " · no synchronous standby"}<//>
    <//>
    <${SetRow} label="Standbys streaming"
      help=${server.monitor ? "From pg_stat_replication." : "The runtime role is not in pg_monitor: lag and state may be hidden."}>
      ${replicas.length ? html`<table class="data avl-table"><thead><tr><th scope="col">Standby</th>
          <th scope="col">State</th><th scope="col">Sync</th><th scope="col" class="num">Lag</th></tr></thead>
        <tbody>${replicas.map((r, i) => html`<tr key=${r.name || i}><td class="mono">${r.name || "—"}</td>
          <td>${r.state || "unknown"}</td><td>${r.sync_state || "unknown"}</td>
          <td class="num" title=${r.replays ? "Replay lag" : "Flush lag: a WAL receiver replays nothing"}>${seconds(r.lag_s)}${r.replays
            ? null : html` <small>flushed</small>`}</td></tr>`)}</tbody></table>`
        : html`<${Value}>None<//>`}
    <//>
    <${SetRow} label="Connections replaced"
      help=${`Each host is given ${failover.connect_timeout_s ?? "?"} s to answer; a silent link is dropped after ${failover.tcp_user_timeout_s ?? "?"} s, and a stalled one once another host answers as the primary.`}>
      <${Value}>${plural(failover.reconnects || 0, "reconnect")} · ${plural(failover.switches || 0, "switch", "switches")} of primary${failover.fenced ? ` · ${plural(failover.fenced, "stalled primary", "stalled primaries")} left` : ""}
        ${failover.switched_at ? html` · last <span
          title=${timeTitle(failover.switched_at)}>${relative(failover.switched_at)}</span> (from ${failover.previous})` : null}<//>
    <//>
  <//>`;
}

function Probes({ probes }) {
  const rows = Object.entries(probes || {});
  return html`<${SetCard} id="avl-probes" title="Outside monitors"
      note="Calls from this host itself — the container's health check — are not counted.">
    ${rows.length ? html`<table class="data avl-table"><thead><tr><th scope="col">Probe</th>
        <th scope="col" class="num">Calls</th><th scope="col">Last</th><th scope="col">From</th></tr></thead>
      <tbody>${rows.map(([path, p]) => html`<tr key=${path}><td class="mono">${path}</td>
        <td class="num">${count(p.count)}</td>
        <td><span title=${timeTitle(p.last_at)}>${relative(p.last_at)}</span></td>
        <td class="mono">${p.last_from}</td></tr>`)}</tbody></table>`
      : html`<p class="muted">No outside system has called /healthz, /readyz or /api/metrics since this
          process started. Point an uptime monitor at /readyz (deploy/monitoring).</p>`}
  <//>`;
}

function Brokers({ brokers, checks }) {
  const warned = new Set(checks.filter((c) => c.key.startsWith("broker:")).map((c) => c.key));
  return html`<${SetCard} id="avl-brokers" title="Brokers"
      note="Each broker's silence alert is set on its own Availability screen.">
    <table class="data avl-table"><thead><tr><th scope="col">Broker</th><th scope="col">Last trap</th>
      <th scope="col">Silence alert</th><th scope="col">State</th></tr></thead>
    <tbody>${brokers.map((b) => html`<tr key=${b.id} class=${cx(!b.enabled && "row-muted")}>
      <td><a href=${partHref(b.id, "availability")}>${b.name}</a></td>
      <td>${b.last_trap ? html`<span title=${timeTitle(b.last_trap)}>${relative(b.last_trap)}</span>`
        : html`<span class="muted">never</span>`}</td>
      <td>${b.silence_alert_s ? `after ${Math.round(b.silence_alert_s / 60)} min` : html`<span class="muted">off</span>`}</td>
      <td><${StateChip} state=${!b.enabled ? "off" : warned.has(`broker:${b.id}`) ? "warn" : "ok"} /></td>
    </tr>`)}</tbody></table>
  <//>`;
}

export class AvailabilitySettings extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, error: null, busy: false };
    this.reload = this.reload.bind(this);
  }

  componentDidMount() { this.reload(); }

  async reload() {
    this.setState({ busy: true });
    try {
      this.setState({ data: await get("/api/availability"), error: null, busy: false });
    } catch (error) {
      this.setState({ error, busy: false });
    }
  }

  render({ onDirty }, { data, error, busy }) {
    if (error && !data) return html`<${Failed} error=${error} retry=${this.reload} what="the availability checks" />`;
    if (!data) return html`<${Loading} label="Checking availability" />`;
    const writable = can("config.write");
    return html`<div class="set-stack avl">
      <div class="avl-head">
        <${Tally} checks=${data.checks} />
        <span class="muted">Checked <span title=${timeTitle(data.at)}>${relative(data.at)}</span></span>
        <button type="button" disabled=${busy} onClick=${this.reload}><${Icon} name="pulse" />
          ${busy ? "Checking…" : "Check now"}</button>
      </div>
      <${SetCard} id="avl-checks" title="Checks"
          note="What would stop traps being classified, or a restore from working. Act now is also on the banner.">
        <${CheckList} checks=${data.checks} />
      <//>
      <${Failover} database=${data.database} />
      <${BackupRecords} backups=${data.backups} writable=${writable} onSaved=${this.reload} />
      <${Thresholds} thresholds=${data.thresholds} defaults=${data.defaults} bounds=${data.bounds}
        writable=${writable} onDirty=${onDirty} onSaved=${this.reload} />
      <${Probes} probes=${data.probes} />
      <${Brokers} brokers=${data.brokers} checks=${data.checks} />
    </div>`;
  }
}
