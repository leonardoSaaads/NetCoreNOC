/* A plugin's settings (ADR #579): the screen its document draws, filled in and saved.
 *
 * Only what somebody changed is sent. *Find* asks the other side what a field accepts, so what was
 * typed is saved first: the question is asked with it. Before the first yes the button saves and
 * goes on to it, because a plugin that is filled in and does nothing is where people stop.
 */

import { html, Component } from "../../../core/dom.js";
import { post, failureText } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { Toggle } from "../../../widgets/toggle.js";
import { PluginFields } from "./pluginfields.js";
import { api, sentence } from "./pluginui.js";

export class PluginForm extends Component {
  constructor(props) {
    super(props);
    this.state = { typed: {}, name: null, busy: false, finding: null, found: null, error: null };
  }

  path(rest = "") { return api(this.props.customer, `/${this.props.p.id}${rest}`); }

  dirty() { return this.state.name !== null || Object.keys(this.state.typed).length > 0; }

  change(name, value) {
    this.setState({ typed: { ...this.state.typed, [name]: value }, error: null });
  }

  /** Save what was typed; answers the plugin as it is now, or null when it was refused. */
  async save(more = {}) {
    const { p, onSaved } = this.props;
    const { typed, name } = this.state;
    if (!this.dirty() && !Object.keys(more).length) return p;
    this.setState({ busy: true, error: null });
    try {
      const saved = await post(this.path(), { version: p.version, settings: typed,
        ...(name === null ? {} : { name: name.trim() }), ...more });
      this.setState({ busy: false, typed: {}, name: null });
      onSaved(saved);
      return saved;
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
      return null;
    }
  }

  async submit(event) {
    event.preventDefault();
    const saved = await this.save();
    if (saved && saved.may.trust && ["new", "changed"].includes(saved.state) && !saved.missing.length) this.props.onReview();
  }

  async find(field) {
    if (!await this.save()) return;
    this.setState({ finding: field, found: null, error: null });
    try {
      const got = await post(this.path("/find"), { field });
      this.setState({ finding: null, found: { field, ...got } });
      if (got.found.length === 1 && !this.props.p.config[field]) this.change(field, got.found[0].value);
    } catch (error) { this.setState({ finding: null, error: failureText(error) }); }
  }

  render({ p, customerName }, { typed, name, busy, finding, found, error }) {
    const may = p.may;
    const asks = ["new", "changed"].includes(p.state);
    const word = busy ? "Saving…" : asks && may.trust ? "Save and review" : "Save";
    const finder = (field) => (p.finds.includes(field) ? { busy: finding === field, ask: () => this.find(field) } : null);
    return html`<form class="plg-form" onSubmit=${(e) => this.submit(e)} autocomplete="off">
      ${p.secrets_error ? html`<p class="warnbox" role="alert">${p.secrets_error}</p>` : null}
      <${PluginFields} prefix=${`plg-${p.id}`} fields=${p.fields} values=${{ ...p.config, ...typed }} held=${p.secrets}
        disabled=${!may.change || busy} onChange=${(field, value) => this.change(field, value)} finder=${finder} found=${found} />
      <div class="pe-field plg-field"><label for=${`plg-${p.id}-called`}>Name here</label>
        <input id=${`plg-${p.id}-called`} value=${name ?? p.name} required maxlength="80" disabled=${!may.change || busy}
          onInput=${(e) => this.setState({ name: e.currentTarget.value, error: null })} /></div>
      ${error ? html`<p class="warnbox" role="alert">${sentence(error)}</p>` : null}
      ${may.change ? html`<div class="stepup-acts"><button type="submit" class="primary" disabled=${busy || (!asks && !this.dirty())}>
          ${word}</button>${this.dirty() ? html`<button type="button" disabled=${busy}
          onClick=${() => this.setState({ typed: {}, name: null, error: null })}>Undo</button>` : null}</div>`
        : html`<p class="muted"><${Icon} name="lock" /> An admin of ${customerName} changes this, or lets editors do it.</p>`}
      ${may.trust ? html`<div class="plg-rules">
        <${Toggle} on=${p.editors} label="Editors may change it" disabled=${busy}
          hint="A change to what was trusted still switches it off until an admin says yes" onToggle=${() => this.save({ editors: !p.editors })} />
        ${may.inside || p.inside ? html`<${Toggle} on=${p.inside} label="May reach addresses inside this network" disabled=${busy || !may.inside}
          hint="For a server of your own, with a private address" onToggle=${() => this.save({ inside: !p.inside })} />` : null}
      </div>` : null}
    </form>`;
  }
}
