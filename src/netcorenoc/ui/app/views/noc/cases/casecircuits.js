/* The circuits a case put down (ADR #587).
 *
 * Only for a customer whose service level is on. A circuit put here is down from the case's first
 * alarm until the case is restored, by itself; a person corrects the times, or says what does not
 * count, in the same form the customer's month uses.
 */

import { html, Component } from "../../../core/dom.js";
import { post, failureText } from "../../../core/api.js";
import { CircuitPick, OutageForm, clockText, lasted } from "../customers/outageform.js";

export class CaseCircuits extends Component {
  constructor(props) {
    super(props);
    this.state = { adding: null, editing: null, busy: false, error: null };
  }

  /** The list again, with this one in it, or without the one removed. */
  told(one) {
    const { sla } = this.props.c;
    const rest = sla.outages.filter((o) => o.id !== one.id);
    this.setState({ adding: null, editing: null, busy: false, error: null });
    this.props.onChanged({ ...sla, outages: one.deleted ? rest : [...rest, one].sort((a, b) => (a.designation < b.designation ? -1 : 1)) });
  }

  async add(circuit) {
    const { c } = this.props;
    this.setState({ busy: true, error: null });
    try {
      this.told(await post(`/api/noc/customers/${this.state.adding}/outages`, { circuit_id: circuit.id, situation_id: c.id }));
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  one(o) {
    if (this.state.editing === o.id) {
      return html`<${OutageForm} customer=${o.customer_id} outage=${o} reasons=${this.props.c.sla.reasons}
        onDone=${(done) => this.told(done)} onCancel=${() => this.setState({ editing: null })} />`;
    }
    const long = (o.ended_at ?? Date.now() / 1000) - o.began_at;
    return html`<p class="tk-head"><a class="mono" href=${`#/customers/${o.customer_id}/circuits/${o.circuit_id}`}>${o.designation}</a>
        ${o.ended ? null : html`<span class="badge badge-warn">Down</span>`}</p>
      <p class="tk-sub muted">${clockText(o.began)} · ${lasted(long)}${o.counts ? "" : " · not counted"}${" · "}
        <button type="button" class="linkish" aria-label=${`Change the outage of ${o.designation}`}
          onClick=${() => this.setState({ editing: o.id, adding: null })}>Change</button></p>`;
  }

  render({ c }, { adding, busy, error }) {
    if (!c.sla) return null;
    const { customers, outages } = c.sla;
    return html`<section class="panel-block case-circuits" aria-label="Circuits down">
      <h3>Circuits down</h3>
      ${outages.length ? html`<ul>${outages.map((o) => html`<li key=${o.id}>${this.one(o)}</li>`)}</ul>` : null}
      ${adding ? html`<${CircuitPick} key=${adding} id="case-circuit" customer=${adding} busy=${busy} onPick=${(k) => this.add(k)}
        label=${customers.length > 1 ? `Which of ${customers.find((o) => o.id === adding).name}'s?` : "Which circuit?"} />` : null}
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      <div class="tk-acts">${adding ? html`<button type="button" onClick=${() => this.setState({ adding: null, error: null })}>Done</button>`
        : customers.map((o) => html`<button type="button" key=${o.id} onClick=${() => this.setState({ adding: o.id, editing: null })}>
          Add ${customers.length > 1 ? `${o.name}'s` : "a circuit"}</button>`)}</div>
    </section>`;
  }
}
