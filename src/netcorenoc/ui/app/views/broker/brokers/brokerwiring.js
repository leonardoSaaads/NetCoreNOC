/* Which of a broker's elements are wired to which, read from them over LLDP (ADR #608): one row
 * of the panel that says how a broker hears its devices — the switch, what the last reading found,
 * and what stood in its way: an element that did not answer, or a neighbour nobody knows here.
 */

import { html, Component } from "../../../core/dom.js";
import { count, plural, relative, timeTitle } from "../../../core/format.js";
import { partHref } from "../../../core/brokers.js";
import { Toggle } from "../../../widgets/toggle.js";

const LOOK_MS = 2000;

export class Wiring extends Component {
  componentDidMount() { this.follow(); }
  componentDidUpdate() { this.follow(); }
  componentWillUnmount() { clearTimeout(this.timer); }

  /** While a reading is on its way, look again: it takes seconds, not a reload. */
  follow() {
    clearTimeout(this.timer);
    if (this.props.wiring.waiting) this.timer = setTimeout(() => this.props.onLook(), LOOK_MS);
  }

  render({ broker, wiring: w, busy, row: Row, onSave }) {
    return html`<${Row} icon="network" name="Wiring" end=${html`<${Toggle} on=${w.on} label=${w.on ? "On" : "Off"} disabled=${busy}
        hint="Read over SNMP which element is connected to which (LLDP)" onToggle=${() => onSave({ on: !w.on, now: !w.on })} />`}>
      ${w.on ? html`<${Found} broker=${broker} w=${w} />
          ${w.readable ? html`<button type="button" class="tap" disabled=${busy || w.waiting}
            onClick=${() => onSave({ on: true, now: true })}>${w.waiting ? "Reading…" : "Read now"}</button>` : null}
          <${Missed} w=${w} />`
        : html`<span class="muted">Know what a cut takes down: read the cables from the devices.</span>`}
    <//>`;
  }
}

function Found({ broker, w }) {
  if (!w.readable) {
    return html`<span class="muted">No SNMP credential for its elements yet.${" "}<a
      href=${`#/customers/${broker.organization_id}/access`}>Add one for its network</a></span>`;
  }
  return html`<a class="sig-found" href=${partHref(broker.id, "graph")}>
    <span><b>${count(w.cables)}</b>${w.cables === 1 ? " cable" : " cables"}</span>
    <span><b>${count(w.read)}</b>${` of ${count(w.elements)} read`}</span>
    ${w.at ? html`<span title=${timeTitle(w.at)}>${relative(w.at)}</span>` : null}</a>`;
}

/** What a reading could not do, folded: the elements that did not answer and the strangers. */
function Missed({ w }) {
  const { failed, strangers } = w;
  if (!failed.length && !strangers.length) return null;
  const said = [failed.length ? `${count(failed.length)} not read` : null,
    strangers.length ? `${plural(strangers.length, "neighbour")} not here` : null].filter(Boolean).join(" · ");
  return html`<details class="sig-missed"><summary>${said}</summary>
    ${failed.length ? html`<ul>${failed.map((f) => html`<li key=${f.ne_id}><b>${f.device}</b>${" "}<span
      class="muted">${f.why}</span></li>`)}</ul>` : null}
    ${strangers.length ? html`<p class="muted">Seen, and no element here: ${strangers.join(", ")}</p>` : null}
  </details>`;
}
