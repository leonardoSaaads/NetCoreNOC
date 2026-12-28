/* One button that copies, wherever a console value leaves for a terminal (ADR #562).
 *
 * The clipboard API exists only in a secure context, and an appliance on a LAN may be read over
 * plain http — where eight screens each had a button that silently did nothing. This one falls back
 * to selecting a hidden field and asking the browser to copy it, and when even that is refused it
 * says so: the text beside it is there to select.
 */

import { html, Component } from "../core/dom.js";
import { Icon } from "./icons.js";

/** Whether `text` reached the clipboard. */
export async function copyText(text) {
  try {
    await globalThis.navigator.clipboard.writeText(text);
    return true;
  } catch { /* no secure context, or the browser refused: the old way */ }
  const field = globalThis.document.createElement("textarea");
  field.value = text;
  field.setAttribute("readonly", "");
  field.className = "copy-field";
  globalThis.document.body.append(field);
  field.select();
  let done = false;
  try { done = globalThis.document.execCommand("copy"); } catch { /* said below */ }
  field.remove();
  return done;
}

export class CopyButton extends Component {
  async copy() {
    this.setState({ said: (await copyText(this.props.text)) ? "Copied" : "Select it by hand" });
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.setState({ said: null }), 2500);
  }

  componentWillUnmount() { clearTimeout(this.timer); }

  render({ label = "Copy", primary = false, what = null }, { said }) {
    return html`<button type="button" class=${primary ? "primary copy-btn" : "btn-ghost copy-btn"}
        title=${what && `Copy ${what}`} onClick=${() => this.copy()}>
      <${Icon} name=${said === "Copied" ? "check" : "copy"} /> <span role="status">${said || label}</span>${
        what ? html`<span class="visually-hidden">${label ? `: ${what}` : `Copy ${what}`}</span>` : null}</button>`;
  }
}
