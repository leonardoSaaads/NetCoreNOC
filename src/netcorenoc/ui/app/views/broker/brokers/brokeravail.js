/* A broker's Availability: is its network still reaching this appliance, and can the appliance
 * itself be relied on? (ADR #540.)
 *
 * The broker's own questions first — how its traps arrive, when the last one came, what its proxy
 * holds while its link is down, and after how much silence to warn — then the appliance's checks:
 * a broker is only as available as the appliance that classifies its traps. The silence alert is
 * set here, beside the intake it watches; the appliance's thresholds are set in Config →
 * Availability, which this screen links to.
 */

import { html, Component } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { Loading, Failed } from "../../../widgets/widgets.js";
import { Icon } from "../../../widgets/icons.js";
import { can } from "../../../core/session.js";
import { count, relative, timeTitle } from "../../../core/format.js";
import { INTAKE } from "../../../core/brokers.js";
import { SetCard, SetRow, Value } from "../../admin/settings/setrows.js";
import { CheckList } from "../../admin/settings/availability.js";

/** The silence alert's choices: seconds → words. Off is the default: a quiet lab is no outage. */
const SILENCE = [
  [0, "Off"], [300, "5 minutes"], [900, "15 minutes"], [1800, "30 minutes"], [3600, "1 hour"],
  [6 * 3600, "6 hours"], [86_400, "1 day"], [7 * 86_400, "7 days"],
];

export class BrokerAvailability extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, error: null, silence: 0, busy: false, outcome: null };
    this.load = this.load.bind(this);
  }

  componentDidMount() { this.load(); }

  async load() {
    try {
      const data = await get(`/api/brokers/${this.props.brokerId}/availability`);
      this.setState({ data, error: null, silence: data.broker.silence_alert_s || 0 });
    } catch (error) {
      this.setState({ error });
    }
  }

  async save() {
    const seconds = Number(this.state.silence) || null;
    this.setState({ busy: true, outcome: null });
    try {
      await post(`/api/brokers/${this.props.brokerId}/availability`, { silence_alert_s: seconds });
      this.setState({ busy: false, outcome: { ok: true, text: "Saved, and audited." } });
      await this.load();
    } catch (err) {
      this.setState({ busy: false, outcome: { ok: false, text: failureText(err) } });
    }
  }

  render(props, { data, error, silence, busy, outcome }) {
    if (error) return html`<${Failed} error=${error} retry=${this.load} what="this broker's availability" />`;
    if (!data) return html`<${Loading} label="Checking this broker" />`;
    const b = data.broker;
    const writable = can("config.write");
    const saved = b.silence_alert_s || 0;
    const choices = SILENCE.some(([s]) => s === saved) ? SILENCE : [...SILENCE, [saved, `${Math.round(saved / 60)} minutes`]];
    return html`<div class="set-stack avl avl-broker"><div class="set-cols">
      <${SetCard} id="avl-intake" title="This network"
          note="What a monitor outside cannot see: whether this network's traps are still arriving.">
        <${SetRow} label="How traps arrive" help=${(INTAKE[b.intake] || ["", ""])[1]}>
          <${Value}>${(INTAKE[b.intake] || [b.intake])[0]}${b.enabled ? "" : " · switched off"}<//>
        <//>
        <${SetRow} label="Last trap" help="The newest trap from any element of this broker.">
          ${b.last_trap ? html`<${Value}><span title=${timeTitle(b.last_trap)}>${relative(b.last_trap)}</span><//>`
            : html`<${Value}>Never<//>`}
        <//>
        ${b.intake === "proxy" ? html`<${SetRow} label="Its proxy"
            help="While its link is down the proxy keeps traps on its own disk and sends them, oldest first, when it is back.">
          <${Value} tone=${b.proxy_dropped ? "warn" : null}>${b.proxy_seen_at
            ? html`last batch <span
              title=${timeTitle(b.proxy_seen_at)}>${relative(b.proxy_seen_at)}</span> · ${count(b.proxy_backlog || 0)} held
              · ${count(b.proxy_dropped || 0)} dropped${b.proxy_version ? ` · v${b.proxy_version}` : ""}`
            : "not yet connected"}<//>
        <//>` : null}
        <${SetRow} label="Warn after silence" htmlFor=${writable ? "avl-silence" : null}
            help="A link, a firewall or a device's trap settings changed: warn when nothing arrives for this long.">
          ${writable ? html`<span class="avl-inline">
              <select id="avl-silence" value=${String(silence)}
                onChange=${(e) => this.setState({ silence: Number(e.currentTarget.value), outcome: null })}>
                ${choices.map(([s, words]) => html`<option key=${s} value=${String(s)}>${words}</option>`)}</select>
              <button type="button" class="primary" disabled=${busy || Number(silence) === saved}
                onClick=${() => this.save()}>${busy ? "Saving…" : "Save"}</button>
              ${outcome ? html`<span class=${outcome.ok ? "ok-note" : "err"} role="status">${outcome.text}</span>` : null}
            </span>`
            : html`<${Value}>${saved ? (SILENCE.find(([s]) => s === saved) || [0, `${saved} s`])[1] : "Off"}<//>`}
        <//>
      <//>
      <div class="set-col">
      <${SetCard} id="avl-own" title="This broker's checks">
        <${CheckList} checks=${data.checks} label="This broker's checks"
          empty="Nothing to warn of. Set Warn after silence to hear when this network's traps stop." />
      <//>
      <${SetCard} id="avl-shared" title="The appliance it depends on"
          note="Backups, failover and the outside monitor serve every broker alike.">
        <${CheckList} checks=${data.appliance} label="The appliance's checks" />
        <p class="avl-card-link"><a href="#/settings/availability"><${Icon} name="settings" /> Config → Availability</a></p>
      <//>
      </div>
    </div></div>`;
  }
}
