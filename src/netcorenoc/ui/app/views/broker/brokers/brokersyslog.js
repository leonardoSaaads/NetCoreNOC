/* A broker's syslog: its switch, what comes in, and a line made an alarm (ADR #606).
 *
 * The admin never writes a pattern. They press "Make it an alarm" on a line that arrived and get
 * the message back with its port or its peer already in braces; the count under it says, while they
 * type, how many of the lines already kept it would have caught.
 */

import { html, Component } from "../../../core/dom.js";
import { del, get, post } from "../../../core/api.js";
import { band, count, plural } from "../../../core/format.js";
import { Dialog } from "../../../widgets/dialog.js";
import { Icon } from "../../../widgets/icons.js";
import { LogTable } from "../../../widgets/devicelog.js";
import { SeverityChip } from "../../../widgets/widgets.js";

export const LEVELS = [[3, "Errors and worse"], [4, "Warnings and worse"], [5, "Notices and worse"], [6, "All but debug"]];
export const RATES = [[20, "20 lines/s"], [100, "100 lines/s"], [500, "500 lines/s"]];
const SEVERITIES = ["critical", "major", "minor", "warning"];  // each at its rank

/** What a line most likely names: a port, an address, a slot. Only the first of each is braced. */
const NAMES = [
  ["port", /\b(?:(?:[A-Za-z]{2,}(?:Ethernet|GigE)|Gi|Te|Hu|Fo|Eth|Po|Bundle-Ether|Eth-Trunk|[gx]e-|et-|ae)\d[\w/.:]*)/],
  ["peer", /\b\d{1,3}(?:\.\d{1,3}){3}\b/],
  ["slot", /(?<=\b(?:slot|module|tray|fan|supply|PEM|FPC) ?#?)\d+(?:\/\d+)*/i],
];

/** The line as a message to look for: what it names in braces, and nothing after it that changes. */
export function guessed(text) {
  let out = text;
  for (const [name, pattern] of NAMES) {
    if (pattern.test(out)) { out = out.replace(pattern, `{${name}}`); break; }
  }
  return out.replace(/\s*\([^()]*\)?\.?$/, "").slice(0, 300);
}

export class SyslogLines extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, making: null, error: null };
  }

  componentDidMount() { this.read(); }

  async read() {
    try { this.setState({ data: await get(`/api/brokers/${this.props.broker.id}/syslog`), error: null }); }
    catch (error) { this.setState({ error }); }
  }

  async remove(id) {
    try {
      await del(`/api/brokers/${this.props.broker.id}/syslog/messages/${id}`);
      await this.read();
      this.props.onChanged();
    } catch (error) { this.setState({ error }); }
  }

  render({ broker, onClose, onChanged }, { data, making, error }) {
    const blank = { name: "", severity: "major", raise: "", clear: "" };
    if (making) {
      return html`<${MessageForm} key=${making.id || "new"} brokerId=${broker.id} message=${making}
        onCancel=${() => this.setState({ making: null })}
        onSaved=${() => { this.setState({ making: null }); this.read(); onChanged(); }} />`;
    }
    return html`<${Dialog} key="lines" wide=${true} icon="doc" title="Syslog" sub=${broker.name} onClose=${onClose}>
      ${error ? html`<p class="err" role="alert">${error.message}</p>` : null}
      ${data ? html`
        ${data.messages.length ? html`<h4 class="chart-title">Your alarms</h4>
          <ul class="sys-messages">${data.messages.map((m) => html`<li key=${m.id}>
            <${SeverityChip} band=${band(SEVERITIES.indexOf(m.severity))} />
            <span class="sys-said"><b>${m.name}</b>${" "}<code>${m.raise[0]}</code></span>
            <button type="button" class="tap" onClick=${() => this.setState({ making: { ...m, raise: m.raise[0], clear: m.clear[0] || "" } })}>Change</button>
            <button type="button" class="tap" aria-label=${`Remove ${m.name}`} onClick=${() => this.remove(m.id)}><${Icon} name="cross" /></button>
          </li>`)}</ul>` : null}
        <div class="sys-head"><h4 class="chart-title">Newest lines that are no alarm</h4>
          <button type="button" class="tap" onClick=${() => this.setState({ making: blank })}><${Icon} name="plus" /> Write a message</button></div>
        ${data.lines.length ? html`<${LogTable} device=${true} lines=${data.lines} acts=${(line) => html`<button type="button" class="tap"
            onClick=${() => this.setState({ making: { ...blank, raise: guessed(line.text) } })}>Make it an alarm</button>`} />`
          : html`<p class="muted">Nothing yet. Point the devices' syslog at the address their traps go to.</p>`}` : null}
    <//>`;
  }
}

class MessageForm extends Component {
  constructor(props) {
    super(props);
    this.state = { ...props.message, tried: null, error: null, busy: false };
  }

  componentDidMount() { this.attempt(); }

  componentWillUnmount() { clearTimeout(this.timer); }

  set(change) {
    this.setState(change);
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.attempt(), 350);
  }

  body() {
    const { id, name, severity, raise, clear } = this.state;
    return { ...(id ? { id } : {}), name, severity, raise, clear };
  }

  async attempt() {
    if (!this.state.raise.trim()) return this.setState({ tried: null, error: null });
    const asked = JSON.stringify(this.body());
    let next;
    try { next = { tried: await post(`/api/brokers/${this.props.brokerId}/syslog/try`, this.body()), error: null }; }
    catch (error) { next = { tried: null, error }; }
    if (asked === JSON.stringify(this.body())) this.setState(next); // typed on since: a newer one is on its way
  }

  async save() {
    this.setState({ busy: true });
    try {
      await post(`/api/brokers/${this.props.brokerId}/syslog/messages`, this.body());
      this.props.onSaved();
    } catch (error) { this.setState({ busy: false, error }); }
  }

  render({ onCancel }, { id, name, severity, raise, clear, tried, error, busy }) {
    const named = tried && tried.found.length ? Object.entries(tried.found[0].named) : [];
    return html`<${Dialog} key="form" wide=${true} icon="doc" title=${id ? "Change the alarm" : "Make it an alarm"}
        onClose=${onCancel} onSubmit=${() => this.save()}
        acts=${html`<button type="button" onClick=${onCancel}>Back</button>
          <button type="submit" class="primary" disabled=${busy || Boolean(error)}>Save</button>`}>
      <div class="sys-form"><div class="sys-two">
        <label>Name<input type="text" maxlength="80" required value=${name} placeholder="Fan failed"
          onInput=${(e) => this.set({ name: e.currentTarget.value })} /></label>
        <label>Severity<select value=${severity} onChange=${(e) => this.set({ severity: e.currentTarget.value })}>
          ${SEVERITIES.map((s) => html`<option key=${s} value=${s} selected=${s === severity}>${s}</option>`)}</select></label>
      </div>
      <label>Raised by<textarea class="mono" rows="2" maxlength="300" required value=${raise}
        onInput=${(e) => this.set({ raise: e.currentTarget.value })}></textarea></label>
      <label>Cleared by<textarea class="mono" rows="2" maxlength="300" value=${clear} placeholder="Optional"
        onInput=${(e) => this.set({ clear: e.currentTarget.value })}></textarea></label>
      <p class="muted sys-hint"><code>${"{port}"}</code>${" one word that says what is down · "}<code>${"{*}"}</code>${" anything"}</p>
      <p class="sys-tried" role="status">${error ? html`<span class="err">${error.message}</span>` : tried ? html`<b>${count(tried.raise)}</b>
        ${` raised, `}<b>${count(tried.clear)}</b>${` cleared, of ${plural(tried.tried, "line")} kept`}${named.map(([k, v]) =>
          html`${" "}<span key=${k} class="badge">${`${k} = ${v}`}</span>`)}` : null}</p>
      </div>
    <//>`;
  }
}
