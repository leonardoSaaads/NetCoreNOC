/* Settings → System → Availability, the appliance's own processes (ADR #542): split from
 * `availability.js` at the module graph's byte ceiling. The seam is the subject: that file asks
 * whether the appliance could be recovered, this one who runs it and on what.
 *
 *   * **Appliance instances** — this process and its standby, and *Hand over to the standby* behind
 *     a question and a step-up; never *force*: with no standby waiting it is not offered;
 *   * **Pod size** (Kubernetes only) — the CPU and memory every appliance pod is resized to in
 *     place, each pod's size asked and applied, and a resize the node could not make.
 *
 * The state chip lives here, and `availability.js` re-exports it, so neither imports the other.
 */

import { html, Component } from "../../../dom.js";
import { post } from "../../../api.js";
import { Icon } from "../../../icons.js";
import { session } from "../../../session.js";
import { StepUp } from "../../../stepup.js";
import { plural, relative, timeTitle } from "../../../format.js";
import { SetCard, SetRow, Value } from "./setrows.js";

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

export const seconds = (s) => (s == null ? "—" : s < 1 ? `${Math.round(s * 1000)} ms` : `${s.toFixed(1)} s`);

const enrolment = () => ((session() || {}).twoFactor || {}).enrolled ? "enrolled" : "not-enrolled";

/** ADR #542: the appliance's own processes on this schema — who leads, who waits — and the one
 * act on them: stop this leader so that its standby leads, after a question and a step-up. */
export class Instances extends Component {
  constructor(props) {
    super(props);
    this.state = { stage: null, stopping: false };
  }

  render({ cluster, writable }, { stage, stopping }) {
    const rows = cluster.instances || [];
    const waiting = cluster.standby_waiting;
    return html`<${SetCard} id="avl-instances" title="Appliance instances"
        note="Two appliances on one schema: the one holding its lock leads, the other waits as a standby and takes over when the leader stops.">
      ${rows.length ? html`<table class="data avl-table"><thead><tr><th scope="col">Instance</th>
          <th scope="col">Role</th><th scope="col">Since</th><th scope="col">Seen</th><th scope="col">Version</th></tr></thead>
        <tbody>${rows.map((r) => html`<tr key=${r.name}><td class="mono">${r.name}${r.name === cluster.this
            ? html` <small>(this page)</small>` : null}</td>
          <td><${StateChip} state=${r.role === "leader" ? "ok" : r.seen_s < 30 ? "off" : "unknown"} />
            ${r.role === "leader" ? "Leader" : "Standby"}</td>
          <td><span title=${timeTitle(r.since)}>${relative(r.since)}</span></td>
          <td>${seconds(r.seen_s)} ago</td><td class="mono">${r.version}</td></tr>`)}</tbody></table>`
        : html`<p class="muted">Not reported yet: the leader writes its row every few seconds.</p>`}
      <${SetRow} label="Handed over" help="Traps a standby found in its own spool, waiting for this leader to classify them.">
        <${Value} tone=${cluster.handoff_waiting ? "warn" : null}>${plural(cluster.handoff_waiting || 0, "trap")} waiting<//>
      <//>
      ${stopping ? html`<p class="ok" role="status">This leader is stopping. The standby takes over within seconds; reload the page then.</p>`
        : !writable ? null : !waiting ? html`<p class="set-note">No standby is waiting, so there is nothing to hand over to: stopping this one would stop the appliance.</p>`
        : stage === null ? html`<div class="avl-handover"><button type="button" onClick=${() => this.setState({ stage: "ask" })}>
            <${Icon} name="transfer" /> Hand over to the standby…</button></div>`
        : stage === "ask" ? html`<div class="brk-ask" role="alertdialog" aria-labelledby="avl-ask-q">
            <p id="avl-ask-q" class="brk-ask-q"><${Icon} name="warn" /> <b>Hand over to the standby?</b></p>
            <p class="muted">This leader stops as it would for a restart: what it received is classified first or stays in its spool. The standby takes the lock and starts receiving; for those seconds, traps sent straight over UDP may be lost — a broker proxy resends its own.</p>
            <div class="brk-ask-acts"><button type="button" class="danger" onClick=${() => this.setState({ stage: "confirm" })}>Yes, hand over</button>
              <button type="button" onClick=${() => this.setState({ stage: null })}>Cancel</button></div></div>`
        : html`<${StepUp} danger=${true} secondFactor=${enrolment()} title="Confirm: hand over to the standby"
            action="Hand over" consequence="Then this leader stops." onCancel=${() => this.setState({ stage: null })}
            onConfirm=${async (stepup) => {
              await post("/api/availability/handover", { stepup });
              this.setState({ stage: null, stopping: true });
            }} />`}
    <//>`;
  }
}

const cores = (m) => `${m} m (${(m / 1000).toFixed(m % 1000 ? 2 : 0)} cores)`;
const sizeOf = (s) => (s ? `${cores(s.cpu_m)} · ${s.memory_mib} MiB` : "—");

/** ADR #542: on Kubernetes, the size the leader keeps every appliance pod at (in place, without a
 * restart); off it, the container runtime's limits, shown on System → Environment. */
export class PodSize extends Component {
  constructor(props) {
    super(props);
    const saved = props.resources.saved || {};
    this.state = { cpu: saved.cpu_m || "", mem: saved.memory_mib || "", stage: null };
  }

  render({ resources: r, writable, onSaved }, { cpu, mem, stage }) {
    const [cpuLo, cpuHi] = r.bounds.cpu_m;
    const [memLo, memHi] = r.bounds.memory_mib;
    const ok = cpu >= cpuLo && cpu <= cpuHi && mem >= memLo && mem <= memHi;
    const body = stage === "clear" ? {} : { cpu_m: Number(cpu), memory_mib: Number(mem) };
    return html`<${SetCard} id="avl-podsize" title="Pod size" tag="mechanism"
        note="Every appliance pod is resized in place to this size, without a restart. The StatefulSet is not changed: a pod it creates again is resized within half a minute.">
      <${SetRow} label="Saved size" help=${r.saved ? `By ${r.saved.set_by}.` : "None: each pod keeps the chart's size."}>
        <${Value}>${r.saved ? sizeOf(r.saved) : "The chart's"}<//>
      <//>
      ${r.pods.length ? html`<table class="data avl-table"><thead><tr><th scope="col">Pod</th>
          <th scope="col">Asked</th><th scope="col">Running with</th><th scope="col">Resize</th></tr></thead>
        <tbody>${r.pods.map((p) => html`<tr key=${p.name}><td class="mono">${p.name}</td>
          <td>${sizeOf(p.spec)}</td><td>${sizeOf(p.applied)}</td>
          <td>${p.error ? html`<span class="err">${p.error}</span>` : p.resize
            ? html`<${StateChip} state="warn" /> ${p.resize.reason || p.resize.state}<br /><small>${p.resize.message}</small>`
            : html`<${StateChip} state="ok" />`}</td></tr>`)}</tbody></table>`
        : html`<p class="muted">Not checked yet: the leader checks every pod every half minute.</p>`}
      ${!writable ? null : stage ? html`<${StepUp} secondFactor=${enrolment()}
          title=${stage === "clear" ? "Confirm: back to the chart's size" : "Confirm: resize every appliance pod"}
          action=${stage === "clear" ? "Clear" : "Resize"} consequence=${stage === "clear"
            ? "Running pods keep their size until they are replaced." : `Then every pod runs with ${sizeOf(body)}.`}
          onCancel=${() => this.setState({ stage: null })}
          onConfirm=${async (stepup) => {
            await post("/api/availability/resources", { ...body, stepup });
            this.setState({ stage: null });
            onSaved();
          }} />`
        : html`<form class="avl-form" aria-label="Pod size" onSubmit=${(e) => { e.preventDefault(); if (ok) this.setState({ stage: "set" }); }}>
          <label>CPU (millicores) <input type="number" min=${cpuLo} max=${cpuHi} step="50" value=${cpu} required
            onInput=${(e) => this.setState({ cpu: Number(e.currentTarget.value) })} /></label>
          <label>Memory (MiB) <input type="number" min=${memLo} max=${memHi} step="64" value=${mem} required
            onInput=${(e) => this.setState({ mem: Number(e.currentTarget.value) })} /></label>
          <div class="avl-actions">
            ${r.saved ? html`<button type="button" onClick=${() => this.setState({ stage: "clear" })}>Back to the chart's size…</button>` : null}
            <button type="submit" class="primary" disabled=${!ok}><${Icon} name="edit" /> Resize…</button>
          </div></form>`}
    <//>`;
  }
}
