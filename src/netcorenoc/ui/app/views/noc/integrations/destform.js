/* A destination, new or changed (ADR #582): where it writes, and what it hears.
 *
 * Two parts and one button. The first is drawn from the catalogue the server sends — the fields of
 * the kind, where each value is copied from, which the other side can list — so a new adapter needs
 * nothing here. The second starts on what most teams want of that kind. Beside it, the notice as it
 * will arrive, which answers better than a sentence what "Names" hides.
 *
 * **What cannot be reached is not saved.** The button sends a test message first whenever the
 * address or the token is new, and the other side's refusal is shown beside what to correct.
 * A stored secret is never shown: its field is empty, and left empty it stays as it is.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { post, failureText } from "../../../core/api.js";
import { PasswordInput } from "../../../signin/password.js";
import { CopyButton } from "../../../widgets/copy.js";
import { Icon } from "../../../widgets/icons.js";
import { DestMark, FROM, sentence } from "./destui.js";

const API = "/api/noc/integrations";
/** More customers than this get a filter. */
const MANY = 12;
/** While the bot is in no chat: how often to look again by itself, and for how long. */
const LOOK_EVERY_MS = 3000;
const LOOKS = 40;

let forms = 0;

/** A signing secret made here: 32 random bytes, as Standard Webhooks writes one. */
function newSecret() {
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(32));
  return `whsec_${globalThis.btoa(String.fromCharCode(...bytes))}`;
}

/** The kind's name, or with a number when one is already called that. */
function freeName(label, taken) {
  const used = new Set(taken.map((n) => n.toLowerCase()));
  if (!used.has(label.toLowerCase())) return label;
  for (let n = 2; ; n += 1) if (!used.has(`${label} ${n}`.toLowerCase())) return `${label} ${n}`;
}

/** The notice as it arrives there, with or without names. */
export function NoticePreview({ kind, names, priority }) {
  const word = priority === "critical" ? "critical" : "major";
  return html`<aside class="itg-preview" aria-label="Example of a notice">
    <h4>How it arrives</h4>
    <div class=${`itg-bubble itg-bubble-${word}`}>
      <b>${names ? "Case #128: Fibre cut core-1 → core-2" : "Case #128"}</b>
      <span>New ${word} case</span>
      <span class="muted">${names ? "Acme Telecom · NOC queue" : "NOC queue"}</span>
    </div>
    <p class="muted">${kind.updates ? "One message for each case, kept up to date." : "One request for each notice."}</p>
  </aside>`;
}

export class DestForm extends Component {
  constructor(props) {
    super(props);
    const { kind, row, names } = props;
    const served = new Set(props.customers.map((c) => c.id));  // one that ended since is let go
    forms += 1;
    this.id = `itg-${forms}`;
    const plain = kind.fields.filter((f) => !f.secret);
    this.state = {
      name: row ? row.name : freeName(kind.label, names),
      config: Object.fromEntries(plain.map((f) => [f.name,
        row ? row.config[f.name] || "" : f.choices.length ? f.choices[0].value : ""])),
      secrets: Object.fromEntries(kind.fields.filter((f) => f.generated && !row).map((f) => [f.name, newSecret()])),
      events: row ? row.events : kind.events, min_priority: row ? row.min_priority : kind.min_priority,
      customers: row && row.customers ? row.customers.filter((id) => served.has(id)) : null, names: row ? row.names : true,
      find: "", places: null, looking: false, busy: false, error: null,
    };
  }

  componentWillUnmount() { clearTimeout(this.timer); this.gone = true; }

  setPart(part, name, value) {
    this.setState({ [part]: { ...this.state[part], [name]: value }, error: null });
  }

  /** Only the secrets somebody typed: an empty field keeps the stored one. */
  typed() { return Object.fromEntries(Object.entries(this.state.secrets).filter(([, v]) => v)); }

  /** Whether saving has to try the connection first. */
  connects() {
    const { row } = this.props;
    return !row || Object.keys(this.typed()).length > 0
      || Object.entries(this.state.config).some(([k, v]) => v !== (row.config[k] || ""));
  }

  /** Whether the server can list the places: every secret is typed, or a stored one stays. */
  canFind() {
    const secret = this.props.kind.fields.filter((f) => f.secret);
    return Boolean(this.props.row) || secret.every((f) => this.state.secrets[f.name]);
  }

  async find(field, looks = LOOKS) {
    clearTimeout(this.timer);
    const { kind, row } = this.props;
    const typed = this.typed();
    const secrets = Object.keys(typed).length ? typed : null;
    this.setState({ looking: true, error: null });
    try {
      const places = await post(`${API}/find`, { kind: kind.id, secrets, integration_id: row ? row.id : null });
      if (this.gone) return;
      const [only, other] = places.found;
      if (only && !other && !this.state.config[field]) this.setPart("config", field, only.value);
      const again = !only && looks > 1;
      this.setState({ places, looking: again });
      if (again) this.timer = setTimeout(() => this.find(field, looks - 1), LOOK_EVERY_MS);
    } catch (error) {
      if (!this.gone) this.setState({ looking: false, error: failureText(error) });
    }
  }

  async submit(event) {
    event.preventDefault();
    const { kind, row, onSaved } = this.props;
    const { name, config, events, min_priority: from, customers, names } = this.state;
    const heard = { name: name.trim(), config, events, min_priority: from, customers, names };
    const secrets = this.typed();
    const tried = this.connects();
    this.setState({ busy: true, error: null });
    try {
      const saved = row
        ? await post(`${API}/${row.id}`, { ...heard, version: row.version, secrets: Object.keys(secrets).length ? secrets : null })
        : await post(API, { ...heard, kind: kind.id, secrets });
      onSaved(saved, tried);
    } catch (error) {
      if (!this.gone) this.setState({ busy: false, error: failureText(error) });
    }
  }

  /* -- where ---------------------------------------------------------------------------------- */

  help(f) {
    if (this.props.row && f.secret) {
      return html`<small id=${`${this.id}-${f.name}-help`} class="muted">${f.generated ? "" : "Saved. Type another to replace it."}</small>`;
    }
    if (!f.help && !f.link) return null;
    return html`<small id=${`${this.id}-${f.name}-help`} class="muted">${f.help}
      ${f.link ? html` <a href=${f.link.url} target="_blank" rel="noopener noreferrer">${f.link.label} <${Icon} name="external" /></a>` : null}</small>`;
  }

  control(f) {
    const { row } = this.props;
    const id = `${this.id}-${f.name}`;
    const part = f.secret ? "secrets" : "config";
    const value = this.state[part][f.name] || "";
    const set = (v) => this.setPart(part, f.name, v);
    if (f.generated) {
      return value ? html`<div class="itg-made"><code id=${id}>${value}</code><${CopyButton} text=${value} what=${f.label} /></div>
          <small class="muted">Copy it now: it is not shown again.</small>`
        : html`<button type="button" id=${id} class="btn-ghost itg-new" onClick=${() => set(newSecret())}>Make a new one</button>`;
    }
    if (f.choices.length) {
      return html`<select id=${id} value=${value} onChange=${(e) => set(e.currentTarget.value)}>
        ${f.choices.map((c) => html`<option key=${c.value} value=${c.value}>${c.label}</option>`)}</select>`;
    }
    const input = html`<input id=${id} value=${value} required=${!row || !f.secret} maxlength=${f.max_len}
      placeholder=${row && f.secret ? "" : f.placeholder} autocomplete="off" spellcheck=${false} aria-describedby=${`${id}-help`}
      onInput=${(e) => set(e.currentTarget.value)} />`;
    return f.found ? html`<div class="itg-find">${input}
      <button type="button" disabled=${!this.canFind() || this.state.looking} onClick=${() => this.find(f.name)}>
        <${Icon} name="search" /> ${this.state.looking ? "Looking…" : "Find"}</button></div>` : input;
  }

  places(f) {
    const { places, looking, config } = this.state;
    if (!f.found) return null;
    if (!places) {
      const { row } = this.props;
      return row && row.place && config[f.name] === row.config[f.name] ? html`<small class="muted">${row.place}</small>` : null;
    }
    return html`<div class="itg-places" role="group" aria-label=${`${f.label}s found`}>
      ${places.found.map((p) => html`<button type="button" key=${p.value} aria-pressed=${config[f.name] === p.value ? "true" : "false"}
        class=${cx("itg-place", config[f.name] === p.value && "on")} onClick=${() => this.setPart("config", f.name, p.value)}>
        ${config[f.name] === p.value ? html`<${Icon} name="check" /> ` : null}${p.label}</button>`)}
      ${places.found.length ? null : html`<span class="muted" role="status">${looking ? "Waiting for the bot to join a group…" : "Nothing found yet."}</span>`}
      ${places.link ? html`<a class="btn-ghost" href=${places.link.url} target="_blank" rel="noopener noreferrer">${places.link.label} <${Icon} name="external" /></a>` : null}
    </div>`;
  }

  field(f) {
    const { row } = this.props;
    const id = `${this.id}-${f.name}`;
    if (!f.legible && !f.generated) {
      return html`<div class="pe-field itg-field" key=${f.name}>
        <${PasswordInput} id=${id} label=${f.label} value=${this.state.secrets[f.name] || ""} autocomplete="new-password"
          placeholder=${row ? "" : f.placeholder} describedBy=${`${id}-help`} onInput=${(v) => this.setPart("secrets", f.name, v.trim())} />
        ${this.help(f)}</div>`;
    }
    return html`<div class="pe-field itg-field" key=${f.name}><label for=${id}>${f.label}</label>
      ${this.control(f)}${this.places(f) || this.help(f)}</div>`;
  }

  /* -- what it hears --------------------------------------------------------------------------- */

  events() {
    const { events } = this.state;
    const toggle = (id) => this.setState({
      events: this.props.events.map((e) => e.id).filter((e) => (e === id ? !events.includes(e) : events.includes(e))) });
    return html`<div class="itg-chips" role="group" aria-label="When to write">
      ${this.props.events.map((e) => html`<label key=${e.id} class=${cx("itg-chip", events.includes(e.id) && "on")}>
        <input type="checkbox" checked=${events.includes(e.id)} onChange=${() => toggle(e.id)} />
        ${events.includes(e.id) ? html`<${Icon} name="check" /> ` : null}${e.label}</label>`)}</div>`;
  }

  seg(label, options, value, onChange) {
    return html`<div class="seg" role="radiogroup" aria-label=${label}>${options.map(([id, words]) => html`<button type="button"
      role="radio" key=${String(id)} aria-checked=${value === id ? "true" : "false"} class=${cx("seg-btn", value === id && "on")}
      onClick=${() => onChange(id)}>${words}</button>`)}</div>`;
  }

  whose() {
    const { customers, find } = this.state;
    const all = this.props.customers;
    const shown = all.filter((c) => c.name.toLowerCase().includes(find.trim().toLowerCase()));
    const toggle = (id) => this.setState({
      customers: all.map((c) => c.id).filter((c) => (c === id ? !customers.includes(c) : customers.includes(c))) });
    return html`${this.seg("Customers", [[false, "All customers"], [true, "Only these"]], customers !== null,
      (some) => this.setState({ customers: some ? [] : null }))}
      ${customers !== null && all.length > MANY ? html`<input type="search" class="itg-filter" value=${find}
        aria-label="Find a customer" placeholder=${`Find among ${all.length} customers · ${customers.length} chosen`}
        onInput=${(e) => this.setState({ find: e.currentTarget.value })} />` : null}
      ${customers === null ? null : html`<div class="itg-chips itg-customers" role="group" aria-label="These customers">
        ${shown.map((c) => html`<label key=${c.id} class=${cx("itg-chip", customers.includes(c.id) && "on")}>
          <input type="checkbox" checked=${customers.includes(c.id)} onChange=${() => toggle(c.id)} />
          ${customers.includes(c.id) ? html`<${Icon} name="check" /> ` : null}${c.name}</label>`)}</div>`}`;
  }

  row(label, control) {
    return html`<div class="itg-row"><span class="itg-row-name">${label}</span><div>${control}</div></div>`;
  }

  render({ kind, row, onCancel }, st) {
    const missing = !st.events.length ? "Choose when to write."
      : st.customers && !st.customers.length ? "Choose at least one customer." : null;
    return html`<form class="itg-form" onSubmit=${(e) => this.submit(e)} autocomplete="off">
      <header class="sf-head"><${DestMark} kind=${kind.id} size=${40} />
        <div><h3>${row ? `Change “${row.name}”` : kind.label}</h3><p class="muted">${kind.about}</p></div></header>
      <div class="itg-cols"><div>
        <fieldset class="sf-part"><legend><span class="sf-step">1</span> Where</legend>
          ${kind.fields.map((f) => this.field(f))}
          <div class="pe-field itg-field"><label for=${`${this.id}-name`}>Name</label>
            <input id=${`${this.id}-name`} value=${st.name} required maxlength="80"
              onInput=${(e) => this.setState({ name: e.currentTarget.value })} /></div>
        </fieldset>
        <fieldset class="sf-part"><legend><span class="sf-step">2</span> What it hears</legend>
          ${this.row("When", this.events())}
          ${this.row("Priority", this.seg("Priority", FROM, st.min_priority, (v) => this.setState({ min_priority: v })))}
          ${this.row("Customers", this.whose())}
          ${this.row("Names", this.seg("Names", [[true, "Show"], [false, "Hide"]], st.names, (names) => this.setState({ names })))}
        </fieldset>
      </div><${NoticePreview} kind=${kind} names=${st.names} priority=${st.min_priority} /></div>
      ${st.error ? html`<p class="warnbox itg-refused" role="alert"><b>${row ? "Not changed." : "Not saved."}</b> ${sentence(st.error)}</p>` : null}
      <div class="stepup-acts sf-acts">
        <button type="submit" class="primary" disabled=${st.busy || Boolean(missing)} title=${missing}>
          ${st.busy ? "Sending a test…" : this.connects() ? "Send a test and save" : "Save"}</button>
        <button type="button" disabled=${st.busy} onClick=${onCancel}>Cancel</button>
        ${missing ? html`<span class="muted" role="status">${missing}</span>` : null}
      </div>
    </form>`;
  }
}
