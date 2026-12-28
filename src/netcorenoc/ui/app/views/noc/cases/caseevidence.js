/* What a check brought to a case: its numbers and its files (ADRs #594, #595, #602).
 *
 * Under the line that says a check ran, the numbers it read, each with whether it is within its
 * limits — in a word and a mark, never in colour alone — and its files: the OTDR trace or the
 * picture itself, a line for a log or a configuration. It is the reason nobody has to open the VPN.
 */

import { html, cx } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";
import { FileCard } from "../files/casefiles.js";
import { TraceCard } from "../files/trace.js";

/** A number as the equipment prints it: `-12.4`, and `8.78E-4` for an error rate. */
export function spelled(value) {
  if (value === null || value === undefined) return "—";
  if (value !== 0 && Math.abs(value) < 1e-2) return value.toExponential(2).toUpperCase();
  return String(Number(value.toFixed(3)));
}

const withUnit = (value, unit) => `${spelled(value)}${unit && value !== null ? ` ${unit}` : ""}`;

/** What is wrong with it, in a few words; nothing when it is within its limits or has none. */
export function verdict(r) {
  if (r.state === "low") return `below ${withUnit(r.low, r.unit)}`;
  if (r.state === "high") return `above ${withUnit(r.high, r.unit)}`;
  return r.state === "unread" ? "not read" : "";
}

export function Readings({ readings }) {
  return html`<ul class="ev-readings">${readings.map((r) => {
    const wrong = verdict(r);
    return html`<li key=${`${r.host}${r.name}`} class=${cx("ev-reading", `ev-${r.state}`)}>
      <span class="ev-label">${r.label}</span> <b>${withUnit(r.value, r.unit)}</b>${wrong
        ? html` <span class="ev-wrong"><${Icon} name="warn" /> ${wrong}</span>`
        : r.state === "ok" ? html` <${Icon} name="check" /><span class="visually-hidden">within limits</span>` : null}
    </li>`;
  })}</ul>`;
}

/** Under a feed line: the numbers, then each file. A trace and a picture are shown there; of any
 * other, what it is, and a press opens it. */
export function Evidence({ sid, readings, files, frozen, onChanged }) {
  return html`${readings && readings.length ? html`<${Readings} readings=${readings} />` : null}
    ${(files || []).map((f) => {
      const href = `/api/noc/cases/${sid}/files/${f.id}`;
      if (f.kind === "otdr" && !f.removed_at) return html`<${TraceCard} key=${f.id} name=${f.name} about=${f.about} href=${href} />`;
      if (f.kind === "image" && !f.removed_at) {
        return html`<figure key=${f.id} class="ev-file ev-picture"><a href=${href} target="_blank" rel="noopener">
          <img src=${href} alt=${f.name} width=${f.about.width} height=${f.about.height} loading="lazy" /></a>
          <figcaption>${f.name}</figcaption></figure>`;
      }
      return html`<${FileCard} key=${f.id} sid=${sid} file=${f} frozen=${frozen} onChanged=${onChanged} />`;
    })}`;
}
