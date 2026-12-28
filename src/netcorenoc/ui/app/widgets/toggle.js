/* A switch, drawn once for the Broker and the NOC: a button of role `switch` that says what it is
 * and whether it is on, never by the colour alone. */

import { html, cx } from "../core/dom.js";

export function Toggle({ on, label, onToggle, disabled, hint }) {
  return html`<button type="button" role="switch" aria-checked=${on ? "true" : "false"}
      class=${cx("toggle", on && "on")} disabled=${disabled} title=${hint || label} onClick=${onToggle}>
    <span class="toggle-track" aria-hidden="true"><span class="toggle-knob"></span></span>
    <span class="toggle-label">${label}</span>
  </button>`;
}
