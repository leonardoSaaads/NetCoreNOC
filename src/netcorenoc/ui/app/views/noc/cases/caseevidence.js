/* What a check brought to a case: its numbers and its files (ADRs #594, #595).
 *
 * Under the line that says a check ran, the numbers it read, each with whether it is within its
 * limits — in a word and a mark, never in colour alone — and the OTDR trace or the picture itself:
 * the reason nobody has to open the VPN. A routine tried with no case shows the same things.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, failureText } from "../../../core/api.js";
import { absolute } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { OtdrTrace, OtdrEvents, km } from "../../../charts/otdr.js";
import { save } from "./otdrpicture.js";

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

/** An OTDR trace: what it says, the curve, and the two ways of taking it away. */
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

/** Under a feed line: the numbers, then each file. */
export function Evidence({ sid, readings, files }) {
  return html`${readings && readings.length ? html`<${Readings} readings=${readings} />` : null}
    ${(files || []).map((f) => {
      const href = `/api/noc/cases/${sid}/files/${f.id}`;
      return f.kind === "otdr" ? html`<${TraceCard} key=${f.id} name=${f.name} about=${f.about} href=${href} />`
        : html`<figure key=${f.id} class="ev-file ev-picture"><a href=${href} target="_blank" rel="noopener">
            <img src=${href} alt=${f.name} width=${f.about.width} height=${f.about.height} loading="lazy" /></a>
            <figcaption>${f.name}</figcaption></figure>`;
    })}`;
}
