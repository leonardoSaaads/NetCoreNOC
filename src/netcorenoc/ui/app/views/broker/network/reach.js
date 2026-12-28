/* Whether an element answers when the appliance asks it: the dot beside its name, and the line
 * where the element is opened — since when, how fast, and an admin's switch for the element whose
 * silence is no news (a lab, a device powered off at night). ADR #605. */

import { html, Component } from "../../../core/dom.js";
import { post } from "../../../core/api.js";
import { Toggle } from "../../../widgets/toggle.js";
import { can } from "../../../core/session.js";
import { relative, timeTitle } from "../../../core/format.js";

const WORD = {
  answering: "Answering",
  silent: "Not answering",
  never: "Has not answered yet",
  off: "Not asked",
};

const how = (via) => (via === "icmp" ? "ping" : String(via || "").replace("/", " "));

/** The state in words, for the dot's title and the line. */
function said(reach) {
  const { state, via, latency_ms: ms } = reach;
  if (state === "answering") return `${WORD.answering} · ${how(via)}${ms == null ? "" : ` · ${ms < 10 ? ms.toFixed(1) : Math.round(ms)} ms`}`;
  return WORD[state] || WORD.never;
}

export function Reach({ reach }) {
  const text = said(reach);
  return html`<i class=${`inv-reach at-${reach.state}`} role="img" aria-label=${text} title=${text}></i>`;
}

export class ReachLine extends Component {
  constructor(props) {
    super(props);
    this.state = { busy: false, error: null };
  }

  async turn(on) {
    this.setState({ busy: true, error: null });
    try {
      await post(`/api/elements/${this.props.element.ne_id}/watch`, { on });
      this.setState({ busy: false });
      this.props.onChanged();
    } catch (error) { this.setState({ busy: false, error }); }
  }

  render({ element: { reach } }, { busy, error }) {
    const on = reach.state !== "off";
    return html`<div class="nedetail-reach">
      <${Reach} reach=${reach} /><b>${said(reach)}</b>
      ${reach.silent_since ? html`<span class="muted" title=${timeTitle(reach.silent_since)}>since ${relative(reach.silent_since)}</span>` : null}
      ${can("config.write") ? html`<${Toggle} on=${on} label="Alarm when it is silent" disabled=${busy}
        onToggle=${() => this.turn(!on)} />` : null}
      ${error ? html`<p class="err" role="alert">${error.message}</p>` : null}
    </div>`;
  }
}
