/* One of the routines, run from the case it is for (ADR #596).
 *
 * The routines the server says apply to this case; choosing one shows what it does and asks for
 * what it takes, already filled where the routine has a default. It runs on by itself — a fibre
 * takes minutes to measure — while whoever asked goes on working: each step appears on the feed as
 * it ends, and the last line is what it found.
 */

import { html, Component } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { RoutineInputs, given } from "../routines/routinerun.js";

export class RunRoutine extends Component {
  constructor(props) {
    super(props);
    this.state = { list: null, id: null, values: {}, busy: false, error: null };
  }

  async componentDidMount() {
    try {
      const { playbooks } = await get(`/api/noc/playbooks?situation_id=${this.props.sid}`);
      const list = playbooks.filter((p) => p.enabled);
      this.setState({ list, id: list.length ? list[0].id : null });
    } catch (error) {
      this.setState({ list: [], error: failureText(error) });
    }
  }

  async run(event) {
    event.preventDefault();
    const { id, values } = this.state;
    this.setState({ busy: true, error: null });
    try {
      await post(`/api/noc/playbooks/${id}/run`, { situation_id: this.props.sid, wait: false, inputs: given(values) });
      this.props.onStarted();
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  render({ onCancel }, { list, id, values, busy, error }) {
    if (!list) return html`<p class="muted">Reading the routines…</p>`;
    const chosen = list.find((p) => p.id === id);
    return html`<form class="feed-compose" onSubmit=${(e) => this.run(e)} autocomplete="off">
      ${list.length ? html`<label class="pe-field"><span>Routine</span>
        <select value=${id} onChange=${(e) => this.setState({ id: Number(e.currentTarget.value), values: {} })}>
          ${list.map((p) => html`<option key=${p.id} value=${p.id}>${p.name}</option>`)}</select></label>`
        : html`<p class="muted">No routine is for this case yet. <a class="tap" href="#/routines">Routines →</a></p>`}
      ${chosen && chosen.works_on && chosen.works_on.ip ? html`<p class="hint">On <b class="mono">${chosen.works_on.ip}</b>${chosen.works_on.interface
        ? html` · <span class="mono">${chosen.works_on.interface}</span>` : null}</p>` : null}
      ${chosen && chosen.description ? html`<p class="hint">${chosen.description}</p>` : null}
      ${chosen ? html`<div class="rt-grid"><${RoutineInputs} inputs=${chosen.contract.inputs || {}} values=${values}
        onChange=${(next) => this.setState({ values: next })} /></div>` : null}
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      <div class="record-actions">
        <button type="submit" class="primary" disabled=${busy || !chosen}><${Icon} name="playbook" /> ${busy ? "Starting…" : "Run"}</button>
        <button type="button" onClick=${onCancel}>Cancel</button>
      </div>
    </form>`;
  }
}
