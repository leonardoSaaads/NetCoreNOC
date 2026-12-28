/* One access of a broker's, written or changed, in the console's one window (ADR #612): what it
 * speaks, which devices it is for, what it signs in with, and the person confirming it is them.
 *
 * What it speaks is chosen as cards; the fields are that kind's alone. A secret that is kept is
 * said to be kept, never shown: leaving its fields empty keeps it, except when the address changes.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { PasswordInput } from "../../../signin/password.js";
import { StepUpFields, enrolment, stepupBody } from "../../../signin/stepup.js";
import { Dialog } from "../../../widgets/dialog.js";
import { Icon } from "../../../widgets/icons.js";

const KINDS = {
  snmp_community: ["signal", "One community word, sent in clear text. For devices that speak nothing newer."],
  snmp_v3: ["shield", "A user, proven and encrypted. Prefer it wherever the device can."],
  gnmi: ["graph", "Streaming telemetry over TLS, read by the gNMIc collector."],
};
/** As the traps' own page says of them (`snmpconf.WEAK`). */
const WEAK = new Set(["MD5", "DES"]);

export const AccessMark = ({ kind, size = 28 }) => html`<span aria-hidden="true"
  class=${cx("kind-tile", kind === "gnmi" ? "kind-api" : "kind-snmp")}
  style=${`width:${size}px;height:${size}px;font-size:${Math.round(size * 0.58)}px`}><${Icon} name=${KINDS[kind][0]} /></span>`;

/** A window that ends in the person confirming who they are; `onConfirm` may throw. */
export class Confirmed extends Component {
  constructor(props) {
    super(props);
    this.state = { busy: false, error: null, attempt: 0 };
  }

  async submit() {
    this.setState({ busy: true, error: null });
    try { await this.props.onConfirm(stepupBody(this.given || { username: "", password: "", otp: "" })); }
    catch (error) {
      this.given = null;
      this.setState({ busy: false, error, attempt: this.state.attempt + 1 });
    }
  }

  render({ icon, title, sub, act, danger, wide, disabled, onClose, children }, { busy, error, attempt }) {
    return html`<${Dialog} icon=${icon} title=${title} sub=${sub} wide=${wide} onClose=${onClose} onSubmit=${() => this.submit()}
        acts=${html`<button type="button" onClick=${onClose}>Cancel</button>
          <button type="submit" class=${danger ? "danger" : "primary"} disabled=${busy || disabled}>${busy ? "Saving…" : act}</button>`}>
      ${children}
      <fieldset class="acc-part"><legend>Confirm it is you</legend>
        <${StepUpFields} key=${attempt} secondFactor=${enrolment()} onChange=${(v) => { this.given = v; }} /></fieldset>
      ${error ? html`<p class="err" role="alert">${error.message}</p>` : null}
    <//>`;
  }
}

export class AccessForm extends Component {
  constructor(props) {
    super(props);
    const a = props.access;
    this.state = { kind: a ? a.kind : "snmp_v3", name: a ? a.name : "", host: a ? a.host : "",
      port: a ? String(a.port) : "", version: a ? a.protocol_version : "", replace: !a,
      fields: { auth_protocol: "SHA-256", priv_protocol: "AES-128" } };
  }

  /** Moved to another address, a kept secret would go to a device it was not written for. */
  moved() {
    const a = this.props.access;
    return Boolean(a) && (this.state.host.trim() !== a.host || Number(this.state.port || a.port) !== a.port);
  }

  save(stepup) {
    const { access: a, onSave } = this.props;
    const s = this.state;
    const names = s.kind === "snmp_community" ? ["community"] : s.kind === "gnmi" ? ["username", "password"]
      : ["username", "auth_protocol", "auth_key", "priv_protocol", "priv_key"];
    const fields = Object.fromEntries(names.map((n) => [n, s.fields[n] || ""]));
    if (s.kind === "snmp_v3" && s.fields.auth_protocol === "none") fields.priv_protocol = "none";
    return onSave({ name: s.name, kind: s.kind, host: s.host.trim(), port: s.port ? Number(s.port) : null, version: s.version,
      enabled: a ? a.enabled : true, fields: s.replace || this.moved() ? fields : null, stepup });
  }

  set(name, value) { this.setState({ fields: { ...this.state.fields, [name]: value } }); }

  render({ access: a, forms, onClose }, s) {
    const kind = forms.kinds.find((k) => k.id === s.kind);
    const writing = s.replace || this.moved();
    return html`<${Confirmed} wide=${true} icon="key" title=${a ? `Change “${a.name}”` : "Add access"} act=${a ? "Save" : "Add"}
        onClose=${onClose} onConfirm=${(stepup) => this.save(stepup)}>
      ${a ? null : html`<div class="kind-grid acc-kinds" role="radiogroup" aria-label="What it speaks">${forms.kinds.map((k) =>
        html`<button type="button" role="radio" key=${k.id} aria-checked=${s.kind === k.id ? "true" : "false"}
            class=${cx("kind-card", s.kind === k.id && "on")} onClick=${() => this.setState({ kind: k.id, version: "", port: "" })}>
          <${AccessMark} kind=${k.id} size=${36} />
          <span class="kind-card-text"><b>${k.label}</b><span class="muted">${KINDS[k.id][1]}</span></span></button>`)}</div>`}
      <fieldset class="acc-part"><legend>Its devices</legend><div class="pe-fields">
        <div class="pe-field"><label for="acc-host">Address or network</label>
          <input id="acc-host" class="mono" required maxlength="64" spellcheck=${false} value=${s.host} placeholder="10.20.0.0/24"
            onInput=${(e) => this.setState({ host: e.currentTarget.value })} />
          <small class="hint">The narrowest that holds a device is the one used for it.</small></div>
        <div class="pe-field acc-port"><label for="acc-port">Port</label>
          <input id="acc-port" inputmode="numeric" maxlength="5" value=${s.port} placeholder=${String(kind.port)}
            onInput=${(e) => this.setState({ port: e.currentTarget.value.replace(/\D/g, "") })} /></div>
        ${kind.versions.length > 1 ? html`<div class="pe-field"><label for="acc-version">${s.kind === "gnmi" ? "Encryption" : "Version"}</label>
          <select id="acc-version" value=${s.version || kind.versions[0]} onChange=${(e) => this.setState({ version: e.currentTarget.value })}>
            ${kind.versions.map((v) => html`<option key=${v} value=${v} selected=${v === (s.version || kind.versions[0])}>${v}</option>`)}</select></div>` : null}
        <div class="pe-field"><label for="acc-name">Name (optional)</label>
          <input id="acc-name" maxlength="80" value=${s.name} placeholder=${kind.label}
            onInput=${(e) => this.setState({ name: e.currentTarget.value })} /></div>
      </div></fieldset>
      <fieldset class="acc-part"><legend>Signs in with</legend>
        ${writing ? this.credential(forms)
          : html`<p class="acc-kept"><${Icon} name="lock" /> ${a.about ? `${a.about} — kept` : "Kept"} as it is.${" "}
              <button type="button" class="linkish" onClick=${() => this.setState({ replace: true })}>Write a new one</button></p>`}
      </fieldset><//>`;
  }

  credential(forms) {
    const { kind, fields: f } = this.state;
    const text = (name, label) => html`<div class="pe-field"><label for=${`acc-${name}`}>${label}</label>
      <input id=${`acc-${name}`} required maxlength="128" autocomplete="off" autocapitalize="none" spellcheck=${false}
        value=${f[name] || ""} onInput=${(e) => this.set(name, e.currentTarget.value)} /></div>`;
    const secret = (name, label) => html`<${PasswordInput} id=${`acc-${name}`} label=${label} value=${f[name] || ""}
      autocomplete="new-password" onInput=${(v) => this.set(name, v)} />`;
    const pick = (name, label, options, off) => html`<div class="pe-field"><label for=${`acc-${name}`}>${label}</label>
      <select id=${`acc-${name}`} value=${off ? "none" : f[name]} disabled=${off} onChange=${(e) => this.set(name, e.currentTarget.value)}>
        ${options.map((o) => html`<option key=${o} value=${o} selected=${o === (off ? "none" : f[name])}>${
          o === "none" ? "None" : `${o}${WEAK.has(o) ? " (weak)" : ""}`}</option>`)}</select></div>`;
    if (kind === "snmp_community") return html`<div class="pe-fields">${secret("community", "Community")}</div>`;
    if (kind === "gnmi") return html`<div class="pe-fields">${text("username", "User")}${secret("password", "Password")}</div>`;
    const open = f.auth_protocol === "none";
    return html`<div class="acc-v3">
      ${text("username", "User")}
      ${pick("auth_protocol", "Authentication", forms.auth)}
      ${open ? null : secret("auth_key", "Authentication password")}
      ${open ? null : pick("priv_protocol", "Encryption", forms.priv)}
      ${open || f.priv_protocol === "none" ? null : secret("priv_key", "Encryption password")}
    </div>
    <p class="hint">${open ? "Anyone who knows the user name can read as it, unencrypted."
      : f.priv_protocol === "none" ? "Proven, but anyone on the way can read the answers."
        : `Each password has at least ${forms.min_passphrase} characters.`}</p>`;
  }
}
