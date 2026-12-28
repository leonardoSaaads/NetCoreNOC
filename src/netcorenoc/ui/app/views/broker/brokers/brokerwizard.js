/* Adding a broker, on one screen: how its traps arrive, its name, *Add* (ADRs #494, #564).
 *
 * Like adding a proxy in Zabbix, the first question is how the traps reach this server, because
 * it decides everything after it and cannot change later (a network that moves from its own port
 * to a remote proxy is a new broker: its elements' identity is (broker, address)):
 *
 *   * **Own port + ranges** (the default) — its own UDP port on this server; repeated addresses
 *     across brokers are fine there. Its ranges also claim sources on the standard port.
 *   * **Remote proxy** — a NetCoreNOC proxy in its network forwards over HTTPS with a token,
 *     issued when the broker is added, inside the command that installs it (`brokerready.js`).
 *   * **Ranges only** — the standard port, by source range. Addresses may not repeat.
 *
 * It was three steps, the last a table of what had just been typed; everything but the first answer
 * can be changed afterwards on the broker's own page, so there is nothing to review.
 *
 * Every check is the server's (a port, a name or a range another broker holds); this form says
 * what the server answered beside the button.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { Fold } from "../../../widgets/fold.js";
import { INTAKE, brokerList, standardPort } from "../../../core/brokers.js";
import { BrokerReady } from "./brokerready.js";

const MODES = [
  ["port", "network", "Yes"],
  ["proxy", "globe", "Yes"],
  ["cidr", "router", "No"],
];

/** The next port no broker holds, from 1162 up: what an operator would type anyway. */
function nextPort() {
  const taken = new Set([standardPort(), ...(brokerList() || []).map((b) => b.udp_port).filter(Boolean)]);
  let port = 1162;
  while (taken.has(port)) port += 1;
  return port;
}

function ranges(text) {
  return String(text || "").split(/[\s,]+/).map((r) => r.trim()).filter(Boolean);
}

export class BrokerWizard extends Component {
  constructor(props) {
    super(props);
    this.state = { intake: INTAKE[props.intake] ? props.intake : "port", name: "", customer: null, customers: [],
      description: "", port: String(nextPort()), networks: "", busy: false, error: null, made: null };
  }

  async componentDidMount() {
    try {
      const orgs = await get("/api/organizations");
      this.setState({ customers: orgs.organizations || [], customer: this.props.customer || orgs.default_organization_id });
    } catch (error) {
      this.setState({ error });
    }
  }

  /** What still stops it, in words — a disabled button says nothing by itself. */
  missing() {
    const s = this.state;
    if (!s.name.trim()) return "Give it a name.";
    if (!s.customer) return "Choose its customer.";
    if (s.intake === "port" && !(Number(s.port) >= 1024 && Number(s.port) <= 65535)) {
      return "Its own UDP port: 1024 to 65535 (below 1024 needs privileges; 162 is the standard port's).";
    }
    if (s.intake === "cidr" && !ranges(s.networks).length) return "At least one range, such as 10.20.0.0/16.";
    return "";
  }

  body() {
    const s = this.state;
    return {
      name: s.name.trim(),
      organization_id: Number(s.customer),
      description: s.description.trim(),
      intake: s.intake,
      udp_port: s.intake === "port" ? Number(s.port) : null,
      networks: s.intake === "proxy" ? [] : ranges(s.networks),
    };
  }

  async create() {
    this.setState({ busy: true, error: null });
    try {
      const made = await post("/api/brokers", this.body());
      this.setState({ busy: false, made });
      if (this.props.onCreated) this.props.onCreated(made);
    } catch (error) {
      this.setState({ busy: false, error });
    }
  }

  render({ onCancel }, s) {
    if (s.made) return html`<${BrokerReady} broker=${s.made} onDone=${onCancel} />`;
    const missing = this.missing();
    return html`<section class="panel-block brk-wizard" aria-labelledby="brk-wizard-title">
      <header class="brk-wizard-head">
        <h3 id="brk-wizard-title">Add a broker</h3>
        <button type="button" class="btn-ghost" onClick=${onCancel}>Cancel</button>
      </header>
      ${this.mode()}
      ${this.network()}
      ${s.error ? html`<p class="err" role="alert">${s.error.message || String(s.error)}</p>` : null}
      <div class="brk-nav">
        ${missing && s.name.trim() ? html`<span class="hint brk-missing" role="status">${missing}</span>` : null}
        <button type="button" class="primary" disabled=${s.busy || Boolean(missing)}
          onClick=${() => this.create()}>${s.busy ? "Adding…" : "Add the broker"}</button>
      </div>
    </section>`;
  }

  mode() {
    return html`<div class="brk-modes" role="radiogroup" aria-label="How its traps arrive">
      ${MODES.map(([key, icon, repeat]) => {
        const [title, line] = INTAKE[key];
        const on = this.state.intake === key;
        return html`<button type="button" key=${key} role="radio" aria-checked=${on}
          class=${cx("brk-mode", on && "on")} onClick=${() => this.setState({ intake: key })}>
          <span class="brk-mode-icon"><${Icon} name=${icon} /></span>
          <b>${title}${key === "port" ? html` <span class="badge">default</span>` : null}</b>
          <span class="muted">${line}</span>
          <span class="brk-mode-fact">Repeated IPs across brokers: <b>${repeat}</b></span>
        </button>`;
      })}
    </div>`;
  }

  network() {
    const s = this.state;
    return html`<div class="grid-form brk-form">
      <label>Name <input type="text" value=${s.name} maxlength="80" placeholder="Acme North-East"
        onInput=${(e) => this.setState({ name: e.target.value })} /></label>
      <label>Customer <select onChange=${(e) => this.setState({ customer: Number(e.target.value) })}>
        ${s.customers.map((c) => html`<option key=${c.id} value=${c.id}
          selected=${c.id === s.customer}>${c.name}</option>`)}</select></label>
      ${s.intake === "port" ? html`<label>UDP port on this server
        <input type="number" min="1024" max="65535" value=${s.port}
          onInput=${(e) => this.setState({ port: e.target.value })} /></label>` : null}
      ${s.intake === "cidr" ? html`<label class="brk-wide">Ranges (CIDR) ${this.ranges()}</label>` : null}
    </div>
    <${Fold} icon="more" title="More" value=${s.intake === "port" ? "ranges on the standard port, description" : "description"}>
      ${s.intake === "port" ? html`<label class="brk-more">Ranges on the standard port ${this.ranges()}</label>` : null}
      <label class="brk-more">Description <input type="text" value=${s.description} maxlength="2000"
        onInput=${(e) => this.setState({ description: e.target.value })} /></label>
    <//>`;
  }

  ranges() {
    return html`<textarea rows="2" placeholder="10.20.0.0/16, 172.16.8.0/22" value=${this.state.networks}
      onInput=${(e) => this.setState({ networks: e.target.value })}></textarea>`;
  }
}
