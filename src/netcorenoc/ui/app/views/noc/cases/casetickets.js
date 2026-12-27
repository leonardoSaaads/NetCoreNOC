/* A case's ticket in its customer's own desk (ADR #584).
 *
 * One line for each desk the customer connected — Jira, ServiceNow, a TMF621 system: the ticket the
 * case has there, a link away, and how it is; or the two ways of giving it one, a new ticket or one
 * there is. The server says which desks and what may be done; the rest happens on both sides by
 * itself and is on the case's feed.
 */

import { html, Component } from "../../../core/dom.js";
import { post, failureText } from "../../../core/api.js";
import { relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { PluginMark, sentence } from "../plugins/pluginui.js";

function Ticket({ t }) {
  const name = t.url ? html`<a class="tap" href=${t.url} target="_blank" rel="noreferrer noopener">${t.name}
    <${Icon} name="external" /><span class="visually-hidden"> (opens there)</span></a>` : html`<b>${t.name}</b>`;
  const said = { missing: ["Not found there", "warn"], over: [t.status, "ok"], open: [t.status, ""] }[t.state];
  return html`${name}${said && said[0] ? html`<span class=${`badge${said[1] ? ` badge-${said[1]}` : ""}`}>${said[0]}</span>` : null}`;
}

export class CaseTickets extends Component {
  constructor(props) {
    super(props);
    this.state = { linking: null, typed: "", busy: false, error: null };
  }

  async send(use, ticket) {
    this.setState({ busy: true, error: null });
    try {
      const { desks } = await post(`/api/noc/cases/${this.props.c.id}/tickets`, ticket ? { use, ticket } : { use });
      this.setState({ busy: false, linking: null, typed: "" });
      this.props.onChanged(desks);
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  /** Ask which ticket it is, with the cursor where it is typed. */
  ask(d) {
    this.setState({ linking: d.use, typed: "", error: null }, () => this.input && this.input.focus());
  }

  form(d) {
    const { typed, busy, error } = this.state;
    const id = `tk-${this.props.c.id}-${d.use}`;
    return html`<form class="tk-link" onSubmit=${(e) => { e.preventDefault(); this.send(d.use, typed.trim()); }}>
      <label for=${id}>${d.links}</label>
      <input id=${id} required maxlength="300" autocomplete="off" value=${typed} ref=${(el) => { this.input = el; }}
        onInput=${(e) => this.setState({ typed: e.currentTarget.value })} />
      ${error ? html`<p class="err" role="alert">${sentence(error)}</p>` : null}
      <div class="tk-acts">
        <button type="submit" class="primary" disabled=${busy || !typed.trim()}>${busy ? "Looking…" : "Link"}</button>
        <button type="button" onClick=${() => this.setState({ linking: null, error: null })}>Cancel</button>
      </div>
    </form>`;
  }

  /** What may be done, and how what was asked for is going. */
  acts(d) {
    const { busy, error, linking } = this.state;
    const waits = d.asked && d.asked.status === "waiting";
    return html`${waits ? html`<p class="muted" role="status">Opening…${d.asked.detail ? ` ${sentence(d.asked.detail)}` : ""}</p>` : null}
      ${d.asked && !waits ? html`<p class="err" role="alert">${sentence(d.asked.detail)}</p>` : null}
      ${error && !linking ? html`<p class="err" role="alert">${sentence(error)}</p>` : null}
      <div class="tk-acts">
        ${d.opens && !waits ? html`<button type="button" disabled=${busy} onClick=${() => this.send(d.use)}>Open a ticket</button>` : null}
        ${d.links && !waits ? html`<button type="button" class="linkish" onClick=${() => this.ask(d)}>Link existing</button>` : null}
      </div>`;
  }

  render({ c }, { linking }) {
    if (!c.desks || !c.desks.length) return null;
    return html`<section class="panel-block tickets" aria-label="Tickets">
      <h3>Tickets</h3>
      <ul>${c.desks.map((d) => html`<li key=${d.use}>
        <${PluginMark} plugin=${d.plugin} size=${28} />
        <div><p class="tk-head">${d.ticket ? html`<${Ticket} t=${d.ticket} />` : html`<b>${d.name}</b>`}</p>
          ${d.ticket ? html`<p class="tk-sub muted">${d.name}${d.ticket.seen_at ? html` · read <span title=${timeTitle(d.ticket.seen_at)}>${relative(d.ticket.seen_at)}</span>` : null}
            ${d.links && linking !== d.use ? html` · <button type="button" class="linkish" onClick=${() => this.ask(d)}>Change</button>` : null}</p>` : null}
          ${linking === d.use ? this.form(d) : d.ticket ? null : this.acts(d)}
        </div></li>`)}</ul>
    </section>`;
  }
}
