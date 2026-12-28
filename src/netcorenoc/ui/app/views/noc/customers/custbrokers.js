/* A customer's Access → From its brokers: the networks it already has a way into, and whether the
 * NOC reads its devices through them (ADR #613).
 *
 * A broker has its own access and the NOC its own; this borrows the first without ever holding it.
 * Two people agree to it: the broker's admin allows it there, a custodian turns it on here, and
 * either of them ends it alone. What the NOC may read is what the broker can: SNMP, and no more.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { count } from "../../../core/format.js";
import { can } from "../../../core/session.js";
import { InfoTip } from "../../../widgets/info.js";
import { Icon } from "../../../widgets/icons.js";
import { Toggle } from "../../../widgets/toggle.js";
import { Confirmed } from "../../broker/brokers/brokeraccessform.js";

/** One line on where the agreement stands, and its tone. */
function standing(b) {
  if (b.on && !b.enabled) return ["The broker is switched off", "warn"];
  if (b.on) return b.readable ? ["In use", "ok"] : ["It has no SNMP access yet", "warn"];
  if (b.offered) return ["Allowed by the broker: ready to use", "ready"];
  return [b.taken ? "The broker stopped allowing it" : "Not allowed by the broker's admin", "off"];
}

export class FromBrokers extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, asking: null, busy: false, error: null };
  }

  componentDidMount() { this.load(); }

  url(id) { return `/api/noc/customers/${this.props.c.id}/brokers${id ? `/${id}` : ""}`; }

  /** Whoever may not see it reads the rest of the page: this part is then not shown. */
  async load() {
    try { this.setState({ data: await get(this.url()) }); } catch { /* not shown */ }
  }

  async stop(b) {
    this.setState({ busy: true, error: null });
    try { this.setState({ data: await post(this.url(b.id), { on: false }), busy: false }); }
    catch (error) { this.setState({ busy: false, error }); }
  }

  render(_props, { data, asking, busy, error }) {
    if (!data || !data.brokers.length) return null;
    return html`<section class="cust-brokers" aria-labelledby="cust-brokers-h">
      <div class="part-head"><h3 id="cust-brokers-h">From its brokers</h3>
        <${InfoTip} label="How a broker's access is used">Routines and circuits read a device through its broker when none of
          the NOC's own credentials reaches it. The NOC never sees what the broker signs in with; each use is in the audit log.<//>
      </div>
      <div class="cust-broker-list">${data.brokers.map((b) => {
        const [said, tone] = standing(b);
        const locked = !data.may_change || busy || (!b.taken && !b.offered);
        return html`<div class=${cx("cust-broker", b.on && "on")} key=${b.id}>
          <span class="brk-tile-icon"><${Icon} name=${b.remote ? "globe" : "network"} /></span>
          <div class="cust-broker-text">
            ${can("brokers.read") ? html`<a href=${`#/brokers/${b.id}`}><b>${b.name}</b></a>` : html`<b>${b.name}</b>`}
            <span class=${`cust-broker-said said-${tone}`}><i aria-hidden="true"></i>${said}</span></div>
          <span class="cust-broker-fact"><b>${count(b.readable)}</b> of ${count(b.elements)} readable</span>
          <${Toggle} on=${b.taken} label=${b.taken ? "On" : "Off"} disabled=${locked}
            hint=${!b.offered && !b.taken ? "The broker's admin allows it first, on the broker's Access page"
              : data.may_change ? "Read this customer's devices through this broker" : "A custodian of the vault decides"}
            onToggle=${() => (b.taken ? this.stop(b) : this.setState({ asking: b }))} />
        </div>`;
      })}</div>
      ${error ? html`<p class="err" role="alert">${error.message}</p>` : null}
      ${asking ? html`<${Confirmed} icon="network" title=${`Read devices through “${asking.name}”`} sub=${this.props.c.name}
        act="Turn it on" onClose=${() => this.setState({ asking: null })}
        onConfirm=${async (stepup) => this.setState({ data: await post(this.url(asking.id), { on: true, stepup }), asking: null })}>
        <p>Routines, agents and circuits read its ${count(asking.readable)} readable elements over SNMP. The credential stays with the
          broker, and you can stop at any time.</p><//>` : null}
    </section>`;
  }
}
