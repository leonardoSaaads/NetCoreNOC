/* Keeping an answer as a file of the case, in the guided form (ADR #602).
 *
 * A step that runs a command, uses a plugin or brings a file may keep what it got: the name to keep
 * it by, the phrases whose lines matter, and what else to hide beside the passwords the appliance
 * hides by itself. The same name each time is what lets the case say what changed since the last.
 */

import { html } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";

/** The steps that bring something to keep. */
export const KEEPING = new Set(["ssh", "plugin", "fetch"]);
export const keep = (over = {}) => ({ as: "", mark: "", hide: "", ...over });

/** Whether a step puts a file in the case: a later one may hand it to a plugin. */
export const brings = (t) => t.action === "fetch" || (KEEPING.has(t.action) && Boolean(t.keep));

const phrases = (said) => said.split(",").map((one) => one.trim()).filter(Boolean);

/** The step's `keep`, from its row; undefined when it keeps nothing or has nothing to say of it. */
export function compileKeep(row) {
  if (!row) return undefined;
  const mark = phrases(row.mark), hide = phrases(row.hide), as = row.as.trim();
  const out = { ...(as ? { as } : {}), ...(mark.length ? { mark } : {}), ...(hide.length ? { hide } : {}) };
  return Object.keys(out).length ? out : undefined;
}

/** The row back from a step's `keep`; undefined when a phrase holds the comma this form parts them by. */
export function keepOf(said) {
  if (!said) return null;
  const all = [...(said.mark || []), ...(said.hide || [])];
  if (all.some((one) => one.includes(","))) return undefined;
  return keep({ as: said.as || "", mark: (said.mark || []).join(", "), hide: (said.hide || []).join(", ") });
}

const ASKED = [["as", "File name", "{ip}.conf"], ["mark", "Look for (commas)", "{interface}, error"],
  ["hide", "Also hide what follows (commas)", "license udi"]];

/** The row under a step, or the way to open one. */
export function KeepRow({ row, action, onChange }) {
  if (!row) {
    return html`<button type="button" class="linkish rt-keep-add" onClick=${() => onChange(keep())}><${Icon} name="clip" />
      ${" "}${action === "fetch" ? "Name it, look for phrases in it" : "Keep the answer as a file of the case"}</button>`;
  }
  return html`<div class="rt-num rt-keep" role="group" aria-label="The file it keeps">
    ${ASKED.map(([key, word, example]) => html`<label key=${key} class="pe-field rt-num-find"><span>${word}</span>
      <input value=${row[key]} class=${key === "as" ? "mono" : ""} required=${key === "as" && action !== "fetch"} placeholder=${example}
        onInput=${(e) => onChange({ ...row, [key]: e.currentTarget.value })} /></label>`)}
    <button type="button" class="btn-ghost" aria-label="Keep no file" onClick=${() => onChange(null)}><${Icon} name="cross" /></button>
  </div>`;
}
