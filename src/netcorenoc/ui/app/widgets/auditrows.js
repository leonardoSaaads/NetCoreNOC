/* The rows of the audit log, as every screen that shows some of them draws them: when, who, what,
 * about what and how it ended on one line, and on a press where the request came from and its
 * details (ADRs #486, #611).
 *
 * The whole log is Config's; a customer's part of it is on the customer's page. Both are the same
 * rows, so they are the same list.
 */

import { html, Component, cx } from "../core/dom.js";
import { absolute, relative, timeTitle } from "../core/format.js";
import { Icon } from "./icons.js";

/** The outcomes to narrow by, as buttons; `""` is every one. */
export const OUTCOMES = [["", "All"], ["ok", "OK"], ["denied", "Denied"], ["error", "Error"]];

function pretty(details) {
  try { return JSON.stringify(JSON.parse(details || "{}"), null, 2); } catch { return String(details || ""); }
}

/** One choice of a few, drawn as a row of buttons. */
export function OutcomePicker({ value, onPick }) {
  return html`<div class="seg" role="radiogroup" aria-label="Outcome">
    ${OUTCOMES.map(([key, label]) => html`<button type="button" key=${key || "all"} role="radio"
      aria-checked=${value === key} class=${cx("seg-btn", value === key && "on", key && `seg-${key}`)}
      onClick=${() => onPick(key)}>${label}</button>`)}
  </div>`;
}

export class AuditRows extends Component {
  constructor(props) {
    super(props);
    this.state = { open: null };
  }

  detail(r) {
    return html`<div class="audit-detail">
      <dl><div><dt>When</dt><dd>${absolute(r.ts)}</dd></div>
        <div><dt>From</dt><dd class="mono">${r.source_ip || "—"}</dd></div>
        <div><dt>Row</dt><dd class="mono">#${r.id}</dd></div></dl>
      ${r.shared ? html`<p class="hint">Another customer is in it too: its details are not shown.</p>`
        : html`<pre class="mono">${pretty(r.details)}</pre>`}
    </div>`;
  }

  render({ rows, iconOf }, { open }) {
    return html`<ol class="audit-rows">
      ${rows.map((r) => {
        const isOpen = open === r.id;
        return html`<li key=${r.id} class=${cx("audit-row", r.outcome !== "ok" && "is-bad", isOpen && "is-open")}>
          <button type="button" class="audit-line" aria-expanded=${isOpen}
            onClick=${() => this.setState({ open: isOpen ? null : r.id })}>
            <span class="audit-when" title=${timeTitle(r.ts)}>${relative(r.ts)}</span>
            <span class="audit-who"><span class="audit-initial" aria-hidden="true">${String(r.actor || "?").slice(0, 2).toUpperCase()}</span>
              <span>${r.actor}${r.role ? html` <small class="muted">${r.role}</small>` : null}</span></span>
            <span class="audit-what"><${Icon} name=${iconOf ? iconOf(r) : "audit"} /><code class="mono">${r.action}</code></span>
            <span class="audit-obj muted">${r.object_type ? `${r.object_type}${r.object_id ? `/${r.object_id}` : ""}` : "—"}</span>
            <span class=${`outcome outcome-${r.outcome}`}>${r.outcome}</span>
            <span class="audit-caret" aria-hidden="true"><${Icon} name="chevron" /></span>
          </button>
          ${isOpen ? this.detail(r) : null}
        </li>`;
      })}
    </ol>`;
  }
}
