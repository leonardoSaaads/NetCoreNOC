/* An element's cables: its port, who is at the other end, and that one's port (ADR #608).
 *
 * Read from the devices, brought by a plugin, or written here by an admin for the ones nothing can
 * read. A cable written by hand is the only one with a cross: the others go when they stop being so.
 */

import { html, Component } from "../../../core/dom.js";
import { del, get, post } from "../../../core/api.js";
import { DataTable } from "../../../widgets/widgets.js";
import { Dialog } from "../../../widgets/dialog.js";
import { Icon } from "../../../widgets/icons.js";
import { can } from "../../../core/session.js";
import { partHref } from "../../../core/brokers.js";
import { relative, timeTitle } from "../../../core/format.js";

const SAID = { lldp: "LLDP", hand: "by hand" };
const byHand = (cable) => cable.said.find((s) => s.source === "hand");

export class Cables extends Component {
  constructor(props) {
    super(props);
    this.state = { element: null, adding: false, error: null };
  }

  componentDidMount() { this.read(); }

  async read() {
    try { this.setState({ element: await get(`/api/elements/${this.props.neId}`), adding: false }); }
    catch { /* the element's own page says why it cannot be read */ }
  }

  async remove({ id }) {
    this.setState({ error: null });
    try {
      await del(`/api/elements/${this.props.neId}/cables/${id}`);
      await this.read();
    } catch (error) { this.setState({ error }); }
  }

  render(_props, { element, adding, error }) {
    const mayWrite = can("config.write");
    const cables = (element && element.cables) || [];
    if (!element || (!cables.length && !mayWrite)) return null;
    return html`<section class="cables" aria-label="Cables">
      <h4 class="chart-title">Cables${cables.length ? html`${" "}<span class="muted">${`· ${cables.length}`}</span>` : null}
        ${mayWrite ? html`<button type="button" class="tap" onClick=${() => this.setState({ adding: true })}>
          <${Icon} name="plus" /> Add</button>` : null}</h4>
      ${cables.length ? html`<${DataTable} kind="compact" columns=${[
          { key: "port", label: "its port" }, { key: "device", label: "goes to" },
          { key: "far", label: "port there" }, { key: "seen", label: "said by" }, { key: "act", label: "" },
        ]} rows=${cables.map((c) => ({
          key: c.said[0].id,
          cells: {
            port: html`<code>${c.port || "—"}</code>`,
            device: html`<a href=${partHref(element.broker_id, "entities", `ne=${c.ne_id}`)}>${c.device}</a>`,
            far: html`<code>${c.far_port || "—"}</code>`,
            seen: html`<span class="cable-said">${c.said.map((s) => html`<span class="badge" key=${s.id}
              title=${`Last said ${relative(s.seen_at)}, ${timeTitle(s.seen_at)}`}>${SAID[s.source] || "plugin"}</span>`)}</span>`,
            act: mayWrite && byHand(c) ? html`<button type="button" class="tap" aria-label=${`Remove the cable to ${c.device}`}
              onClick=${() => this.remove(byHand(c))}><${Icon} name="cross" /></button>` : null,
          },
        }))} />` : html`<p class="muted cables-none">None known. Reading them is switched on in the broker's page.</p>`}
      ${error ? html`<p class="err" role="alert">${error.message}</p>` : null}
      ${adding ? html`<${AddCable} element=${element} onClose=${() => this.setState({ adding: false })}
        onDone=${() => this.read()} />` : null}
    </section>`;
  }
}

/** The element at the other end is found by its name or address, as the map's find box does. */
class AddCable extends Component {
  constructor(props) {
    super(props);
    this.state = { others: null, port: "", far: "", farPort: "", busy: false, error: null };
  }

  async componentDidMount() {
    try {
      const { elements } = await get(`/api/inventory?broker_id=${this.props.element.broker_id}`);
      this.setState({ others: elements.filter((e) => e.ne_id !== this.props.element.ne_id) });
    } catch (error) { this.setState({ error, others: [] }); }
  }

  async save() {
    const { others, port, far, farPort } = this.state;
    const said = far.trim().toLowerCase();
    const other = others.find((e) => [e.ip, e.label].some((v) => String(v || "").toLowerCase() === said));
    if (!other) { this.setState({ error: new Error("No element of this broker has that name or address.") }); return; }
    this.setState({ busy: true, error: null });
    try {
      await post(`/api/elements/${this.props.element.ne_id}/cables`, { port, far_id: other.ne_id, far_port: farPort });
      this.props.onDone();
    } catch (error) { this.setState({ busy: false, error }); }
  }

  render({ element, onClose }, { others, port, far, farPort, busy, error }) {
    const input = (name, value, more) => html`<input type="text" value=${value} maxlength="120" autocomplete="off" ...${more}
      onInput=${(e) => this.setState({ [name]: e.currentTarget.value, error: null })} />`;
    return html`<${Dialog} icon="network" title=${`Cable from ${element.device}`} onClose=${onClose} onSubmit=${() => this.save()}
        acts=${html`<button type="button" onClick=${onClose}>Cancel</button>
          <button type="submit" class="primary" disabled=${busy || !others}>${busy ? "Saving…" : "Add cable"}</button>`}>
      <div class="cable-form">
        <label>Its port${input("port", port, { placeholder: "xe-0/0/1" })}</label>
        <${Icon} name="transfer" />
        <label>Goes to${input("far", far, { list: "cable-others", required: true, placeholder: "Name or address" })}</label>
        <label>Port there${input("farPort", farPort, { placeholder: "Gi0/2" })}</label>
        <datalist id="cable-others">${(others || []).map((e) => html`<option key=${e.ne_id} value=${e.label || e.ip}>${e.label ? e.ip : ""}</option>`)}</datalist>
      </div>
      ${error ? html`<p class="err" role="alert">${error.message}</p>` : null}
    <//>`;
  }
}
