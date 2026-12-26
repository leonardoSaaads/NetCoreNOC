/* The shared words and marks of the integrations (ADR #582): what each kind looks like, what a
 * destination hears in one line, and how it is doing. The kinds, their fields and the events are
 * the server's catalogue; only the marks are drawn here.
 */

import { html, cx } from "../../../core/dom.js";
import { plural, relative, timeTitle } from "../../../core/format.js";
import { BrandMark } from "../../../widgets/brands.js";
import { Icon } from "../../../widgets/icons.js";

const BRANDED = new Set(["telegram", "slack", "pagerduty"]);

/** From which priority up a destination hears, as a choice and as the end of a sentence. */
export const FROM = [
  ["minor", "Every case", null],
  ["major", "Major and critical", "major and critical"],
  ["critical", "Critical only", "critical only"],
];

/** The other side's words as a sentence of this screen. */
export function sentence(text) {
  const said = `${text.charAt(0).toUpperCase()}${text.slice(1)}`;
  return /[.!?]$/.test(said) ? said : `${said}.`;
}

/** A kind's mark: its owner's logo, or the webhook's own icon. */
export function DestMark({ kind, size = 36 }) {
  if (BRANDED.has(kind)) return html`<${BrandMark} brand=${kind} size=${size} />`;
  return html`<span class="kind-tile kind-api" aria-hidden="true"
    style=${`width:${size}px;height:${size}px;font-size:${Math.round(size * 0.58)}px`}><${Icon} name="transfer" /></span>`;
}

/** Where it writes: "Telegram · NOC night shift", the kind left out where its name says it. */
export function where(row, kind) {
  const said = row.name.toLowerCase().includes(kind.label.toLowerCase());
  return [said && row.place ? null : kind.label, row.place].filter(Boolean).join(" · ");
}

/** What it hears, in one line: "New case, Resolved · major and critical · 2 customers". */
export function hears(row, events, customers) {
  const named = events.filter((e) => row.events.includes(e.id)).map((e) => e.label);
  const from = FROM.find(([id]) => id === row.min_priority)[2];
  const only = row.customers && customers.filter((c) => row.customers.includes(c.id));
  const whose = !only ? null : only.length === 1 ? only[0].name : plural(row.customers.length, "customer");
  return [named.join(", "), from, whose].filter(Boolean).join(" · ");
}

/** How it is doing, always in words: the colour only repeats them. `quiet`: its switch, right
 * beside, already says it is off. */
export function DestState({ row, quiet }) {
  if (!row.enabled) return html`<span class="itg-state">${quiet ? null : html`<span class="badge">Off</span>`}</span>`;
  const [tone, word] = row.error ? ["alarm", "Not getting through"]
    : row.waiting ? ["warn", "Sending"] : ["ok", row.sent_at ? "Working" : "Ready"];
  const detail = row.error ? (row.waiting ? `${plural(row.waiting, "notice")} waiting` : null)
    : row.sent_at ? html`last notice <span title=${timeTitle(row.sent_at)}>${relative(row.sent_at)}</span>` : "nothing sent yet";
  return html`<span class="itg-state"><span class=${cx("badge", tone && `badge-${tone}`)}>${word}</span>
    ${detail ? html`<small class="muted">${detail}</small>` : null}</span>`;
}

/** Why nothing gets through, and since when: the other side's own sentence. */
export function DestError({ row }) {
  if (!row.enabled || !row.error) return null;
  return html`<p class="itg-error" role="status"><${Icon} name="warn" /> <span>${sentence(row.error)}
    <span class="muted"> Since <span title=${timeTitle(row.error_at)}>${relative(row.error_at)}</span>; it is tried again by itself.</span></span></p>`;
}
