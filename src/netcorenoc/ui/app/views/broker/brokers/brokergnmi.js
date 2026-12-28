/* A broker's gNMI (ADRs #607, #612): the steps that make gNMIc's telemetry the traps it reads.
 *
 * gNMIc runs beside the devices and speaks gNMI to them. It asks this broker which devices to
 * subscribe to and what to sign in with, by a token of its own, so neither is written on its host;
 * the file this appliance serves turns a port or a BGP session that changes into the trap the
 * device would have sent. The commands here carry this broker's values.
 */

import { html, Component } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { plural, relative, timeTitle } from "../../../core/format.js";
import { CopyButton } from "../../../widgets/copy.js";
import { Dialog } from "../../../widgets/dialog.js";
import { Icon } from "../../../widgets/icons.js";
import { Loading } from "../../../widgets/widgets.js";
import { partHref, trapTarget } from "../../../core/brokers.js";
import { Confirmed } from "./brokeraccessform.js";

const Command = ({ text }) => html`<div class="px-cmd-wrap"><pre class="mono brk-cmd px-cmd">${text}</pre>
  <${CopyButton} text=${text} /></div>`;

/** Where the collector sends its traps: the proxy of a broker that has one, else this appliance. */
function destination(broker) {
  if (broker.intake === "proxy") return { host: "PROXY-ADDRESS", port: 162 };
  const { host, ask } = trapTarget(broker.udp_port || 162);
  return { host: ask ? "BROKER-ADDRESS" : host, port: broker.udp_port || 162 };
}

export class GnmiSetup extends Component {
  constructor(props) {
    super(props);
    // `token` is the answer of the one time it is shown; `asking` while the person confirms.
    this.state = { data: null, token: null, asking: false, error: null };
  }

  async componentDidMount() {
    try { this.setState({ data: await get(`/api/brokers/${this.props.broker.id}/access`) }); }
    catch (error) { this.setState({ error }); }
  }

  async collector(body) {
    const { token, collector } = await post(`/api/brokers/${this.props.broker.id}/collector`, body);
    this.setState({ token, asking: false, error: null, data: { ...this.state.data, collector } });
  }

  render({ broker, onClose }, { data, token, asking, error }) {
    const known = data && data.collector;
    if (asking) {
      return html`<${Confirmed} icon="key" title="A token for the collector" sub=${broker.name} act="Create the token"
        onClose=${() => this.setState({ asking: false })} onConfirm=${(stepup) => this.collector({ on: true, stepup })}>
        <p>With it, gNMIc asks which devices to subscribe to and what to sign in with.${known ? " The one in use now stops." : ""}</p><//>`;
    }
    const origin = (globalThis.location && globalThis.location.origin) || "https://noc.example.com";
    const { host, port } = destination(broker);
    const mine = data ? data.accesses.filter((a) => a.kind === "gnmi" && a.enabled) : [];
    const devices = mine.reduce((n, a) => n + a.elements, 0);
    const access = partHref(broker.id, "access");
    return html`<${Dialog} wide=${true} icon="graph" title="gNMI, through gNMIc" sub=${broker.name} onClose=${onClose}>
      ${error ? html`<p class="err" role="alert">${error.message}</p>` : null}
      ${!data ? error ? null : html`<${Loading} label="Reading its access" />` : html`<ol class="gnmi-steps">
        <li class=${mine.length ? "done" : ""}><b>Its access</b>
          <span class="muted">${mine.length ? html`${mine.map((a) => a.host).join(", ")} · ${plural(devices, "element")}. <a href=${access}>Change</a>`
            : html`<a href=${access}>Add a gNMI access</a> to this broker: the user its devices take subscriptions from.`}</span></li>
        <li class=${known ? "done" : ""}><b>The collector's token</b>
          ${known ? html`<span class="muted">${known.seen_at ? html`Asked <span title=${timeTitle(known.seen_at)}>${relative(known.seen_at)}</span>
              ${` from ${known.seen_from}, for ${plural(known.targets, "device")}.`}` : "Not used yet."}</span>` : null}
          <span class="gnmi-acts"><button type="button" onClick=${() => this.setState({ asking: true })}><${Icon} name="key" />
            ${known ? "New token" : "Create the token"}</button>
            ${known ? html`<button type="button" class="linkish danger-link" onClick=${() => this.collector({ on: false })
              .catch((failed) => this.setState({ error: failed }))}>Stop it</button>` : null}</span></li>
        <li><b>Run gNMIc</b>
          <span class="muted">On a host that reaches the devices, with <a href="https://gnmic.openconfig.net/install/"
            target="_blank" rel="noopener noreferrer">gNMIc</a> installed.${token ? " The token is shown this once." : ""}${port === 162 ? null
              : html` Set <code>port: ${port}</code> in the file first.`}</span>
          <${Command} text=${`curl -fO ${origin}/proxy/gnmic.yaml`} />
          <${Command} text=${`NETCORENOC_URL=${origin} NETCORENOC_TOKEN=${token || "…"} NETCORENOC=${host} gnmic --config gnmic.yaml subscribe`} />
          ${origin.startsWith("http://") ? html`<span class="warn-text"><${Icon} name="warn" /> The devices' passwords are only given over
            https://, or to this same host.</span>` : null}</li>
        <li><b>Trust that host</b>
          <span class="muted">Add its address under Trap forwarders in <a href=${partHref(1, "snmp")}>the Default broker's Traps</a>, which
            holds for every broker: each alarm is then the device's and not the collector's.</span></li>
      </ol>`}
      <p class="muted">Ports that go down and BGP sessions that are lost. They open the same alarms as the devices' own traps.</p>
    <//>`;
  }
}
