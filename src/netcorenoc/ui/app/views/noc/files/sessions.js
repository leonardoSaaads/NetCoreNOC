/* What a concentrator's RADIUS file says, on the screen (ADR #621): the worst moment in a sentence,
 * the sessions along the time, and where they fell.
 *
 * The file is a text and is read as one; this is what nobody can see in ten thousand lines of it.
 * No subscriber is named: who they are is in the file. A routine tried with no case hands over what
 * was read (`drawn`); in a case it is read when it is shown.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, failureText } from "../../../core/api.js";
import { count, plural } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { SessionCharts, SessionTable, moment, worst } from "../../../charts/sessions.js";
import { save } from "./sessionspicture.js";

/** The ports, the one that lost the most first. */
function Ports({ seen }) {
  return html`<div class="table-scroll"><table class="data compact-table">
    <thead><tr><th scope="col">Port</th><th scope="col" class="num">Online</th><th scope="col" class="num">Most</th>
      <th scope="col" class="num">Ended</th><th scope="col">Mostly by</th><th scope="col">Worst moment</th></tr></thead>
    <tbody>${seen.places.map((p) => html`<tr key=${p.place}><td class="mono">${p.place}</td><td class="num">${count(p.online)}</td>
      <td class="num">${count(p.peak)}</td><td class="num">${count(p.ended)}</td><td>${p.cause || "—"}</td>
      <td>${p.lost ? `${moment(p.lost_at, seen)}: ${count(p.lost)} fell, ${count(p.back)} back` : "—"}</td></tr>`)}</tbody></table>
    ${seen.more ? html`<p class="muted">And ${plural(seen.more, "more port")}, in the file.</p>` : null}</div>`;
}

export class SessionsCard extends Component {
  constructor(props) {
    super(props);
    this.state = { seen: props.drawn || null, error: null };
  }

  async componentDidMount() {
    if (this.state.seen) return;
    try {
      this.setState({ seen: await get(`${this.props.href}/sessions`) });
    } catch (error) {
      this.setState({ error: failureText(error) });
    }
  }

  render({ name, about, open }, { seen, error }) {
    const a = about.radius;
    const w = worst(a);
    return html`<section class="ev-file" aria-label=${`Sessions in ${name}`}>
      <div class="ev-file-head">${w ? html`<p class="rs-worst"><${Icon} name="warn" /> <span><b>${w.when}</b> ${w.what}</span>
          <span class="badge">${w.why}</span> <span class=${cx("muted", w.back === "none came back" && "rs-gone")}>${w.back}</span></p>`
          : html`<b>${a.online === null ? "RADIUS sign-ins" : "RADIUS sessions"}</b>`}
        ${seen ? html`<span class="ev-acts"><button type="button" class="linkish" onClick=${() => save(seen, a, name)}>
          <${Icon} name="download" /> Picture</button></span>` : null}</div>
      <p class="ev-facts">${a.online === null ? null : html`<span>Online at the end <b>${count(a.online)}</b></span>
          <span>Most at once <b>${count(a.peak)}</b></span><span>Ended <b>${count(a.ended)}</b></span>`}
        ${a.unanswered ? html`<span class="rs-gone">RADIUS did not answer <b>${count(a.unanswered)}</b></span>` : null}
        ${a.refused ? html`<span>Refused <b>${count(a.refused)}</b></span>` : null}</p>
      ${error ? html`<p class="err" role="alert">${error}</p>` : !seen ? html`<p class="muted">Reading the sessions…</p>`
        : html`<${SessionCharts} seen=${seen} label=${name} />
          ${seen.places.length > 1 ? html`<details open=${open}><summary>By port (${count(seen.places.length + seen.more)})</summary><${Ports} seen=${seen} /></details>` : null}
          <details><summary>As a table</summary><${SessionTable} seen=${seen} /></details>`}
    </section>`;
  }
}
