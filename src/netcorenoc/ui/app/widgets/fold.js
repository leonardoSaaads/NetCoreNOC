/* A part of a form that is already answered (ADR #564): closed, one line — its mark, its name and
 * the value it holds now; open, its fields.
 *
 * A form asks only what it cannot guess. Everything else has a default, and a default is shown,
 * not asked: the line says what will happen, and pressing it changes that. A field refused inside
 * a closed part opens it — a browser cannot point at a field that is not drawn, and would block
 * the form without a word.
 */

import { html, cx } from "../core/dom.js";
import { Icon } from "./icons.js";

export function Fold({ icon, title, value, warn, open, children }) {
  return html`<details class="fold" open=${Boolean(open)}
      onInvalidCapture=${(e) => { e.currentTarget.open = true; }}>
    <summary>
      <span class="fold-mark"><${Icon} name=${icon} /></span>
      <b>${title}</b>
      <span class=${cx("fold-value", warn && "warn-text")}>${value}</span>
      <${Icon} name="chevron" />
    </summary>
    <div class="fold-body">${children}</div>
  </details>`;
}
