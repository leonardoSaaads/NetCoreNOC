/* A person's profile, read-only: what a colleague sees on clicking their photo or name.
 *
 * Opened from a case's feed, a case's owner, or a situation's history (`#/people/<id>`). It looks
 * like Your account — the photo, the name, the username and the role — with the Brief Summary they
 * wrote about themselves, and nothing to change: whose profile is readable is the server's call
 * (`GET /api/people/{uid}`, the rule a photo follows), and a refusal reads as no such person. Your
 * own opens with a way to Your account, where it is edited.
 */

import { html, Component } from "../../../core/dom.js";
import { get, failureText } from "../../../core/api.js";
import { Avatar } from "../../../widgets/avatar.js";
import { relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";

export class Profile extends Component {
  constructor(props) {
    super(props);
    this.state = { person: null, error: null };
  }

  componentDidMount() { this.read(); }

  componentDidUpdate(previous) {
    if ((previous.params || [])[0] !== (this.props.params || [])[0]) this.read();
  }

  async read() {
    const asked = (this.props.params || [])[0];
    if (!asked && this.props.navigate) { this.props.navigate("#/account"); return; }
    const id = Number(asked);
    if (!Number.isInteger(id) || id < 1) { this.setState({ person: null, error: "No such person." }); return; }
    this.setState({ person: null, error: null });
    try { this.setState({ person: await get(`/api/people/${id}`) }); }
    catch (error) { this.setState({ error: failureText(error) }); }
  }

  render(_props, { person: p, error }) {
    if (error) return html`<p class="err" role="alert">${error}</p>`;
    if (!p) return html`<p class="muted">Opening the profile…</p>`;
    const name = p.display_name || p.username;
    return html`<div class="profile-view">
      <section class="acct-header">
        <${Avatar} id=${p.id} digest=${p.avatar} name=${p.display_name} username=${p.username} size=${88} />
        <div class="acct-who">
          <h2>${name}</h2>
          <p class="acct-meta"><span class="muted">@${p.username}</span>
            <span class=${`role-pill role-${p.role}`}>${p.role}</span>
            ${p.disabled ? html`<span class="badge">Switched off</span>` : null}
            <span class="muted" title=${timeTitle(p.since)}>Here since ${relative(p.since)}</span></p>
          ${p.you ? html`<p><a href="#/account"><${Icon} name="wrench" /> Edit under Your account</a></p>` : null}
        </div>
      </section>
      <section class="panel-block acct-card">
        <h3><${Icon} name="account" /> Brief Summary</h3>
        ${p.summary ? html`<p class="profile-summary">${p.summary}</p>`
          : html`<p class="muted">${p.you ? "You have not written one yet." : `${name} has not written one yet.`}</p>`}
      </section>
    </div>`;
  }
}
