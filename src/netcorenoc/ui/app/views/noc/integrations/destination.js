/* One destination (ADR #582): how it is doing, its last notices, and its settings behind *Change*.
 *
 * A notice that was given up on stays in the list with the other side's reason, and *Send again*
 * puts it back: nobody has to guess what a pager did not say.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { can } from "../../../core/session.js";
import { plural, relative, timeTitle } from "../../../core/format.js";
import { Destructive } from "../../../widgets/destructive.js";
import { Icon } from "../../../widgets/icons.js";
import { Empty } from "../../../widgets/widgets.js";
import { Toggle } from "../secrets/vaultui.js";
import { DestError, DestMark, DestState, hears, sentence, where } from "./destui.js";

const OUTCOME = {
  sent: ["Sent", "ok"], waiting: ["Waiting", "warn"], failed: ["Not sent", "alarm"], skipped: ["Not needed", ""],
};
const REFRESH_MS = 5000;

export class Destination extends Component {
  constructor(props) {
    super(props);
    this.state = { deliveries: null, said: props.note, busy: false, error: null };
  }

  componentDidMount() {
    this.load();
    this.timer = setInterval(() => this.load(), REFRESH_MS);
  }

  componentWillUnmount() { clearInterval(this.timer); }

  url(rest = "") { return `/api/noc/integrations/${this.props.row.id}${rest}`; }

  async load() {
    try {
      this.setState({ deliveries: (await get(this.url("/deliveries"))).deliveries });
      this.props.onChanged();
    } catch (error) {
      if (!this.state.deliveries) this.setState({ error: failureText(error) });
    }
  }

  async act(path, body, said) {
    this.setState({ busy: true, said: null, error: null });
    try {
      await post(this.url(path), body);
      this.setState({ busy: false, said });
      await this.load();
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  history(rows, events, writable) {
    if (!rows.length) return html`<${Empty} icon="send" title="No notices yet" will="They appear here as cases change." />`;
    const named = Object.fromEntries(events.map((e) => [e.id, e.label]));
    return html`<div class="table-scroll"><table class="data">
      <thead><tr><th scope="col">When</th><th scope="col">Notice</th><th scope="col">Case</th><th scope="col">Outcome</th></tr></thead>
      <tbody>${rows.map((d) => {
        const [word, tone] = OUTCOME[d.status];
        return html`<tr key=${d.id}>
          <td title=${timeTitle(d.created_at)}>${relative(d.created_at)}</td>
          <td>${named[d.event] || d.event}</td>
          <td class="itg-case"><a href=${`#/cases/${d.situation_id}`}>#${d.situation_id}</a> ${d.title || ""}</td>
          <td><span class="itg-outcome"><span class=${cx("badge", tone && `badge-${tone}`)}>${word}</span>
            ${d.status === "failed" || d.status === "skipped" ? html`<small class="muted">${d.detail}</small>` : null}
            ${d.status !== "failed" && d.attempts > 1 ? html`<small class="muted">${plural(d.attempts, "attempt")}</small>` : null}
            ${d.status === "failed" && writable ? html`<button type="button" class="linkish" disabled=${this.state.busy}
              onClick=${() => this.act(`/deliveries/${d.id}/again`, {}, "Back in the queue.")}>Send again</button>` : null}</span></td>
        </tr>`;
      })}</tbody></table></div>`;
  }

  render({ row, kind, events, customers, onEdit, onBack, onRemoved }, { deliveries, said, busy, error }) {
    const writable = can("config.write");
    return html`<div class="itg-one">
      <button type="button" class="linkish itg-back" onClick=${onBack}><${Icon} name="chevron" /> Integrations</button>
      <header class="itg-head">
        <${DestMark} kind=${row.kind} size=${44} />
        <div class="itg-head-text"><h2>${row.name}</h2>
          <p class="muted">${where(row, kind)}</p><${DestState} row=${row} quiet=${writable} /></div>
        ${writable ? html`<div class="itg-acts">
          <${Toggle} on=${row.enabled} label=${row.enabled ? "On" : "Off"} disabled=${busy}
            onToggle=${() => this.act("/enabled", { enabled: !row.enabled }, null)} />
          <button type="button" disabled=${busy} onClick=${() => this.act("/test", {}, "Test delivered.")}>
            <${Icon} name="send" /> Send a test</button>
          <button type="button" onClick=${onEdit}><${Icon} name="edit" /> Change</button></div>` : null}
      </header>
      <${DestError} row=${row} />
      ${said ? html`<p class="ok-note" role="status"><${Icon} name="check" /> ${said}</p>` : null}
      ${error ? html`<p class="warnbox" role="alert">${sentence(error)}</p>` : null}
      <p class="itg-hears"><${Icon} name="bell" /> ${hears(row, events, customers)}${row.names ? "" : " · names hidden"}</p>
      <section class="panel-block" aria-labelledby="itg-history"><h3 id="itg-history">Last notices</h3>
        ${deliveries ? this.history(deliveries, events, writable) : html`<p class="muted">Reading…</p>`}</section>
      ${writable ? html`<${Destructive} compact title=${`Remove ${row.name}`} previewLabel="Remove this integration…"
        confirmLabel=${`Remove ${row.name}`} consequence="It hears nothing more, and its token and history are deleted."
        preview=${async () => ({ notices: row.waiting })}
        renderPreview=${(p) => html`<p>${p.notices ? `${plural(p.notices, "notice")} still waiting will not be sent.` : "Nothing is waiting to be sent."}</p>`}
        apply=${() => post(this.url("/delete"), {})} onDone=${onRemoved} />` : null}
    </div>`;
  }
}
