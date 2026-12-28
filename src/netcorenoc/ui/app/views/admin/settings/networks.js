/* What is each broker's own, from the Config area (ADR #590): a card a broker, and the way to its
 * access, traps, availability and models.
 *
 * Those are set on the broker's pages because each network has its own (ADR #525); someone looking
 * for them starts where settings are, so they are listed here and opened there.
 */

import { html, Component } from "../../../core/dom.js";
import { can } from "../../../core/session.js";
import { Icon } from "../../../widgets/icons.js";
import { Loading } from "../../../widgets/widgets.js";
import { INTAKE, brokerIcon, brokerList, onBrokers, partHref, refreshBrokers } from "../../../core/brokers.js";

/** Its settings: name, mark, the broker's screen, its query, what opening it needs. */
const OWN = [
  ["Access", "key", "access", "", "config.read"],
  ["Traps", "signal", "snmp", "", "config.read"],
  ["Availability", "pulse", "availability", "", "brokers.read"],
  ["Models", "cpu", "learning", "view=models", "scorer.read"],
  ["Autonomy", "promotion", "learning", "view=autonomy", "config.read"],
];

export class NetworkSettings extends Component {
  componentDidMount() {
    this.stop = onBrokers(() => this.setState({}));
    if (!brokerList()) refreshBrokers();
  }

  componentWillUnmount() { this.stop(); }

  render() {
    const brokers = brokerList();
    if (!brokers) return html`<${Loading} label="Reading the brokers" />`;
    const links = OWN.filter(([, , , , cap]) => can(cap));
    return html`<div class="net-cards">
      ${brokers.map((b) => html`<section class="set-card" key=${b.id} aria-label=${b.name}>
        <header class="net-card-head"><span class="record-icon"><${Icon} name=${brokerIcon(b)} /></span>
          <div><b>${b.name}</b><small class="muted">${b.customer} · ${INTAKE[b.intake][0]}</small></div>
          <a class="btn-ghost" href=${partHref(b.id)}>Open</a></header>
        <nav class="net-links" aria-label=${`${b.name}'s settings`}>
          ${links.map(([label, icon, part, query]) => html`<a key=${label} href=${partHref(b.id, part, query || undefined)}>
            <${Icon} name=${icon} /> ${label}</a>`)}</nav>
      </section>`)}
      ${can("brokers.write") ? html`<a class="net-add" href="#/brokers?add=port"><${Icon} name="network" /> Add a broker</a>` : null}
    </div>`;
  }
}
