/* NOC → Customers: the customers the NOC serves, and each one's book (ADR #473).
 *
 * A NOC serves several customers, each its own way. `#/customers` lists them, a card each, with
 * what its book holds; `#/customers/{id}/{part}` opens one at a part of its book — the record page
 * Salesforce draws for an account, in this console's words:
 *
 *   * **Instructions** — how the customer wants the NOC to act, kept by people — beside the
 *     **memory** the NOC's agents keep of its network as they work;
 *   * **Work Contact** — who to call, company by company, in the order they are called (the
 *     workbook until ADR #507);
 *   * **Additional docs** — what it handed over for troubleshooting, and the text read from each;
 *   * **Circuits** — each circuit and its path, hop by hop, and at `circuits/sla` its service level
 *     where somebody turned it on (ADR #587);
 *   * **Access**, **Communications** and **Routines** — what the NOC operates by (ADR #507): the
 *     logins to its hosts, the mailbox every case writes from, and its troubleshooting trees. Each
 *     holds the customer's own plugins (ADR #579), and `{part}/p{id}` opens one.
 *
 * Its admins also open its **Records** from the head: how long its closed cases are kept, and its
 * part of the audit log (ADR #611, `custrecords.js`).
 *
 * One row of tiles above is the summary and the way between them (ADR #591, `custhead.js`).
 *
 * The **Default** customer is the one every broker points to until it is pointed elsewhere: it is
 * renamed here, never ended.
 *
 * What a caller may change comes from the server (`actions`); a customer is an organization, which
 * an admin adds here (`organizations.write`) and puts elements in from each element's page — and
 * **ends** here the day the NOC stops serving it (ADR #477): what goes and what stays is shown
 * first, its name is typed again and the admin confirms who they are; its elements return to the
 * default organization, its cases and the audit log keep their history. Adding it again
 * reinstates it, its book empty.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { Destructive } from "../../../widgets/destructive.js";
import { StepUpFields, stepupBody } from "../../../signin/stepup.js";
import { Loader, Empty, NotOpened } from "../../../widgets/widgets.js";
import { can } from "../../../core/session.js";
import { plural } from "../../../core/format.js";
import { refreshRoster } from "../../../core/roster.js";
import { Icon } from "../../../widgets/icons.js";
import { BOOK } from "../overview/nocui.js";
import { BookText } from "./custbook.js";
import { Workbook } from "./custcontacts.js";
import { CustomerDocs } from "./custdocs.js";
import { Circuits } from "./circuits.js";
import { AffectedCircuits } from "./circuitlive.js";
import { ServiceLevel } from "./sla.js";
import { CustomerAccess } from "./custaccess.js";
import { CustomerMail } from "./custmail.js";
import { CustomerRoutines } from "./custroutines.js";
import { CustomerRecords } from "./custrecords.js";
import { BookNav, CustomerBrokers, CustomerName, KEY_PARTS } from "./custhead.js";
import { PluginPage } from "../plugins/plugin.js";

/** Parts by the names they had: what was linked still opens. */
const ONCE = { workbook: "contacts", email: "communications" };

export class Customers extends Loader {
  constructor(props) {
    super(props);
    this.what = "the NOC's customers";
    this.loadingLabel = "Reading the customers";
  }

  /** The customers, and how many circuits of each are down now; without the second, still a list. */
  async load() {
    const [found, now] = await Promise.all([get("/api/noc/customers"), get("/api/noc/circuits/state").catch(() => null)]);
    return { ...found, now: now ? now.customers : {} };
  }

  /** Opening a customer is its own read (`CustomerRecord`); the list is read once. */
  routeKey() { return "customers"; }

  view(data) {
    const [id, part, sub] = this.props.params || [];
    if (Number(id)) {
      return html`<${CustomerRecord} key=${id} id=${Number(id)} part=${part || "instructions"}
        sub=${sub} query=${this.props.query} navigate=${this.props.navigate} />`;
    }
    return html`<div class="customers">
      ${can("organizations.write") ? html`<${AddCustomer} onAdded=${(added) => { refreshRoster(); this.reload(); if (added) this.props.navigate(`#/customers/${added}`); }} />` : null}
      ${data.customers.length ? html`<ul class="cust-grid">
        ${data.customers.map((c) => html`<li key=${c.id}><${CustomerCard} c=${c} now=${data.now[c.id]} /></li>`)}
      </ul>` : html`<${Empty} icon="building" title="No customers yet"
        will="Its instructions, contacts, documents and circuits: what agents read first." />`}
    </div>`;
  }
}

function CustomerCard({ c, now }) {
  const href = `#/customers/${c.id}`;
  const parts = [
    ["instructions", c.has_instructions ? "Written" : "None yet", c.has_instructions],
    ["contacts", plural(c.contacts, "contact"), c.contacts > 0],
    ["docs", plural(c.docs, "document"), c.docs > 0],
    ["circuits", now && now.affected ? html`<span class="cust-down">${`${now.affected} affected`}</span> of ${c.circuits}`
      : plural(c.circuits, "circuit"), c.circuits > 0],
  ];
  return html`<article class="cust-card">
    <a class="cust-card-head" href=${href}>
      <span class="record-icon"><${Icon} name="building" /></span>
      <span class="cust-card-name"><b>${c.name}</b>${c.is_default ? html` <span class="badge">default</span>` : null}
        <span class="muted">${plural(c.elements, "element")}${c.has_memory ? " · has a memory" : ""}</span></span>
      ${c.open_cases ? html`<span class="cust-open">${plural(c.open_cases, "open case")}</span>` : null}
    </a>
    <ul class="cust-parts">
      ${parts.map(([part, said, held], i) => html`<li key=${part}>
        <a href=${`${href}/${part}`} class=${cx(!held && "muted")}>
          <${Icon} name=${BOOK[i][2]} /><span>${BOOK[i][1]}</span><b>${said}</b></a></li>`)}
    </ul>
  </article>`;
}

/** A customer's handle from its name: `Padaria São João` is `padaria-sao-joao`, accents dropped
 * and never turned into a hyphen in the middle of a word (ADR #564). */
export function handleOf(name) {
  return name.toLowerCase().normalize("NFKD").replace(/\p{M}/gu, "")
    .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 64);
}

/** An admin's: a new customer is a new organization (`POST /api/organizations`). */
class AddCustomer extends Component {
  constructor(props) {
    super(props);
    this.state = { open: false, name: "", busy: false, error: null };
  }

  slug() { return handleOf(this.state.name); }

  async add(event) {
    event.preventDefault();
    this.setState({ busy: true, error: null });
    try {
      const added = await post("/api/organizations", { name: this.state.name.trim(), slug: this.slug() });
      this.setState({ open: false, name: "", busy: false });
      this.props.onAdded(added.id);
    } catch (error) {
      this.setState({ busy: false, error: error.message });
    }
  }

  render(_, { open, name, busy, error }) {
    if (!open) {
      return html`<div class="cust-bar"><button type="button" class="primary"
        onClick=${() => this.setState({ open: true })}><${Icon} name="building" /> Add a customer</button></div>`;
    }
    return html`<form class="panel-block cust-add" onSubmit=${(e) => this.add(e)}>
      <label for="cust-name">Customer name</label>
      <div class="cust-add-row">
        <input id="cust-name" maxlength="120" required value=${name} placeholder="Akamai, TIM Brasil…"
          onInput=${(e) => this.setState({ name: e.currentTarget.value })} />
        <button type="submit" class="primary" disabled=${busy || !this.slug()}>${busy ? "Adding…" : "Add"}</button>
        <button type="button" onClick=${() => this.setState({ open: false })}>Cancel</button>
      </div>
      ${this.slug() ? html`<p class="hint">Handle: <span class="mono">${this.slug()}</span></p>` : null}
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
    </form>`;
  }
}

/** An admin's: stop serving a customer — what goes, what stays, its name typed, a step-up. */
class EndService extends Component {
  constructor(props) {
    super(props);
    this.typed = "";
    this.stepup = { username: "", password: "", otp: "" };
  }

  render({ c, onEnded, onCancel }) {
    const contacts = c.workbook.reduce((n, p) => n + p.contacts.length, 0);
    return html`<div class="cust-end">
      <${Destructive} title=${`Stop serving ${c.name}`} previewLabel="Show what goes and what stays"
        confirmLabel=${`End service with ${c.name}`}
        consequence=${`Its book is deleted: the NOC keeps no copy of the customer's material. Agents stop reading it at once.`}
        preview=${async () => ({ measured: true })}
        renderPreview=${() => html`<dl class="cust-end-facts">
            <div><dt>Deleted</dt><dd>its instructions and the NOC's memory · ${plural(contacts, "contact")} ·
              ${" "}${plural(c.docs.length, "document")} · ${plural(c.circuits, "circuit")} and their outages</dd></div>
            <div><dt>Kept</dt><dd>its ${plural(c.element_count, "element")}, back in the default organization ·
              its cases${c.open_cases ? ` (${c.open_cases} still open)` : ""} and their history · its maintenance
              windows · the audit log</dd></div>
          </dl>
          <div class="pe-field cust-end-name"><label for="cust-end-name">Type <b>${c.name}</b> to confirm</label>
            <input id="cust-end-name" autocomplete="off" spellcheck=${false}
              onInput=${(e) => { this.typed = e.currentTarget.value; }} /></div>
          <${StepUpFields} onChange=${(v) => { this.stepup = v; }} />`}
        apply=${async () => post(`/api/noc/customers/${c.id}/end`,
          { name: this.typed, stepup: stepupBody(this.stepup) })}
        onDone=${onEnded} />
      <button type="button" class="linkish" onClick=${onCancel}>Keep serving ${c.name}</button>
    </div>`;
  }
}

/** One customer, at one part of its book. */
class CustomerRecord extends Component {
  constructor(props) {
    super(props);
    this.state = { c: null, error: null, ending: false, ended: null };
    this.reload = this.reload.bind(this);
  }

  componentDidMount() { this.reload(); }

  /** Its counts, again at each part: a plugin's circuits, or a person's, came since. */
  componentDidUpdate(before) { if (before.part !== this.props.part) this.reload(); }

  async reload() {
    try {
      this.setState({ c: await get(`/api/noc/customers/${this.props.id}`), error: null });
    } catch (error) {
      this.setState({ error: error.status === 404 ? "No such customer, or none of its elements is yours to see." : error.message });
    }
  }

  changed() { this.reload(); refreshRoster(); }

  render({ part, sub, query, navigate }, { c, error, ending, ended }) {
    const back = html`<a class="linkish" href="#/customers">← Customers</a>`;
    if (error) return html`<${NotOpened} icon="building" error=${error} list="All customers"
      onBack=${() => navigate("#/customers")} />`;
    if (ended) {
      return html`<div class="customer-record">${back}<p class="ok-note" role="status"><b>${c.name} is no
        longer a customer.</b> Deleted: ${plural(ended.contacts, "contact")}, ${plural(ended.documents, "document")},
        ${" "}${plural(ended.circuits, "circuit")}${ended.book ? " and its instructions and memory" : ""}.
        ${" "}${plural(ended.elements, "element")} back in the default organization. Adding ${c.name} again
        reinstates it, its book empty.</p></div>`;
    }
    if (!c) return html`<p class="muted">Opening the customer…</p>`;
    const go = (to) => navigate(`#/customers/${c.id}/${to}`);
    const asked = ONCE[part] || part;
    const records = asked === "records" && can("records.manage");
    const shown = records || BOOK.some(([id]) => id === asked) ? asked : "instructions";
    const plugin = KEY_PARTS.includes(shown) && /^p([0-9]+)$/.exec(sub || "");
    return html`<article class="customer-record" aria-labelledby="cust-heading">
      <header class="cust-head">
        <a class="cust-back" href="#/customers" aria-label="All customers" title="All customers"><${Icon} name="chevron" /></a>
        <span class="record-icon"><${Icon} name="building" /></span>
        <div class="record-title">
          <${CustomerName} key=${c.name} c=${c} onRenamed=${() => this.changed()} />
          <p class="cust-facts"><span title="Network elements">${plural(c.element_count, "element")}</span>
            <${CustomerBrokers} key=${`b-${c.id}`} c=${c} /></p>
        </div>
        <${AffectedCircuits} key=${`k-${c.id}`} c=${c} />
        ${c.open_cases ? html`<a class="cust-cases" href="#/cases"><b>${c.open_cases}</b> open ${c.open_cases === 1 ? "case" : "cases"}</a>` : null}
        ${can("records.manage") ? html`<a class="btn-ghost cust-records" href=${`#/customers/${c.id}/records`}
          aria-current=${records ? "page" : null} title="How long its cases are kept, and its audit rows">
          <${Icon} name="audit" /> Records</a>` : null}
        ${can("organizations.write") && !ending && !c.is_default ? html`<button type="button" class="linkish danger-link"
          onClick=${() => this.setState({ ending: true })}>End service…</button>` : null}
      </header>
      ${ending ? html`<${EndService} c=${c} onCancel=${() => this.setState({ ending: false })}
        onEnded=${(result) => { this.setState({ ended: result }); refreshRoster(); }} />` : null}
      <${BookNav} c=${c} shown=${shown} go=${go} />
      ${plugin ? html`<${PluginPage} key=${plugin[1]} c=${c} id=${Number(plugin[1])} place=${shown} query=${query} navigate=${navigate} />`
        : this.part(shown, c)}
    </article>`;
  }

  /** One part of the book; the three the NOC operates by end in their plugins. */
  part(shown, c) {
    const { sub, query, navigate } = this.props;
    return html`${shown === "instructions" ? html`<${BookText} c=${c} onChanged=${() => this.changed()} />` : null}
      ${shown === "contacts" ? html`<${Workbook} c=${c} onChanged=${() => this.changed()} />` : null}
      ${shown === "docs" ? html`<${CustomerDocs} c=${c} onChanged=${() => this.changed()} />` : null}
      ${shown === "circuits" && sub === "sla" ? html`<${ServiceLevel} c=${c} />` : null}
      ${shown === "circuits" && sub !== "sla" ? html`<${Circuits} c=${c} circuitId=${Number(sub) || null} query=${query}
        navigate=${navigate} onChanged=${() => this.changed()} />` : null}
      ${shown === "records" ? html`<${CustomerRecords} key=${c.id} c=${c} />` : null}
      ${shown === "access" ? html`<${CustomerAccess} c=${c} navigate=${navigate} />` : null}
      ${shown === "communications" ? html`<${CustomerMail} c=${c} navigate=${navigate} />` : null}
      ${shown === "routines" ? html`<${CustomerRoutines} c=${c} routineId=${Number(sub) || null} navigate=${navigate} />` : null}`;
  }
}
