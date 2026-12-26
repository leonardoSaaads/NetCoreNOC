/* How one person signs in — People & access, a person's Security tab (ADR #571).
 *
 * Through the organization's identity provider, or with a password kept here. An account of the
 * provider's shows what it last said about the person and their groups; its password and its second
 * factor are there, so nothing here resets them. Moving an account either way ends its sessions and
 * asks an admin to confirm who they are: a sign-in there is never tied to an account by its name
 * alone, because whoever picks a username there would pick an administrator's.
 */

import { html, Component } from "../../../core/dom.js";
import { post } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { session } from "../../../core/session.js";
import { relative, timeTitle } from "../../../core/format.js";
import { StepUp } from "../../../signin/stepup.js";
import { OneTimePassword } from "./personsecurity.js";

const enrolment = () => ((session() || {}).twoFactor || {}).enrolled ? "enrolled" : "not-enrolled";

/** "Signs in with Keycloak", wherever a person is named with what they may do. */
export function ThroughBadge({ name }) {
  return html`<span class="badge badge-sso" title="Their password, second factor, role and reach come from there">
    <${Icon} name="shield" /> ${name}</span>`;
}

/** Said over the role and the reach of an account the provider signs in. */
export function FollowsGroups({ name, groups }) {
  return html`<p class="note-line"><${Icon} name="info" /><span>
    <b>This follows their groups at ${name}${groups && groups.length ? `: ${groups.join(", ")}` : ""}.</b>${" "}
    Change it there, or change what a group gives in <a href="#/settings?tab=sso">Settings → Single sign-on</a>.</span></p>`;
}

/** What the provider last said about them. */
function Said({ user, name }) {
  const { sso } = user;
  return html`<dl class="acct-facts">
    <div><dt>Signs in with</dt><dd>${name}</dd></div>
    <div><dt>Last sign-in</dt><dd>${sso.last_sign_in_at
      ? html`<span title=${timeTitle(sso.last_sign_in_at)}>${relative(sso.last_sign_in_at)}</span>` : "not yet"}</dd></div>
    <div><dt>Groups</dt><dd>${sso.groups == null ? "not known yet" : sso.groups.length ? sso.groups.join(", ") : "none"}</dd></div>
  </dl>`;
}

export class SignInWay extends Component {
  constructor(props) {
    super(props);
    this.state = { open: false, username: props.user.username, issued: null, moved: null };
  }

  async move(stepup) {
    const { user } = this.props;
    const through = user.sso ? "password" : "provider";
    const out = await post(`/api/users/${user.id}/sign-in`, { through, stepup,
      ...(user.sso ? {} : { username: this.state.username.trim() }) });
    if (out.temporary_password) this.setState({ open: false, issued: out.temporary_password });
    else this.setState({ open: false, moved: out.username });
  }

  render({ user, provider, onDone }, { open, username, issued, moved }) {
    const { name } = provider;
    if (issued) return html`<${OneTimePassword} user=${user} password=${issued} onDone=${onDone} />`;
    if (moved) {
      return html`<p class="ok-note" role="status">${moved} signs in with ${name} from now on. Their sessions here
        ended; their role and reach follow their groups at the next sign-in.${" "}
        <button type="button" class="linkish" onClick=${onDone}>Done</button></p>`;
    }
    if (user.sso) {
      return html`<${Said} user=${user} name=${name} />
        ${user.sso.active ? null : html`<p class="warn-text"><${Icon} name="warn" /> Switched off at ${name}: they cannot sign in.</p>`}
        ${provider.passwords === "emergency" ? html`<p class="muted acct-lead">Only the super admin uses a password now.</p>`
          : open ? html`<${StepUp} danger=${true} secondFactor=${enrolment()} title=${`Give ${user.username} a password here`}
              action="Give a password" consequence=${`They stop signing in with ${name}, and keep the role they have now.`}
              onCancel=${() => this.setState({ open: false })} onConfirm=${(s) => this.move(s)} />`
          : html`<button type="button" class="linkish" onClick=${() => this.setState({ open: true })}>Give them a password here…</button>`}`;
    }
    if (!open) {
      return html`<p class="muted acct-lead">With a password and an authenticator kept here.</p>
        <button type="button" class="linkish" onClick=${() => this.setState({ open: true })}>Move to ${name}…</button>`;
    }
    return html`<label class="pe-field"><span>Their username at ${name}</span>
        <input value=${username} maxlength="120" autocapitalize="off" spellcheck=${false}
          onInput=${(e) => this.setState({ username: e.currentTarget.value })} />
        <small class="muted">Exactly as ${name} sends it. The account here takes this name.</small></label>
      <${StepUp} secondFactor=${enrolment()} title=${`Move ${user.username} to ${name}`} action=${`Move to ${name}`}
        consequence="Their password and authenticator here are forgotten and their sessions end."
        onCancel=${() => this.setState({ open: false })} onConfirm=${(s) => this.move(s)} />`;
  }
}
