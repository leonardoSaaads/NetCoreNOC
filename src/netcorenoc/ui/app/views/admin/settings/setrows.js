/* The pieces Settings → System is built from (ADR #526), in the manner of Paperclip's settings.
 *
 * One idea per row: what the setting is and its cost in one line on the left, its control — or its
 * value, when it is a fact — on the right. Rows sit in titled cards, and each card carries a tag
 * saying what you may do with what it holds (the three classes of draft §6, said as a verb rather
 * than a legend): **Yours to set**, **Stricter only**, **Always true**, **Needs a restart**.
 *
 * Where a value comes from is a small badge beside it — *Default* (the environment) or *Saved here*
 * (an override an admin saved) — whose title gives the environment's value; the full three-column
 * table stays one click away. A change is not saved until the save bar, which appears only while
 * something differs, says so.
 */

import { html, cx } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";

/** The class tags: key → [tone, words]. */
export const TAGS = {
  mechanism: ["mech", "Yours to set"],
  hardening: ["hard", "Stricter only"],
  structural: ["fact", "Always true"],
  restart: ["restart", "Needs a restart"],
};

/** A section's heading: its name, one line, and the actions on its right. */
export function SetHead({ icon, title, note, children }) {
  return html`<header class="set-head">
    <span class="set-head-icon" aria-hidden="true"><${Icon} name=${icon} /></span>
    <div class="set-head-text"><h3>${title}</h3>${note ? html`<p>${note}</p>` : null}</div>
    ${children ? html`<div class="set-head-acts">${children}</div>` : null}
  </header>`;
}

/** A titled card of rows; `tag` is a key of `TAGS`, `tone` "danger" for the destructive card. */
export function SetCard({ id, title, note, tag, tone, children }) {
  const [tagTone, tagWords] = TAGS[tag] || [];
  return html`<section class=${cx("set-card", tone && `set-card-${tone}`)} aria-labelledby=${id}>
    <header class="set-card-head">
      <div><h4 id=${id}>${title}</h4>${note ? html`<p>${note}</p>` : null}</div>
      ${tagWords ? html`<span class=${`set-tag set-tag-${tagTone}`}>${tagWords}</span>` : null}
    </header>
    <div class="set-rows">${children}</div>
  </section>`;
}

/** One setting. `htmlFor` makes its name the control's label; `aside` sits under the help line. */
export function SetRow({ label, help, htmlFor, aside, children }) {
  return html`<div class="set-row">
    <div class="set-row-text">
      ${htmlFor ? html`<label for=${htmlFor}>${label}</label>` : html`<span class="set-row-name">${label}</span>`}
      ${help ? html`<p>${help}</p>` : null}
      ${aside || null}
    </div>
    <div class="set-row-control">${children}</div>
  </div>`;
}

/** Where a value comes from: the environment's default, or an override saved from this console. */
export function Source({ entry, format = String }) {
  const saved = entry && entry.override != null && entry.override !== "";
  const env = entry && entry.env != null && entry.env !== "" ? format(entry.env) : "unset";
  return saved
    ? html`<span class="set-src set-src-saved" title=${`Saved here; the environment's default is ${env}`}>
        <${Icon} name="check" /> Saved here</span>`
    : html`<span class="set-src" title=${`From the environment (${env})`}>Default</span>`;
}

/** A number and its unit, read as one control. */
export function UnitInput({ id, value, unit, min, max, step = "1", onInput, label }) {
  return html`<span class="set-unit">
    <input id=${id} type="number" inputmode="decimal" min=${min} max=${max} step=${step} value=${value}
      aria-label=${label} onInput=${(e) => onInput(e.currentTarget.value)} />
    <span class="set-unit-word" aria-hidden="true">${unit}</span>
  </span>`;
}

/** A value shown as a fact: no control, because there is no choice (draft §6.1). */
export function Value({ children, tone }) {
  return html`<span class=${cx("set-value", tone && `set-value-${tone}`)}>${children}</span>`;
}

/** Unsaved changes, said once at the bottom of the screen, with both ways out. */
export function SaveBar({ dirty, busy, saveLabel = "Save changes", danger, onSave, onDiscard, outcome }) {
  if (!dirty && !outcome) return null;
  return html`<div class=${cx("set-savebar", dirty && "is-dirty")} role=${dirty ? "region" : "status"}
      aria-label="Unsaved changes">
    ${dirty ? html`<span class="set-savebar-text"><span class="set-dot" aria-hidden="true"></span>
        Unsaved changes</span>
      ${outcome && !outcome.ok ? html`<span class="err" role="alert">${outcome.text}</span>` : null}
      <button type="button" disabled=${busy} onClick=${onDiscard}>Discard</button>
      <button type="button" class=${danger ? "warn" : "primary"} disabled=${busy} onClick=${onSave}>
        ${busy ? "Saving…" : saveLabel}</button>`
      : outcome.ok ? html`<span class="ok-note"><${Icon} name="check" /> ${outcome.text}</span>`
        : html`<span class="err" role="alert">${outcome.text}</span>`}
  </div>`;
}

/** Shown instead of leaving a section with unsaved changes (the console has no `confirm()`). */
export function LeaveGuard({ from, to, onStay, onLeave }) {
  return html`<div class="set-leave" role="alert">
    <span class="set-savebar-text"><span class="set-dot" aria-hidden="true"></span>
      ${from} has unsaved changes. Save or discard them before you open ${to}.</span>
    <button type="button" onClick=${onStay}>Stay</button>
    <button type="button" class="warn" onClick=${onLeave}>Discard and open ${to}</button>
  </div>`;
}

/** Tells the section's owner whether this form differs from what is saved, once per change. */
export function reportDirty(form, dirty) {
  if (form.lastDirty === dirty) return;
  form.lastDirty = dirty;
  if (form.props.onDirty) form.props.onDirty(dirty);
}
