/* An agent's customers, and the summary beside its form (ADR #515).
 *
 * **Customers it serves.** Every customer, or only some: then its cases are only theirs (routing
 * sends it no other), and everything it reads through the API — cases, books, credentials,
 * situations — is only theirs. Within those customers it still reads only the contacts, documents
 * and circuits a person released to agents, one by one (Customers → a customer → the item's AI
 * switch), as a credential is released for leases in Access.
 *
 * **The summary** keeps the form's right side: who is being hired, where it sits, what it sees,
 * how it runs and what it may spend — what Paperclip shows beside its hire form, so the choices
 * read as one agent while they are made.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { AgentGlyph } from "../overview/nocui.js";

let cache = null;

export class AgentCustomers extends Component {
  constructor(props) {
    super(props);
    this.state = { customers: cache, error: null };
  }

  async componentDidMount() {
    if (cache) return;
    try {
      cache = (await get("/api/noc/customers")).customers || [];
      this.setState({ customers: cache });
    } catch (error) {
      this.setState({ error: error.message });
    }
  }

  render({ value, onChange }, { customers, error }) {
    const some = Array.isArray(value);
    const chosen = new Set(value || []);
    const toggle = (id) => {
      const next = new Set(chosen);
      if (next.has(id)) next.delete(id); else next.add(id);
      onChange([...next].sort((a, b) => a - b));
    };
    return html`<div class="ac-pick">
      <div class="seg" role="radiogroup" aria-label="Customers it serves">
        <button type="button" role="radio" aria-checked=${!some} class=${cx("seg-btn", !some && "on")}
          onClick=${() => onChange(null)}>Every customer</button>
        <button type="button" role="radio" aria-checked=${some} class=${cx("seg-btn", some && "on")}
          onClick=${() => onChange(some ? value : [])}>Only these</button>
      </div>
      ${error ? html`<p class="err">${error}</p>` : null}
      ${some ? html`<ul class="ac-list">${(customers || []).map((c) => html`<li key=${c.id}>
          <label class="check-row"><input type="checkbox" checked=${chosen.has(c.id)} onChange=${() => toggle(c.id)} />
            <${Icon} name="building" /> ${c.name}</label></li>`)}</ul>
        ${value.length ? null : html`<p class="warnbox">Choose at least one customer.</p>`}` : null}
      <p class="hint"><${Icon} name="lock" /> ${some
        ? "It sees only these customers: their cases, books, credentials and network — never another provider's."
        : "It may work any customer's case."} Within a customer it reads only the contacts, documents
        and circuits someone released to agents.</p>
    </div>`;
  }
}

/** The form's right column: the agent being made, read as one. */
export function AgentSummary({ st, catalogue, agents }) {
  const boss = (agents || []).find((a) => a.id === Number(st.reports_to));
  const names = Array.isArray(st.customers)
    ? (cache || []).filter((c) => st.customers.includes(c.id)).map((c) => c.name)
    : null;
  const row = (icon, label, value) => html`<div class="as-row"><dt><${Icon} name=${icon} /> ${label}</dt><dd>${value}</dd></div>`;
  return html`<aside class="agent-summary" aria-label="Summary">
    <div class="as-head">
      <${AgentGlyph} agent=${{ role: st.role, icon: st.icon }} size="lg" />
      <div><b>${st.name.trim() || "New agent"}</b><span class="muted">${st.title || (catalogue.roles || {})[st.role] || ""}</span></div>
    </div>
    <dl class="as-facts">
      ${row("org", "Place", `Tier ${st.tier} · reports to ${boss ? boss.name : "the NOC team"}${st.entry ? " · entry point" : ""}`)}
      ${row("building", "Customers", names ? (names.length ? names.join(", ") : "none chosen yet") : "every customer")}
      ${row("lock", "Customer data", "only what a person released to agents")}
      ${row("bot", "Runs", st.adapter === "webhook" ? "elsewhere, woken by a webhook" : st.adapter === "external" ? "elsewhere, polling" : `here · ${st.model || "no model chosen"}`)}
      ${row("pulse", "Wakes", `${st.wake_on_assignment ? "on assignment" : "not on assignment"}${Number(st.heartbeat_s) ? " · on a heartbeat" : ""}`)}
      ${row("chart", "Budget", Number(st.budget) ? `US$ ${Number(st.budget).toFixed(2)} a month` : "no limit")}
    </dl>
  </aside>`;
}
