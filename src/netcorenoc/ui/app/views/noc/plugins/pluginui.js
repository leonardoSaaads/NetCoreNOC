/* What the plugin screens share (ADR #579): a plugin's mark, how it is doing in words, and the one
 * rule of a document this side has to know — when a field is on the screen (`shown_if`).
 *
 * Everything else a document says is read by the server; these screens draw what it answers.
 */

import { html, cx } from "../../../core/dom.js";
import { relative, timeTitle } from "../../../core/format.js";
import { BRAND_NAMES, BrandMark } from "../../../widgets/brands.js";
import { Icon } from "../../../widgets/icons.js";

const ICONS = { webhook: "transfer", "rest-api": "code", "mcp-server": "network", netbox: "database" };

/** Where a customer's plugins live. A plugin is its customer's, so every address names it. */
export const api = (customer, rest = "") => `/api/noc/customers/${customer}/plugins${rest}`;
export const page = (customer, place, id = null) =>
  `#/customers/${customer}/${place}${id == null ? "" : `/p${id}`}`;

/** The other side's words as a sentence of this screen; a name of the document stays as written. */
export function sentence(text) {
  const said = /^\S+(\.\S|: )/.test(text) ? text : `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
  return /[.!?]$/.test(said) ? said : `${said}.`;
}

/** A plugin's mark: the company it talks to, or what kind of thing it is. */
export function PluginMark({ plugin, size = 36 }) {
  if (BRAND_NAMES.includes(plugin)) return html`<${BrandMark} brand=${plugin} size=${size} />`;
  return html`<span class="kind-tile plg-tile" aria-hidden="true"
    style=${`width:${size}px;height:${size}px;font-size:${Math.round(size * 0.55)}px`}><${Icon} name=${ICONS[plugin] || "box"} /></span>`;
}

/** Whose document it is: NetCoreNOC's, word for word, or somebody's own. */
export function Origin({ official }) {
  return official ? html`<span class="badge plg-official"><${Icon} name="shield" /> Official</span>`
    : html`<span class="badge">Not official</span>`;
}

const STATES = {
  new: ["Not switched on yet", "warn"], changed: ["Changed: needs a new yes", "warn"], off: ["Off", ""],
  failing: ["Not getting through", "alarm"], on: ["On", "ok"],
};

/** How it is doing, always in words: the colour only repeats them. */
export function PluginState({ p }) {
  const [word, tone] = STATES[p.state];
  return html`<span class="plg-state"><span class=${cx("badge", tone && `badge-${tone}`)}>${word}</span>
    ${p.state === "on" && p.used_at ? html`<small class="muted">used <span title=${timeTitle(p.used_at)}>${relative(p.used_at)}</span></small>` : null}</span>`;
}

const written = (value) => (value == null ? "" : typeof value === "object" ? "" : String(value));

/** One part of a condition, as `engine/plugins/template.py` reads it. */
function is(value, wanted, values) {
  if (typeof wanted === "boolean") {
    const some = Array.isArray(value) ? value.length > 0 : !["", "false"].includes(written(value));
    return some === wanted;
  }
  if (Array.isArray(wanted)) return wanted.some((one) => is(value, one, values));
  if (wanted && typeof wanted === "object") {
    if ("not" in wanted) return !is(value, wanted.not, values);
    return (values[wanted.in] || []).map(written).includes(written(value));
  }
  return written(value).toLowerCase() === written(wanted).toLowerCase();
}

/** Whether every part of `condition` holds; an empty one always does. */
export function holds(condition, values) {
  return Object.entries(condition || {}).every(([name, wanted]) => is(values[name], wanted, values));
}

/** Save `text` as a file. */
export function download(name, text) {
  const url = globalThis.URL.createObjectURL(new globalThis.Blob([text], { type: "application/yaml" }));
  const link = globalThis.document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  globalThis.URL.revokeObjectURL(url);
}
