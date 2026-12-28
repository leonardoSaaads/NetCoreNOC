/* What a plugin read of the customer's own inventory (ADR #608): how many of its devices are
 * elements here, the cables and the circuits it brought, and when — with the button that reads it
 * again now instead of at the next hour. A device it lists and nobody has heard of is not an error:
 * it becomes an element with its first alarm, and the next reading finds it.
 */

import { html } from "../../../core/dom.js";
import { count, relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";

const Tile = ({ icon, value, label, note, href }) => {
  const inside = html`<${Icon} name=${icon} /><span><b class="stat-value">${value}</b>${" "}<span
    class="stat-label">${label}</span>${" "}<span class="stat-note">${note}</span></span>`;
  return href ? html`<a class="stat plg-got" href=${href}>${inside}</a>` : html`<div class="stat plg-got">${inside}</div>`;
};

export function PluginStock({ p, customer, busy, onRead }) {
  if (!p.stocks || !["on", "failing"].includes(p.state)) return null;
  const s = p.stock || {};
  const read = Boolean(s.at && s.devices);
  return html`<section class="plg-stock" aria-label="What it brought">
    ${read ? html`<div class="stat-row">
      <${Tile} icon="router" value=${count(s.here)} label=${`of its ${count(s.devices)} devices`} note="are elements here" />
      <${Tile} icon="network" value=${count(s.cables)} label=${s.cables === 1 ? "cable" : "cables"} note="between them" />
      <${Tile} icon="circuit" value=${count(s.circuits)} label=${s.circuits === 1 ? "circuit" : "circuits"} note="in the book"
        href=${`#/customers/${customer}/circuits`} />
    </div>` : null}
    <p class="muted">${read ? html`Read <span title=${timeTitle(s.at)}>${relative(s.at)}</span>.` : p.state === "on" ? "Reading its inventory…" : "Not read yet."}
      ${" "}${p.may.stop && read ? html`<button type="button" class="linkish" disabled=${busy} onClick=${onRead}>Read now</button>` : null}</p>
  </section>`;
}
