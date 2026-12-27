/* A customer's head and the way around its page (ADRs #507, #591).
 *
 * One line says who it is — its name, renamed in place, and the brokers that point to it — and one
 * row of tiles is both the summary and the navigation: each part of its book with its mark, its name
 * and what it holds now. The first group is what the agents read (Instructions, Work Contact,
 * documents, circuits); the second is what the NOC operates by — **Access**, the logins to its hosts,
 * **Communications**, how a case talks to it, and **Routines**, the troubleshooting trees — drawn in
 * colour, since those three are the heart of the work. What is not set up says so on its tile.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { can } from "../../../core/session.js";
import { count, plural } from "../../../core/format.js";
import { BOOK } from "../overview/nocui.js";

/** The three parts the NOC operates by; each also holds the plugins added there (ADR #579). */
export const KEY_PARTS = ["access", "communications", "routines"];

/** Which brokers point to this customer, as chips; read once per customer page. */
export class CustomerBrokers extends Component {
  constructor(props) {
    super(props);
    this.state = { brokers: null };
  }

  async componentDidMount() {
    try {
      const all = (await get("/api/brokers")).brokers || [];
      this.setState({ brokers: all.filter((b) => b.organization_id === this.props.c.id) });
    } catch { this.setState({ brokers: [] }); }
  }

  render(_props, { brokers }) {
    if (brokers === null) return null;
    if (!brokers.length) {
      return html`<a class="chip-static cust-chip cust-chip-todo" href="#/brokers"
        title="Its traps arrive once a broker points to it: open the broker and choose this customer"><${Icon} name="network" /> No broker yet</a>`;
    }
    return html`${brokers.map((b) => html`<a key=${b.id} class="chip-static cust-chip" href=${`#/brokers/${b.id}`}
      title=${`${b.name}: a broker that points here`}><${Icon} name="network" /> ${b.name}</a>`)}`;
  }
}

/** The customer's name, renamed in place by an admin (`POST /api/organizations/{id}/name`). */
export class CustomerName extends Component {
  constructor(props) {
    super(props);
    this.state = { editing: false, name: props.c.name, busy: false, error: null };
  }

  async save(event) {
    event.preventDefault();
    this.setState({ busy: true, error: null });
    try {
      await post(`/api/organizations/${this.props.c.id}/name`, { name: this.state.name.trim() });
      this.setState({ editing: false, busy: false });
      this.props.onRenamed();
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  render({ c }, { editing, name, busy, error }) {
    if (!editing) {
      return html`<h2 id="cust-heading" class="cust-name-line">${c.name}
        ${c.is_default ? html`<span class="badge" title="Every broker that points nowhere else points here">default</span>` : null}
        ${can("organizations.write") ? html`<button type="button" class="btn-ghost cust-rename"
          aria-label=${`Rename ${c.name}`} title="Rename"
          onClick=${() => this.setState({ editing: true, name: c.name })}><${Icon} name="edit" /></button>` : null}
      </h2>`;
    }
    return html`<form class="cust-rename-form" onSubmit=${(e) => this.save(e)}>
      <label for="cust-rename" class="visually-hidden">New name for ${c.name}</label>
      <input id="cust-rename" maxlength="120" required value=${name}
        onInput=${(e) => this.setState({ name: e.currentTarget.value })} />
      <button type="submit" class="primary" disabled=${busy || !name.trim()}>${busy ? "Saving…" : "Rename"}</button>
      <button type="button" onClick=${() => this.setState({ editing: false, error: null })}>Cancel</button>
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
    </form>`;
  }
}

/** What each part holds now: its words, and whether something is still to be done there. */
function held(c) {
  const contacts = c.workbook.reduce((n, p) => n + p.contacts.length, 0);
  return {
    instructions: c.instructions ? ["Written"] : ["Not written", true],
    contacts: contacts ? [plural(contacts, "contact")] : ["None yet", true],
    docs: [c.docs.length ? plural(c.docs.length, "file") : "None yet"],
    circuits: [c.circuits ? count(c.circuits) : "None yet"],
    access: [c.access_count == null ? "Vault" : c.access_count ? plural(c.access_count, "credential") : "None yet"],
    communications: c.mail_ready ? ["Email on"] : ["Email not set up", true],
    routines: [c.routine_count == null ? "Leads only" : c.routine_count ? count(c.routine_count) : "None yet"],
  };
}

/** The parts of the customer's page, as tiles: the summary and the way around it. */
export function BookNav({ c, shown, go }) {
  const says = held(c);
  const tile = ([id, label, icon]) => html`<button type="button" role="tab" key=${id} aria-selected=${shown === id}
      class=${cx("cust-tile", `cust-tile-${id}`, shown === id && "on")} onClick=${() => go(id)}>
    <span class="cust-tile-mark"><${Icon} name=${icon} /></span>
    <span class="cust-tile-text"><b>${label}</b><small class=${cx(says[id][1] && "is-todo")}>${says[id][0]}</small></span>
  </button>`;
  return html`<div class="cust-nav" role="tablist" aria-label=${`${c.name}'s page`}>
    <div class="cust-tiles" role="presentation">${BOOK.filter(([id]) => !KEY_PARTS.includes(id)).map(tile)}</div>
    <div class="cust-tiles cust-tiles-key" role="presentation">${BOOK.filter(([id]) => KEY_PARTS.includes(id)).map(tile)}</div>
  </div>`;
}
