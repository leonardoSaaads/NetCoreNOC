/* Config → Availability, the appliance's own processes (ADR #542): split from
 * `availability.js` at the module graph's byte ceiling. The seam is the subject: that file asks
 * whether the appliance could be recovered, this one who runs it and on what. ADR #556 draws the
 * instances in the picture (`availtopo.js`); what stays here is shown in the leader's details:
 *
 *   * **Hand over to the standby** behind a question and a step-up; never *force*: with no standby
 *     waiting it is not offered;
 *   * **Pod size** (Kubernetes only) — the CPU and memory every appliance pod runs with and is
 *     resized to in place, and a resize the node could not make.
 *
 * The state chip lives here, and `availability.js` re-exports it, so neither imports the other.
 */

import { html, Component } from "../../../core/dom.js";
import { post } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { StepUp, enrolment } from "../../../signin/stepup.js";
import { plural } from "../../../core/format.js";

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
      ${stopping ? html`<p class="ok" role="status">This leader is stopping. The standby takes over within seconds.</p>`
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

const sizeOf = (s) => (s ? `${(s.cpu_m / 1000).toFixed(s.cpu_m % 1000 ? 2 : 0)} CPU · ${s.memory_mib} MiB` : "—");

/** ADR #542: on Kubernetes, the size the leader keeps every appliance pod at (in place, without a
 * restart); off it, the container runtime's limits, shown on System → Environment. One line while
 * the pods agree; a pod that differs, or that its node could not resize, has its own. */
export class PodSize extends Component {
  constructor(props) {
    super(props);
    const now = props.resources.saved || (props.resources.pods.find((p) => p.spec) || {}).spec || {};
    this.state = { cpu: now.cpu_m || "", mem: now.memory_mib || "", stage: null };
  }

  render({ resources: r, writable, onSaved }, { cpu, mem, stage }) {
    const [cpuLo, cpuHi] = r.bounds.cpu_m;
    const [memLo, memHi] = r.bounds.memory_mib;
    const ok = cpu >= cpuLo && cpu <= cpuHi && mem >= memLo && mem <= memHi;
    const body = stage === "clear" ? {} : { cpu_m: Number(cpu), memory_mib: Number(mem) };
    const same = new Set(r.pods.map((p) => sizeOf(p.applied))).size === 1 && r.pods.every((p) => !p.error && !p.resize);
    return html`<section class="avl-size" aria-labelledby="avl-size-h">
      <h4 id="avl-size-h">Pod size</h4>
      ${!r.pods.length ? html`<p class="muted">The leader checks every pod each half minute.</p>`
        : html`<dl class="topo-facts">${same
            ? html`<div><dt>${r.pods.length > 1 ? "Every pod" : r.pods[0].name}</dt><dd>${sizeOf(r.pods[0].applied)}</dd></div>`
            : r.pods.map((p) => html`<div key=${p.name}><dt class="mono">${p.name}</dt>
                <dd>${p.applied ? sizeOf(p.applied) : html`<span class="muted">Not checked yet</span>`}${p.error ? html`<br /><span class="err">${p.error}</span>` : p.resize
                  ? html`<br /><${StateChip} state="warn" /> ${p.resize.reason || p.resize.state}: ${sizeOf(p.spec)} asked <small>${p.resize.message}</small>` : null}</dd></div>`)}
          <div><dt>Set by</dt><dd>${r.saved ? r.saved.set_by : "The chart"}</dd></div></dl>`}
      ${!writable ? null : stage === null ? html`<button type="button" onClick=${() => this.setState({ stage: "edit" })}>
          <${Icon} name="edit" /> Resize…</button>`
        : stage !== "edit" ? html`<${StepUp} secondFactor=${enrolment()}
          title=${stage === "clear" ? "Confirm: back to the chart's size" : "Confirm: resize every appliance pod"}
          action=${stage === "clear" ? "Clear" : "Resize"} consequence=${stage === "clear"
            ? "Running pods keep their size until they are replaced." : `Then every pod runs with ${sizeOf(body)}.`}
          onCancel=${() => this.setState({ stage: null })}
          onConfirm=${async (stepup) => {
            await post("/api/availability/resources", { ...body, stepup });
            this.setState({ stage: null });
            onSaved();
          }} />`
        : html`<form class="avl-form" aria-label="Every pod's size" onSubmit=${(e) => { e.preventDefault(); if (ok) this.setState({ stage: "set" }); }}>
          <label>CPU (millicores) <input type="number" min=${cpuLo} max=${cpuHi} step="50" value=${cpu} required
            onInput=${(e) => this.setState({ cpu: Number(e.currentTarget.value) })} /></label>
          <label>Memory (MiB) <input type="number" min=${memLo} max=${memHi} step="64" value=${mem} required
            onInput=${(e) => this.setState({ mem: Number(e.currentTarget.value) })} /></label>
          <div class="avl-actions">
            <button type="submit" class="primary" disabled=${!ok}>Resize…</button>
            <button type="button" onClick=${() => this.setState({ stage: null })}>Cancel</button>
            ${r.saved ? html`<button type="button" onClick=${() => this.setState({ stage: "clear" })}>Back to the chart's size…</button>` : null}
          </div></form>`}
    </section>`;
  }
}
