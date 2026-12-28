/* A routine's step that uses a plugin (ADR #583): which action, and what it takes.
 *
 * The choices are what an admin released of the plugins of the routine's customer. A routine for
 * every customer names a plugin each of them may have or not, so there it is written by name: the
 * step looks for it among the plugins of whichever customer the routine runs for. What takes a file
 * (ADR #604) is given the one an earlier step brought.
 */

import { html, Component } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { can } from "../../../core/session.js";

export class PluginStep extends Component {
  constructor(props) {
    super(props);
    this.state = { usable: null };
  }

  async componentDidMount() {
    const { customer } = this.props;
    if (!customer || !can("plugins.read")) { this.setState({ usable: [] }); return; }
    try { this.setState({ usable: (await get(`/api/noc/customers/${customer}/plugins`)).usable }); }
    catch { this.setState({ usable: [] }); }
  }

  render({ customer, task, files, onChange }, { usable }) {
    if (!usable) return html`<span class="muted">Reading its plugins…</span>`;
    const key = (o) => `${o.use} ${o.name}`;
    const chosen = usable.find((o) => key(o) === task.arg);
    const set = (name, value) => onChange({ inputs: { ...task.inputs, [name]: value } });
    if (!customer || (!usable.length && task.arg)) {
      const [use = "", action = ""] = task.arg.split(" ");
      return html`<input class="mono" required aria-label="Plugin" value=${use} placeholder="telegram"
          onInput=${(e) => onChange({ arg: `${e.currentTarget.value.trim()} ${action}` })} />
        <input class="mono" required aria-label="Action" value=${action} placeholder="send"
          onInput=${(e) => onChange({ arg: `${use} ${e.currentTarget.value.trim()}` })} />
        <input class="mono" aria-label="Inputs" value=${Object.entries(task.inputs).map(([k, v]) => `${k}=${v}`).join("; ")}
          placeholder="text=Checking {ip}" onChange=${(e) => onChange({ inputs: Object.fromEntries(e.currentTarget.value.split(";")
            .map((one) => one.trim().split(/=(.*)/s)).filter(([k, v]) => k && v).map(([k, v]) => [k.trim(), v.trim()])) })} />`;
    }
    if (!usable.length) {
      return html`<span class="muted">Nothing to use yet: add a plugin on the customer's page and let routines use it.</span>`;
    }
    return html`<select required aria-label="Plugin and action" value=${task.arg} onChange=${(e) => onChange({ arg: e.currentTarget.value, inputs: {} })}>
        <option value="">Choose…</option>
        ${task.arg && !chosen ? html`<option value=${task.arg}>${task.arg} (not released)</option>` : null}
        ${usable.map((o) => html`<option key=${key(o)} value=${key(o)}>${o.plugin}: ${o.label}</option>`)}</select>
      ${chosen && Object.keys(chosen.inputs).length ? html`<div class="rt-inputs">${Object.entries(chosen.inputs).map(([name, spec]) => html`<label key=${name} class="pe-field">
        <span>${name}${spec.required ? "" : html` <span class="muted">optional</span>`}</span>
        ${spec.type === "file" ? html`<select value=${task.inputs[name] || ""} required=${spec.required} onChange=${(e) => set(name, e.currentTarget.value)}>
            <option value="">${files.length ? "Which file…" : "No step before this one brings a file"}</option>
            ${files.map((n) => html`<option key=${n} value=${`{step_${n}.file}`}>The file of step ${n}</option>`)}</select>`
          : html`<input value=${task.inputs[name] || ""} required=${spec.required} placeholder=${spec.about}
              onInput=${(e) => set(name, e.currentTarget.value)} />`}</label>`)}</div>` : null}`;
  }
}
