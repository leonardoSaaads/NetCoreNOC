/* A broker → Access: what it reads its own devices with, and whether its customer's NOC may read
 * through it (ADRs #612, #613).
 *
 * The NOC's Access is a customer's page and the vault's; this one is the broker's, and neither
 * shows the other. SNMP and gNMI only, to read. A secret is written here and never comes back: what
 * the table says of one is who signs in and how.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { count, plural, relative, timeTitle } from "../../../core/format.js";
import { can } from "../../../core/session.js";
import { Dialog } from "../../../widgets/dialog.js";
import { Icon } from "../../../widgets/icons.js";
import { InfoTip } from "../../../widgets/info.js";
import { Toggle } from "../../../widgets/toggle.js";
import { Empty, Failed, Loading } from "../../../widgets/widgets.js";
import { AccessForm, AccessMark, Confirmed } from "./brokeraccessform.js";

const at = (a) => (a.host.includes("/") ? a.host : `${a.host}:${a.port}`);

export class BrokerAccess extends Component {
  constructor(props) {
    super(props);
    // `doing`: the window that is open — an access added or changed, tested, removed, or the share.
    this.state = { data: null, error: null, busy: false, doing: null };
  }

  componentDidMount() { this.load(); }

  url(rest = "access") { return `/api/brokers/${this.props.brokerId}/${rest}`; }

  async load() {
    try { this.setState({ data: await get(this.url()), error: null }); }
    catch (error) { this.setState({ error }); }
  }

  /** Ending something needs no confirmation: it is done at once, by either side. */
  async now(rest, body) {
    this.setState({ busy: true, error: null });
    try { this.setState({ data: await post(this.url(rest), body), busy: false }); }
    catch (error) { this.setState({ error, busy: false }); }
  }

  close(data) { this.setState({ doing: null, ...(data ? { data } : {}) }); }

  toggle(a) {
    if (!a.enabled) { this.setState({ doing: { kind: "on", access: a } }); return; }
    this.now(`access/${a.id}`, bodyOf(a, false));
  }

  render(_props, { data, error, busy, doing }) {
    if (!data) return error ? html`<${Failed} error=${error} />` : html`<${Loading} label="Reading its access" />`;
    const may = can("config.write");
    return html`<div class="brk-access">
      <section class="panel-block" aria-labelledby="brk-access-h">
        <div class="part-head">
          <h3 id="brk-access-h">What it reads its devices with</h3>
          <${InfoTip} label="How this access is kept">This broker's own, to read and never to change a device. It is sealed
            here, apart from the NOC's credentials, and no page shows it again. What its devices may send it is under Traps.<//>
          ${may ? html`<button type="button" class="primary" onClick=${() => this.setState({ doing: { kind: "edit" } })}>
            <${Icon} name="plus" /> Add access</button>` : null}
        </div>
        ${data.accesses.length ? this.table(data.accesses, may, busy)
          : html`<${Empty} icon="key" title="No access yet"
              will="Add SNMP to read cables, ports, traffic and optical power, or gNMI for the collector." />`}
      </section>
      <${Share} share=${data.share} ready=${data.accesses.some((a) => a.enabled && a.kind !== "gnmi")} may=${may} busy=${busy}
        onToggle=${() => (data.share.offered ? this.now("share", { on: false }) : this.setState({ doing: { kind: "share" } }))} />
      ${error ? html`<p class="err" role="alert">${error.message || String(error)}</p>` : null}
      ${doing ? this.window(doing, data) : null}
    </div>`;
  }

  table(accesses, may, busy) {
    return html`<div class="table-scroll"><table class="data acc-table">
      <thead><tr><th scope="col">Access</th><th scope="col">Devices</th><th scope="col" class="num">Elements</th>
        <th scope="col">Signs in as</th><th scope="col">Last answer</th><th scope="col">Use</th>
        <th scope="col"><span class="visually-hidden">Actions</span></th></tr></thead>
      <tbody>${accesses.map((a) => html`<tr key=${a.id} class=${cx(!a.enabled && "row-muted")}>
        <td><span class="secret-name"><${AccessMark} kind=${a.kind} /><span><b>${a.name}</b>
          <span class="muted secret-kind">${a.kind === "gnmi" ? `gNMI · ${a.protocol_version}` : `SNMP${a.protocol_version}`}</span></span></span></td>
        <td class="mono">${at(a)}</td>
        <td class="num">${count(a.elements)}</td>
        <td>${a.about || (a.kind === "snmp_community"
          ? html`<span class="muted" title="SNMPv1 and v2c travel unencrypted">community, in clear text</span>` : "—")}</td>
        <td>${a.used_at ? html`<span title=${timeTitle(a.used_at)}>${relative(a.used_at)}</span>` : html`<span class="muted">never</span>`}</td>
        <td><${Toggle} on=${a.enabled} label=${a.enabled ? "On" : "Off"} disabled=${!may || busy}
          hint=${`Read with ${a.name}`} onToggle=${() => this.toggle(a)} /></td>
        <td class="acc-acts">${may ? html`${a.kind !== "gnmi" && a.enabled ? html`<button type="button" class="linkish"
              onClick=${() => this.setState({ doing: { kind: "test", access: a } })}>Test</button>` : null}
          <button type="button" class="linkish" onClick=${() => this.setState({ doing: { kind: "edit", access: a } })}>Change</button>
          <button type="button" class="linkish danger-link" aria-label=${`Remove ${a.name}`}
            onClick=${() => this.setState({ doing: { kind: "remove", access: a } })}>Remove</button>` : null}</td>
      </tr>`)}</tbody></table></div>`;
  }

  window({ kind, access: a }, data) {
    const close = (out) => this.close(out);
    if (kind === "edit") {
      return html`<${AccessForm} access=${a} forms=${data} onClose=${() => close()}
        onSave=${async (body) => close(await post(this.url(a ? `access/${a.id}` : "access"), body))} />`;
    }
    if (kind === "test") return html`<${Test} access=${a} url=${this.url(`access/${a.id}/test`)} onClose=${() => { close(); this.load(); }} />`;
    if (kind === "share") {
      return html`<${Confirmed} icon="users" title=${`Let ${data.share.customer}'s NOC read through it`} act="Allow"
        onClose=${() => close()} onConfirm=${async (stepup) => close(await post(this.url("share"), { on: true, stepup }))}>
        <p>Its routines and agents may read this broker's devices over SNMP, once a custodian there turns it on too.
          They never see the credential, and you can stop it at any time.</p><//>`;
    }
    const removing = kind === "remove";
    return html`<${Confirmed} icon="key" title=${removing ? `Remove “${a.name}”` : `Read with “${a.name}” again`}
      act=${removing ? "Remove" : "Switch on"} danger=${removing} onClose=${() => close()}
      onConfirm=${async (stepup) => close(await (removing ? post(this.url(`access/${a.id}/delete`), { stepup })
        : post(this.url(`access/${a.id}`), { ...bodyOf(a, true), stepup })))}>
      <p>${removing ? `${plural(a.elements, "element")} can no longer be read with it.` : `For ${at(a)}.`}</p><//>`;
  }
}

/** One access as the form would send it unchanged: its secret left where it is. */
const bodyOf = (a, enabled) => ({ name: a.name, kind: a.kind, host: a.host, port: a.port, version: a.protocol_version, enabled });

/** The broker and the customer's NOC, with what joins them: each side's switch, and who said yes. */
function Share({ share: s, ready, may, busy, onToggle }) {
  const said = !s.offered ? "Not allowed. The NOC uses only its own credentials."
    : s.on ? "In use. The NOC reads through this broker, and never sees its credentials."
      : `Allowed${s.offered_by ? ` by ${s.offered_by}` : ""}. A custodian of ${s.customer} has yet to turn it on.`;
  return html`<section class="panel-block acc-share" aria-label="Use by the NOC">
    <span class=${cx("acc-link", s.on && "on", s.offered && !s.on && "half")} aria-hidden="true">
      <${Icon} name="network" /><i></i><${Icon} name="headset" /></span>
    <div class="acc-share-text"><b>${`${s.customer}'s NOC may read through it`}</b><span class="muted">${said}</span></div>
    <${Toggle} on=${s.offered} label=${s.offered ? "Allowed" : "Off"} onToggle=${onToggle}
      disabled=${!may || busy || (!s.offered && !ready)}
      hint=${ready || s.offered ? "Let the NOC of this customer read these devices, without the credentials" : "Add an SNMP access first"} />
  </section>`;
}

/** Read the name of some of the devices an access is for: what a person does before trusting it. */
class Test extends Component {
  constructor(props) {
    super(props);
    this.state = { results: null, error: null };
  }

  async componentDidMount() {
    try { this.setState({ results: (await post(this.props.url, {})).results }); }
    catch (error) { this.setState({ error }); }
  }

  render({ access: a, onClose }, { results, error }) {
    return html`<${Dialog} icon="pulse" title=${`Test “${a.name}”`} sub=${at(a)} onClose=${onClose}
        acts=${html`<button type="button" onClick=${onClose}>Close</button>`}>
      ${error ? html`<p class="err" role="alert">${error.message}</p>` : results
        ? html`<ul class="acc-test">${results.map((r) => html`<li key=${r.ip}>
            <span class=${r.ok ? "ok-text" : "err"}><${Icon} name=${r.ok ? "check" : "cross"} /></span>
            <span><b class="mono">${r.ip}</b>${r.name ? ` ${r.name}` : ""}
              ${(r.ok ? r.about : r.error) ? html`<small class="muted">${r.ok ? r.about : r.error}</small>` : null}
              ${r.ok ? html`<span class="visually-hidden"> answered</span>` : null}</span></li>`)}</ul>`
        : html`<${Loading} label="Asking the devices" />`}
    <//>`;
  }
}
