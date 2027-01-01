/* NOC → Customers → Circuits → Service level: one customer's month (ADR #587).
 *
 * Off until somebody turns it on for that customer. On, it is one page for one month: the figures,
 * each goal of the contract met or missed, the circuits that were down, and the outages all of it
 * was worked out from, each correctable in place. It prints as it is, and both tables are a CSV for
 * whoever measures another way. What it cannot know, it says at the end.
 */

import { html, Component } from "../../../core/dom.js";
import { get, failureText } from "../../../core/api.js";
import { monthName, plural } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { SlaForm } from "./slaform.js";
import { OutageForm } from "./outageform.js";
import { Circuits, Figures, Goals, Missing, Outages } from "./slareport.js";

/** The months to choose from: the one under way and the 23 before it, the latest first. */
function months(current) {
  const [year, month] = current.split("-").map(Number);
  return Array.from({ length: 24 }, (_, back) => {
    const at = year * 12 + month - 1 - back;
    return `${Math.floor(at / 12)}-${String(at % 12 + 1).padStart(2, "0")}`;
  });
}

export class ServiceLevel extends Component {
  constructor(props) {
    super(props);
    this.state = { sla: null, current: null, error: null, mode: null };
  }

  componentDidMount() { this.read(); }

  path(month, every) {
    const query = new URLSearchParams({ ...(month ? { month } : {}), ...(every ? { every: "true" } : {}) });
    return `/api/noc/customers/${this.props.c.id}/sla?${query}`;
  }

  async read(month) {
    try {
      this.show(await get(this.path(month)), month);
    } catch (error) {
      this.setState({ error: failureText(error) });
    }
  }

  show(sla, month) {
    const current = month || !sla.report ? this.state.current : sla.report.month;
    this.setState({ sla, current, error: null, mode: null });
  }

  /** The month again, after an outage was written. */
  again() { this.read(this.state.sla.report.month); }

  off() {
    const { sla, mode } = this.state;
    if (mode === "settings") return this.settings();
    return html`<div class="panel-block sla-off">
      <p>Availability and repair times of ${this.props.c.name}'s circuits, a month at a time, from the outages
        recorded on its cases or by hand.</p>
      <button type="button" class="primary" onClick=${() => this.setState({ mode: "settings" })}>
        ${sla.version ? "Turn on again" : "Turn on"}</button>
    </div>`;
  }

  settings() {
    return html`<${SlaForm} customer=${this.props.c.id} sla=${this.state.sla} onDone=${(sla) => this.show(sla)}
      onCancel=${() => this.setState({ mode: null })} />`;
  }

  month() {
    const { c } = this.props;
    const { sla, mode, current } = this.state;
    const r = sla.report;
    return html`<article class="sla-report" aria-label=${`${c.name}, ${monthName(r.month)}`}>
      <p class="sla-print">${c.name} · Service level · ${monthName(r.month)}${r.so_far ? ", so far" : ""}</p>
      <div class="part-bar sla-bar">
        <label class="visually-hidden" for="sla-month">Month</label>
        <select id="sla-month" value=${r.month} onChange=${(e) => this.read(e.currentTarget.value)}>
          ${months(current || r.month).map((m) => html`<option key=${m} value=${m}>${monthName(m)}${m === current ? " · so far" : ""}</option>`)}</select>
        <span class="record-actions">
          <button type="button" onClick=${() => this.setState({ mode: "add" })}>Add an outage</button>
          <button type="button" onClick=${() => globalThis.print()}>Print</button>
          <button type="button" onClick=${() => this.setState({ mode: "settings" })}><${Icon} name="settings" /> Contract</button></span>
      </div>
      ${mode === "settings" ? this.settings() : null}
      ${mode === "add" ? html`<${OutageForm} customer=${c.id} zone=${sla.zone} reasons=${sla.reasons} onDone=${() => this.again()}
        onCancel=${() => this.setState({ mode: null })} />` : null}
      <${Figures} report=${r} />
      <${Goals} report=${r} />
      <${Circuits} c=${c} report=${r} every=${() => get(this.path(r.month, true))} />
      <${Outages} c=${c} sla=${sla} onChanged=${() => this.again()} />
      <${Missing} sla=${sla} />
    </article>`;
  }

  render({ c }, { sla, error }) {
    return html`<div class="sla">
      <a class="linkish" href=${`#/customers/${c.id}/circuits`}>← ${plural(c.circuits, "circuit")}</a>
      <h3 class="sla-title">Service level <span class="badge">optional</span></h3>
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      ${!sla ? (error ? null : html`<p class="muted">Adding up the month…</p>`) : sla.enabled ? this.month() : this.off()}
    </div>`;
  }
}
