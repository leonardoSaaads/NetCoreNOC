/* Settings → System → Availability, the appliance's own processes (ADR #542): split from
 * `availability.js` at the module graph's byte ceiling. The seam is the subject: that file asks
 * whether the appliance could be recovered, this one who runs it and on what. ADR #556 draws the
 * instances in the picture (`availtopo.js`); what stays here is shown in the leader's details:
 *
 *   * **Hand over to the standby** behind a question and a step-up; never *force*: with no standby
 *     waiting it is not offered;
 *   * **Pod size** (Kubernetes only) — the CPU and memory every appliance pod is resized to in
 *     place, each pod's size asked and applied, and a resize the node could not make.
 *
 * The state chip lives here, and `availability.js` re-exports it, so neither imports the other.
 */

import { html, Component } from "../../../core/dom.js";
import { post } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { session } from "../../../core/session.js";
import { StepUp } from "../../../signin/stepup.js";
import { plural } from "../../../core/format.js";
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

/** ADR #542: the one act on the appliance's processes — stop this leader so that its standby
 * leads, after a question and a step-up — and the traps a standby handed over, waiting. */
export class HandOver extends Component {
  constructor(props) {
    super(props);
    this.state = { stage: null, stopping: false };
  }

  render({ cluster, writable }, { stage, stopping }) {
    const waiting = cluster.standby_waiting;
    return html`<div class="avl-handover">
      ${cluster.handoff_waiting ? html`<p class="set-warn"><${Icon} name="warn" /> ${plural(cluster.handoff_waiting, "trap")} handed over, waiting for this leader</p>` : null}
      ${stopping ? html`<p class="ok" role="status">This leader is stopping. The standby takes over within seconds; reload the page then.</p>`
        : !writable || !waiting ? null
        : stage === null ? html`<button type="button" onClick=${() => this.setState({ stage: "ask" })}>
            <${Icon} name="transfer" /> Hand over to the standby…</button>`
        : stage === "ask" ? html`<div class="brk-ask" role="alertdialog" aria-labelledby="avl-ask-q">
            <p id="avl-ask-q" class="brk-ask-q"><${Icon} name="warn" /> <b>Hand over to the standby?</b></p>
            <p class="muted">This leader stops as it would for a restart; the standby takes over in seconds. Traps sent straight over UDP in those seconds may be lost — a broker proxy resends its own.</p>
            <div class="brk-ask-acts"><button type="button" class="danger" onClick=${() => this.setState({ stage: "confirm" })}>Yes, hand over</button>
              <button type="button" onClick=${() => this.setState({ stage: null })}>Cancel</button></div></div>`
        : html`<${StepUp} danger=${true} secondFactor=${enrolment()} title="Confirm: hand over to the standby"
            action="Hand over" consequence="Then this leader stops." onCancel=${() => this.setState({ stage: null })}
            onConfirm=${async (stepup) => {
              await post("/api/availability/handover", { stepup });
              this.setState({ stage: null, stopping: true });
            }} />`}
    </div>`;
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
        note="Every appliance pod, resized in place: no restart.">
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
