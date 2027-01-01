/* What a case's faults reach (ADR #609): the circuits that pass there, and whose they are.
 *
 * The first question of a cut is who is without service. The bar answers it at a glance, against
 * every circuit in the book; under it each circuit says why it is there, because a person has to
 * be able to check it. A customer with no circuit written down has no such panel.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { keepFresh } from "../../../core/live.js";
import { count, plural } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";

const FIRST = 4;
const LOOK_MS = 30000;
const STATE = { affected: ["Affected", "alarm"], at_risk: ["At risk", "warn"] };
const BACK = ["Restored", "ok"];

export class CaseImpact extends Component {
  constructor(props) {
    super(props);
    this.state = { found: null, all: false };
  }

  componentDidMount() {
    this.read();
    this.stop = keepFresh(() => { if (!this.props.frozen) this.read(); }, LOOK_MS);
  }

  componentWillUnmount() { this.stop(); }

  componentDidUpdate(previous) {
    if (previous.sid !== this.props.sid || previous.asked !== this.props.asked) this.read();
  }

  async read() {
    const { sid } = this.props;
    try {
      const found = await get(`/api/noc/cases/${sid}/impact`);
      if (sid !== this.props.sid) return;
      this.setState({ found });
      this.props.onFound?.(found);
    } catch { /* the page it stands on says why nothing can be read */ }
  }

  render(_props, { found: f, all }) {
    if (!f || !f.known) return null;
    const shown = all ? f.circuits : f.circuits.slice(0, FIRST);
    return html`<section class="panel-block case-impact" aria-label="Impact">
      <h3>Impact</h3>
      ${f.circuits.length ? html`<${Share} f=${f} />
        <ul>${shown.map((c) => html`<${Circuit} key=${c.id} c=${c} over=${f.over} />`)}</ul>
        ${f.circuits.length > FIRST ? html`<button type="button" class="tap" onClick=${() => this.setState({ all: !all })}>
          ${all ? "Show fewer" : `Show all ${count(f.circuits.length)}`}</button>` : null}`
        : html`<p class="muted">${f.unplaced < f.known ? `None of the ${count(f.known - f.unplaced)} circuits on this network passes there.`
            : "No circuit's path names a device here."}</p>`}
      ${f.unplaced && f.unplaced < f.known ? html`<p class="hint" title="No device in their path is an element here">
        ${count(f.unplaced)} more could not be checked.</p>` : null}
    </section>`;
  }
}

/** How much of the book is reached: affected, at risk, and the rest. */
function Share({ f }) {
  const part = (n) => `flex-grow:${n}`;
  const rest = f.known - f.unplaced - f.affected - f.at_risk;
  const one = f.affected === 1;
  return html`<p class="impact-sum"><b>${count(f.affected)}</b>${" "}<span>${one ? "circuit" : "circuits"}
      ${" "}${f.over ? (one ? "was affected" : "were affected") : "affected"}${f.customers.length ? html`${" "}<span class="muted">· ${plural(f.customers.length, "customer")}</span>` : null}</span></p>
    <div class="impact-bar" role="img" aria-label=${`${f.affected} affected, ${f.at_risk} at risk, of ${f.known - f.unplaced} circuits checked`}>
      ${f.affected ? html`<i class="is-alarm" style=${part(f.affected)}></i>` : null}
      ${f.at_risk ? html`<i class="is-warn" style=${part(f.at_risk)}></i>` : null}
      ${rest ? html`<i style=${part(rest)}></i>` : null}</div>
    <p class="impact-key muted">${f.at_risk ? html`<b>${count(f.at_risk)}</b> at risk · ` : null}${count(f.known - f.unplaced)} checked</p>`;
}

function Circuit({ c, over }) {
  const [word, tone] = over ? BACK : STATE[c.state];
  return html`<li class=${cx("impact-one", `is-${tone}`)}>
    <p class="tk-head"><a class="mono" href=${`#/customers/${c.customer_id}/circuits/${c.id}`}>${c.designation}</a>
      <span class=${cx("badge", `badge-${tone}`)}>${word}</span></p>
    <p class="tk-sub"><${Icon} name="building" /> ${c.owner || c.customer}${c.bandwidth ? html`<span class="muted"> · ${c.bandwidth}</span>` : null}</p>
    <p class="tk-sub muted">${c.why}</p>
  </li>`;
}
