/* An agent's customers (ADR #515): every one, or only some — then its cases are only theirs
 * (routing sends it no other), and everything it reads through the API is only theirs. Within those
 * customers it still reads only the contacts, documents and circuits a person released to agents,
 * one by one (Customers → a customer → the item's AI switch).
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";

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
      <p class="hint"><${Icon} name="lock" /> ${some ? "It sees nothing of any other customer." : "It may work any case."}
        ${" "}Contacts, documents and circuits: only those released to agents.</p>
    </div>`;
  }
}
