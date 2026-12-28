/* The screen a document draws (ADR #579): one control for each of its fields.
 *
 * NetCoreNOC decides how each kind of field looks; which there are, what they are called, what they
 * explain and when they show is the document's. The same component is the form somebody fills in and
 * the preview beside the document being written, so what is previewed is what is used.
 *
 * A stored secret is never shown: its field is empty, and left empty it stays as it is.
 */

import { html, cx } from "../../../core/dom.js";
import { PasswordInput } from "../../../signin/password.js";
import { CopyButton } from "../../../widgets/copy.js";
import { Icon } from "../../../widgets/icons.js";
import { Toggle } from "../../../widgets/toggle.js";
import { ImageField } from "./pluginimage.js";
import { holds } from "./pluginui.js";

/** A signing secret made here: 32 random bytes, as Standard Webhooks writes one. */
export function newSecret() {
  const bytes = globalThis.crypto.getRandomValues(new Uint8Array(32));
  return `whsec_${globalThis.btoa(String.fromCharCode(...bytes))}`;
}

function Help({ id, f, held, forget }) {
  if (!f.help && !f.link && !held) return null;
  const drop = held && forget && !f.required ? html`<button type="button" class="linkish" onClick=${forget}>Remove it</button> ` : null;
  return html`<small id=${`${id}-help`} class="muted">${held ? "Saved. Type another to replace it. " : ""}${drop}${f.help}
    ${f.link ? html` <a href=${f.link.url} target="_blank" rel="noopener noreferrer">${f.link.label} <${Icon} name="external" /></a>` : null}</small>`;
}

function Chips({ f, value, set, disabled }) {
  const chosen = value || [];
  const toggle = (id) => set(f.choices.map((c) => c.value).filter((v) => (v === id ? !chosen.includes(v) : chosen.includes(v))));
  return html`<div class="plg-chips" role="group" aria-label=${f.label}>${f.choices.map((c) => {
    const on = chosen.includes(c.value);
    return html`<label key=${c.value} class=${cx("plg-chip", on && "on")}><input type="checkbox" checked=${on} disabled=${disabled}
      onChange=${() => toggle(c.value)} />${on ? html`<${Icon} name="check" /> ` : null}${c.label}</label>`;
  })}</div>`;
}

/** What the other side answered to *Find*, to choose from. */
function Found({ found, value, set }) {
  if (!found) return null;
  if (!found.found.length) return html`<small class="muted" role="status">${found.empty}</small>`;
  return html`<div class="plg-chips" role="group" aria-label="Found">${found.found.map((p) => html`<button type="button" key=${p.value}
    class=${cx("plg-chip", value === p.value && "on")} aria-pressed=${value === p.value ? "true" : "false"}
    onClick=${() => set(p.value)}>${value === p.value ? html`<${Icon} name="check" /> ` : null}${p.label}</button>`)}</div>`;
}

function Generated({ id, f, value, held, set, disabled }) {
  if (value) {
    return html`<div class="plg-made"><code id=${id}>${value}</code><${CopyButton} text=${value} what=${f.label} /></div>
      <small class="muted">Copy it now: it is not shown again.</small>`;
  }
  return html`<div class="plg-made">${held ? html`<span class="muted">Saved.</span>` : null}
    <button type="button" id=${id} class="btn-ghost" disabled=${disabled} onClick=${() => set(newSecret())}>
      <${Icon} name="key" /> ${held ? "Make another" : "Generate"}</button></div>`;
}

function Control({ id, f, value, held, set, disabled, find }) {
  const common = { id, disabled, "aria-describedby": `${id}-help` };
  if (f.type === "many") return html`<${Chips} f=${f} value=${value} set=${set} disabled=${disabled} />`;
  if (f.type === "image") return html`<${ImageField} id=${id} label=${f.label} value=${value} disabled=${disabled} onChange=${set} />`;
  if (f.type === "one") {
    return html`<select ...${common} value=${value || ""} onChange=${(e) => set(e.currentTarget.value)}>
      ${f.required && value ? null : html`<option value="">—</option>`}
      ${f.choices.map((c) => html`<option key=${c.value} value=${c.value}>${c.label}</option>`)}</select>`;
  }
  const typed = { ...common, value: value == null ? "" : String(value), placeholder: held ? "" : f.placeholder,
    autocomplete: "off", spellcheck: false, onInput: (e) => set(e.currentTarget.value) };
  if (f.type === "long") return html`<textarea rows="4" ...${typed}></textarea>`;
  const input = html`<input ...${typed} inputmode=${f.type === "number" ? "decimal" : f.type === "url" ? "url" : null} />`;
  return find ? html`<div class="plg-find">${input}<button type="button" disabled=${disabled || find.busy} onClick=${find.ask}>
    <${Icon} name="search" /> ${find.busy ? "Looking…" : "Find"}</button></div>` : input;
}

/**
 * `values` is what each field holds now, `held` the names of the secrets already stored, and
 * `onChange(name, value)` what a control says. `finder(name)` gives a field its *Find* button.
 */
export function PluginFields({ prefix, fields, values, held, disabled, onChange, finder, found }) {
  return html`<div class="plg-fields">${fields.filter((f) => holds(f.shown_if, values)).map((f) => {
    const id = `${prefix}-${f.name}`;
    // Null is a secret taken out, still to be saved; undefined one nobody touched.
    const stored = f.secret && (held || []).includes(f.name) && values[f.name] === undefined;
    const set = (v) => onChange(f.name, v);
    const help = html`<${Help} id=${id} f=${f} held=${stored && !f.generated} forget=${disabled ? null : () => set(null)} />`;
    const optional = f.required || f.type === "switch" || f.type === "many" ? null : html` <span class="muted plg-optional">optional</span>`;
    if (f.type === "switch") {
      return html`<div class="pe-field plg-field plg-switch" key=${f.name}><${Toggle} on=${Boolean(values[f.name])} label=${f.label}
        disabled=${disabled} onToggle=${() => set(!values[f.name])} />${help}</div>`;
    }
    if (f.secret && f.type !== "long" && !f.generated) {
      return html`<div class="pe-field plg-field" key=${f.name}><${PasswordInput} id=${id} label=${f.label} value=${values[f.name] || ""}
        autocomplete="new-password" placeholder=${stored ? "" : f.placeholder} describedBy=${`${id}-help`} onInput=${(v) => set(v.trim())} />${help}</div>`;
    }
    return html`<div class="pe-field plg-field" key=${f.name}><label for=${id}>${f.label}${optional}</label>
      ${f.generated ? html`<${Generated} id=${id} f=${f} value=${values[f.name]} held=${stored} set=${set} disabled=${disabled} />`
        : html`<${Control} id=${id} f=${f} value=${values[f.name]} held=${stored} set=${set} disabled=${disabled} find=${finder && finder(f.name)} />`}
      ${found && found.field === f.name ? html`<${Found} found=${found} value=${values[f.name]} set=${set} />` : null}${help}</div>`;
  })}</div>`;
}
