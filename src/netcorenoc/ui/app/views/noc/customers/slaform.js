/* What a customer's contract asks of its circuits (ADR #587).
 *
 * A row per goal, read as a sentence: a measure, its limit, over how long, of which circuits — the
 * same words that find them in the circuit list, or every one. No two customers measure alike, so a
 * goal is only ever these four; where the customer is decides when its month begins.
 */

import { html, Component } from "../../../core/dom.js";
import { post, failureText } from "../../../core/api.js";
import { TIMEZONE } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { ZonePicker } from "../../../widgets/zones.js";

export const over = (months) => (months === 1 ? "the month" : months === 12 ? "a year" : `${months} months`);

/** "Availability ≥ 99.9%", "Time down ≤ 8 h". */
export function asks(goal, measure) {
  const unit = measure.unit === "%" ? "%" : measure.unit ? ` ${measure.unit}` : "";
  return `${measure.label} ${measure.unit === "%" ? "≥" : "≤"} ${goal.limit}${unit}`;
}

export class SlaForm extends Component {
  constructor(props) {
    super(props);
    const { sla } = props;
    this.state = { busy: false, error: null, begins: sla.begins, zone: sla.version ? sla.zone : TIMEZONE,
      goals: sla.goals.map((g) => ({ ...g, limit: String(g.limit) })) };
  }

  change(at, patch) {
    this.setState({ goals: this.state.goals.map((g, i) => (i === at ? { ...g, ...patch } : g)) });
  }

  async save(enabled) {
    const { customer, sla, onDone } = this.props;
    const { goals, zone, begins } = this.state;
    this.setState({ busy: true, error: null });
    try {
      onDone(await post(`/api/noc/customers/${customer}/sla`, { enabled, zone, begins, version: sla.version,
        goals: goals.map((g) => ({ ...g, limit: Number(g.limit) })) }));
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  goal(g, i) {
    const { measures, months } = this.props.sla;
    const id = `goal-${i}`;
    const percent = measures[g.measure].unit === "%";
    return html`<li key=${i} class="sla-goal-row">
      <div class="pe-field"><label for=${`${id}-measure`}>Measure</label>
        <select id=${`${id}-measure`} value=${g.measure} onChange=${(e) => this.change(i, { measure: e.currentTarget.value })}>
          ${Object.entries(measures).map(([key, m]) => html`<option key=${key} value=${key}>${m.label}</option>`)}</select></div>
      <div class="pe-field"><label for=${`${id}-limit`}>${percent ? "At least, %" : measures[g.measure].unit ? "At most, hours" : "At most"}</label>
        <input id=${`${id}-limit`} type="number" required min="0" max=${percent ? "100" : "10000"} step="any" value=${g.limit}
          onInput=${(e) => this.change(i, { limit: e.currentTarget.value })} /></div>
      <div class="pe-field"><label for=${`${id}-months`}>Over</label>
        <select id=${`${id}-months`} value=${String(g.months)} onChange=${(e) => this.change(i, { months: Number(e.currentTarget.value) })}>
          ${months.map((n) => html`<option key=${n} value=${String(n)}>${over(n)}</option>`)}</select></div>
      <div class="pe-field sla-goal-words"><label for=${`${id}-circuits`}>Circuits with</label>
        <input id=${`${id}-circuits`} maxlength="120" value=${g.circuits} placeholder="Every circuit, or words: 10G DWDM"
          onInput=${(e) => this.change(i, { circuits: e.currentTarget.value })} /></div>
      <button type="button" class="linkish danger-link" aria-label=${`Remove goal ${i + 1}`}
        onClick=${() => this.setState({ goals: this.state.goals.filter((_, at) => at !== i) })}><${Icon} name="cross" /></button>
    </li>`;
  }

  render({ sla, onCancel }, { goals, zone, begins, busy, error }) {
    return html`<form class="panel-block sla-form" onSubmit=${(e) => { e.preventDefault(); this.save(true); }}>
      <h3>What the contract asks</h3>
      ${goals.length ? html`<ol class="sla-goals-edit">${goals.map((g, i) => this.goal(g, i))}</ol>` : null}
      ${goals.length < 10 ? html`<button type="button" class="sla-add-goal" onClick=${() => this.setState({ goals: [...goals,
        { measure: "availability", limit: "", months: 1, circuits: "" }] })}>Add a goal</button>` : null}
      <div class="sla-when">
        <${ZonePicker} label="The customer's time zone" value=${zone} onPick=${(picked) => this.setState({ zone: picked })} />
        <div class="pe-field"><label for="sla-begins">On a case, an outage begins</label>
          <select id="sla-begins" value=${begins} onChange=${(e) => this.setState({ begins: e.currentTarget.value })}>
            <option value="alarm">at its first alarm</option><option value="case">when the case was opened</option></select></div>
      </div>
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      <div class="stepup-acts">
        <button type="submit" class="primary" disabled=${busy}>${busy ? "Saving…" : sla.enabled ? "Save" : "Turn on"}</button>
        <button type="button" onClick=${onCancel}>Cancel</button>
        ${sla.enabled ? html`<button type="button" class="linkish danger-link" disabled=${busy}
          title="What was recorded is kept" onClick=${() => this.save(false)}>Turn off</button>` : null}
      </div>
    </form>`;
  }
}
