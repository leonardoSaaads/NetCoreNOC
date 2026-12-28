/* An OTDR trace on the screen (ADR #595): what it says, the curve, and the two ways of taking it
 * away — a picture to send on, and the `.sor` for an OTDR program.
 *
 * It is the one file that has a reader of its own here, because its numbers are what a routine
 * decides with: where the fibre ends. A routine tried with no case hands over the curve already
 * read (`drawn`); in a case it is read when it is shown.
 */

import { html, Component } from "../../../core/dom.js";
import { get, failureText } from "../../../core/api.js";
import { absolute } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { OtdrTrace, OtdrEvents, km } from "../../../charts/otdr.js";
import { save } from "./otdrpicture.js";

export class TraceCard extends Component {
  constructor(props) {
    super(props);
    this.state = { trace: props.drawn || null, error: null };
  }

  async componentDidMount() {
    if (this.state.trace) return;
    try {
      this.setState({ trace: await get(`${this.props.href}/trace`) });
    } catch (error) {
      this.setState({ error: failureText(error) });
    }
  }

  render({ name, about, href }, { trace, error }) {
    const a = about || {};
    const ends = [a.a_end, a.z_end].filter(Boolean).join(" → ");
    const end = trace ? trace.end_km : a.end_km;
    return html`<section class="ev-file" aria-label=${`OTDR trace ${name}`}>
      <div class="ev-file-head">
        <b>${a.fibre || "OTDR trace"}</b>${ends ? html` <span class="muted">${ends}</span>` : null}
        <span class="ev-acts">
          ${trace && trace.points ? html`<button type="button" class="linkish" onClick=${() => save(trace, a, name)}>
            <${Icon} name="download" /> Picture</button>` : null}
          ${href ? html`<a class="tap" href=${href} download=${name}><${Icon} name="download" /> SOR file</a>` : null}
        </span>
      </div>
      <p class="ev-facts">${end == null ? null : html`<span>Ends at <b>${km(end)}</b></span>`}
        ${a.loss_db == null ? null : html`<span>Loss <b>${a.loss_db} dB</b></span>`}
        ${a.worst && a.worst.loss_db ? html`<span>Worst point <b>${a.worst.loss_db} dB</b> at ${km(a.worst.km)}</span>` : null}
        ${a.taken_at ? html`<span class="muted">${absolute(a.taken_at)}, ${a.wavelength_nm} nm</span>` : null}</p>
      ${error ? html`<p class="err" role="alert">${error}</p>`
        : !trace ? html`<p class="muted">Reading the trace…</p>`
        : html`<${OtdrTrace} ...${trace} label=${[a.fibre, ends].filter(Boolean).join(" ")} />
          <details><summary>Events (${trace.events.length})</summary><${OtdrEvents} events=${trace.events} /></details>`}
    </section>`;
  }
}
