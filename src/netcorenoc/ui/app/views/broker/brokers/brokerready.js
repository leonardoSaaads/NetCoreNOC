/* A broker just added, or its proxy given a new token: what to do now, and whether it worked.
 *
 * A proxy broker shows one command with everything in it, under the path a trap will travel; the
 * screen asks the server every few seconds and the path turns green as the proxy calls in and the
 * first trap comes through (ADR #562). A broker with its own port shows the address to give its
 * devices, copied with one click. The token is on this screen and never again.
 */

import { html, Component } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { CopyButton } from "../../../widgets/copy.js";
import { trapTarget } from "../../../core/brokers.js";
import { ProxyInstall } from "./proxysetup.js";
import { ProxyPath } from "./proxypath.js";

const POLL_MS = 3000;

/** Where a broker takes its traps, at its own port or the appliance's: host:port, copied with one click. */
export function TrapAddress({ port: own }) {
  const { host, port, ask } = trapTarget(own);
  return html`<div class="brk-dest"><${Icon} name="router" /> <span>Send its devices' SNMP traps to</span>
    ${ask ? html`<span>UDP ${port} at the EXTERNAL-IP of</span> <code class="mono">${ask}</code>`
      : html`<code class="mono">${host}:${port}</code> <span class="muted">UDP</span>`}
    <${CopyButton} text=${ask || `${host}:${port}`} /></div>`;
}

export class BrokerReady extends Component {
  constructor(props) {
    super(props);
    this.before = props.broker.proxy_seen_at || null;
    this.state = { live: props.broker };
  }

  componentDidMount() {
    if (this.props.broker.token) this.timer = setInterval(() => this.look(), POLL_MS);
  }

  componentWillUnmount() { clearInterval(this.timer); }

  async look() {
    try { this.setState({ live: await get(`/api/brokers/${this.props.broker.id}`) }); }
    catch { /* the next look says */ }
  }

  render({ broker, onDone, title }, { live }) {
    const fresh = !live.proxy_seen_at || live.proxy_seen_at === this.before;
    return html`<section class="panel-block brk-ready" aria-labelledby="brk-ready-title">
      <h3 id="brk-ready-title"><${Icon} name="check" /> ${title || `${broker.name} is added`}</h3>
      ${broker.intake === "port" ? html`<${TrapAddress} port=${broker.udp_port} />` : null}
      ${broker.intake === "cidr" ? html`<p>Traps from its ranges on the standard port are its own from now on.</p>` : null}
      ${broker.token ? html`<${ProxyPath} broker=${live} fresh=${fresh} />
        <${ProxyInstall} token=${broker.token} />` : null}
      <div class="brk-nav"><button type="button" class=${broker.token && fresh ? "" : "primary"} onClick=${onDone}>Done</button></div>
    </section>`;
  }
}
