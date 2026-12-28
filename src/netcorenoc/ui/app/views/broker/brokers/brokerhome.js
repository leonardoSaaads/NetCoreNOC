/* One broker's page: what it is, whether its traps arrive, and an admin's changes (ADR #494).
 *
 * The record page, as Zabbix shows a proxy: how its traps reach this server and whether they are
 * reaching it now (its port listening, or its proxy's last batch), what it holds, and the way into
 * its five screens. An admin changes its name, customer, port or ranges here; switching it off,
 * a proxy's new token and removing it are `brokeradmin.js` (ADR #511). When one of its elements is
 * the container's own gateway, its senders were rewritten on the way in, and the page says so (#531).
 */

import { html, Component } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { Loader } from "../../../widgets/widgets.js";
import { Icon } from "../../../widgets/icons.js";
import { InfoTip } from "../../../widgets/info.js";
import { can } from "../../../core/session.js";
import { count, relative, timeTitle } from "../../../core/format.js";
import { INTAKE, brokerIcon, partHref, partsFor, refreshBrokers } from "../../../core/brokers.js";
import { BrokerReady, TrapAddress } from "./brokerready.js";
import { BrokerAdmin } from "./brokeradmin.js";
import { BrokerSignals } from "./brokersignals.js";
import { ProxyHealth, ProxyInstall } from "./proxysetup.js";

const STATUS = {
  listening: ["ok", "Listening"],
  ready: ["ok", "Ready"],
  receiving: ["ok", "Receiving"],
  waiting: ["warn", "Waiting for its proxy"],
  silent: ["warn", "Proxy silent"],
  off: ["muted", "Switched off"],
  "not-listening": ["warn", "No broker ports here"],
};

/** Whether its traps are arriving, as a dot and its words (never the colour alone). */
export function BrokerStatus({ status }) {
  const [tone, label] = STATUS[status] || ["bad", String(status || "").replace(/^error: /, "Port error: ")];
  return html`<span class=${`brk-status st-${tone}`}><span class="agent-dot" aria-hidden="true"></span>${label}</span>`;
}

export class BrokerHome extends Loader {
  constructor(props) {
    super(props);
    this.what = "this broker";
    this.missing = { icon: "network", list: "All brokers", onBack: () => props.navigate("#/brokers") };
    this.loadingLabel = "Reading the broker";
    this.state = { ...this.state, editing: false, busy: null, error: null, issued: null };
  }

  async load() { return get(`/api/brokers/${this.props.id}`); }

  routeKey(props) { return `broker-${props.id}`; }

  async act(what, call) {
    this.setState({ busy: what, error: null });
    try {
      await call();
      this.setState({ busy: null, editing: false });
      refreshBrokers();
      this.reload();
    } catch (error) {
      this.setState({ busy: null, error });
    }
  }

  /** After a confirmed act (ADR #511): a new token is shown once; a removed broker is gone. */
  done(act, out) {
    refreshBrokers();
    if (act === "remove") { this.props.navigate("#/brokers"); return; }
    this.setState({ issued: out });
    this.reload();
  }

  change(b, patch) {
    const body = {
      name: b.name, organization_id: b.organization_id, description: b.description || "",
      udp_port: b.udp_port, networks: b.networks || [], enabled: b.enabled, ...patch,
    };
    return this.act("save", () => post(`/api/brokers/${b.id}`, body));
  }

  view(b) {
    const { editing, busy, error, issued } = this.state;
    const admin = can("brokers.write");
    if (issued) {
      return html`<${BrokerReady} broker=${{ ...b, token: issued.token }} title="A new token for its proxy — run this on its host"
        onDone=${() => this.setState({ issued: null })} />`;
    }
    return html`<div class="brk-home">
      <section class="panel-block brk-card">
        <header class="brk-card-head">
          <span class="record-icon"><${Icon} name=${brokerIcon(b)} /></span>
          <div><p class="brk-card-line"><${BrokerStatus} status=${b.status} />
            ${b.is_default ? html`<span class="badge">default</span>` : null}</p>
            <p class="muted">${b.description || INTAKE[b.intake][1]}</p></div>
          ${admin && !editing ? html`<button type="button" onClick=${() => this.setState({ editing: true })}>
            <${Icon} name="settings" /> Change</button>` : null}
        </header>
        ${editing ? html`<${BrokerEdit} broker=${b} busy=${busy === "save"}
          onSave=${(patch) => this.change(b, patch)} onCancel=${() => this.setState({ editing: false })} />`
          : html`<dl class="brk-facts">
            ${fact("signal", "Last trap", b.last_trap ? html`<span title=${timeTitle(b.last_trap)}>${relative(b.last_trap)}</span>` : "none yet")}
            ${b.live != null ? fact("situations", "Live situations", html`<a href=${`#/situations?broker=${b.id}`}>${count(b.live)}</a>`) : null}
            ${fact("router", "Elements", html`<a href=${partHref(b.id, "entities")}>${count(b.elements ?? 0)}</a>`)}
            ${fact("building", "Customer", html`<a href=${`#/customers/${b.organization_id}`}>${b.customer}</a>`)}
            ${(b.networks || []).length ? fact("network", "Ranges", html`<span class="mono">${b.networks.join(", ")}</span>`) : null}
          </dl>`}
        ${b.intake === "port" && !admin ? html`<${TrapAddress} port=${b.udp_port} />` : null}
        ${b.source_rewritten ? html`<${SharedAddress} address=${b.source_rewritten} customer=${b.organization_id} />` : null}
        ${error ? html`<p class="err" role="alert">${error.message || String(error)}</p>` : null}
      </section>
      ${b.intake === "proxy" ? html`<section class="panel-block px-panel" aria-labelledby="px-h">
        <h3 id="px-h"><${Icon} name="globe" /> Its proxy</h3>
        <${ProxyHealth} broker=${b} />
        ${admin ? html`<details class="px-details" open=${!b.proxy_seen_at}>
          <summary><${Icon} name="download" /> Install or update the proxy</summary>
          <${ProxyInstall} /></details>` : null}
      </section>` : null}
      ${admin ? html`<${BrokerSignals} broker=${b} />` : null}
      <nav class="brk-tiles" aria-label=${`${b.name}'s screens`}>
        ${partsFor().map(([part, label, icon]) => html`<a key=${part} class="brk-tile" href=${partHref(b.id, part)}>
          <span class="brk-tile-icon"><${Icon} name=${icon} /></span><b>${label}</b></a>`)}
      </nav>
      ${admin && !b.is_default ? html`<${BrokerAdmin} broker=${b} busy=${busy}
        onSwitch=${() => this.change(b, { enabled: !b.enabled })}
        onDone=${(act, out) => this.done(act, out)} />` : null}
    </div>`;
  }
}

/** Devices Docker shows under one address (ADR #531), as a picture of what happens and the way out. */
function SharedAddress({ address, customer }) {
  return html`<div class="brk-shared" role="status">
    <span class="brk-shared-flow" aria-hidden="true"><${Icon} name="router" /><${Icon} name="router" /><${Icon} name="router" />
      <i></i><code class="mono">${address}</code></span>
    <span class="brk-shared-text"><b>Devices sharing one address</b>
      <${InfoTip} label="Why">Docker replaces the source of every trap sent from its own machine by <span class="mono">${address}</span>,
        so those devices are one element. Traps from other machines keep their address, and so do traps a proxy forwards.<//></span>
    ${can("brokers.write") ? html`<a class="btn-link" href=${`#/brokers?add=proxy&customer=${customer}`}>Add a proxy</a>` : null}
  </div>`;
}

/** One fact of a broker: its mark, its value, and what it is. */
const fact = (icon, label, value) => html`<div class="brk-fact"><span class="brk-tile-icon"><${Icon} name=${icon} /></span>
  <dt>${label}</dt><dd>${value}</dd></div>`;

class BrokerEdit extends Component {
  constructor(props) {
    super(props);
    const b = props.broker;
    this.state = { name: b.name, customer: b.organization_id, description: b.description || "",
      port: b.udp_port ? String(b.udp_port) : "", networks: (b.networks || []).join(", "), customers: [] };
  }

  async componentDidMount() {
    try { this.setState({ customers: (await get("/api/organizations")).organizations || [] }); }
    catch { /* the customer stays as it is */ }
  }

  submit(e) {
    e.preventDefault();
    const b = this.props.broker;
    const s = this.state;
    this.props.onSave({
      name: s.name.trim(), organization_id: Number(s.customer), description: s.description.trim(),
      udp_port: b.intake === "port" ? Number(s.port) : null,
      networks: b.intake === "proxy" || b.is_default ? [] : s.networks.split(/[\s,]+/).filter(Boolean),
    });
  }

  /* ADR #507: three groups an owner reads top to bottom — what the broker is called, which NOC
   * customer it belongs to (exactly one), and how its traps arrive — each field with its label above
   * it and one line saying what it does; the buttons under the last group, right-aligned. */
  render({ broker: b, busy, onCancel }, s) {
    const id = (f) => `brk-${b.id}-${f}`;
    return html`<form class="brk-form" onSubmit=${(e) => this.submit(e)}>
      <fieldset class="brk-group">
        <legend>Broker</legend>
        <div class="brk-fields">
          <div class="pe-field brk-wide brk-name"><label for=${id("name")}>Name</label>
            <input id=${id("name")} type="text" value=${s.name} maxlength="80" required
              onInput=${(e) => this.setState({ name: e.target.value })} />
</div>
          <div class="pe-field brk-wide"><label for=${id("desc")}>Description</label>
            <textarea id=${id("desc")} rows="2" maxlength="2000" value=${s.description}
              onInput=${(e) => this.setState({ description: e.target.value })}></textarea></div>
        </div>
      </fieldset>
      <fieldset class="brk-group">
        <legend>NOC customer</legend>
        <div class="brk-fields">
          <div class="pe-field"><label for=${id("cust")}>Customer</label>
            <select id=${id("cust")} onChange=${(e) => this.setState({ customer: Number(e.target.value) })}>
              ${s.customers.map((c) => html`<option key=${c.id} value=${c.id} selected=${c.id === s.customer}
                >${c.name}${c.is_default ? " (default)" : ""}</option>`)}
            </select>
            <small class="muted">Its situations become this customer's cases.</small></div>
        </div>
      </fieldset>
      <fieldset class="brk-group">
        <legend>How its traps arrive</legend>
        <p class="brk-arrive"><b>${INTAKE[b.intake][0]}</b> <span class="muted">— ${INTAKE[b.intake][1].replace(/\.+$/, "")}.
          This is fixed: a network that moves to a proxy is a new broker.</span></p>
        ${b.intake === "port" ? html`<div class="pe-field brk-narrow"><label for=${id("port")}>UDP port</label>
          <input id=${id("port")} type="number" min="1024" max="65535" value=${s.port}
            onInput=${(e) => this.setState({ port: e.target.value })} /></div>` : null}
        ${b.intake !== "proxy" && !b.is_default ? html`<div class="pe-field"><label for=${id("nets")}>Ranges (CIDR)</label>
          <textarea id=${id("nets")} class="mono" rows="2" value=${s.networks}
            onInput=${(e) => this.setState({ networks: e.target.value })}></textarea>
          <small class="muted">Comma or space separated, such as 10.20.0.0/16, 192.0.2.0/24.</small></div>` : null}
        ${b.is_default ? html`<p class="muted brk-arrive">Every trap no other broker claims.</p>` : null}
      </fieldset>
      <div class="brk-nav">
        <button type="button" onClick=${onCancel}>Cancel</button>
        <button type="submit" class="primary" disabled=${busy || !s.name.trim()}>${busy ? "Saving…" : "Save changes"}</button>
      </div>
    </form>`;
  }
}
