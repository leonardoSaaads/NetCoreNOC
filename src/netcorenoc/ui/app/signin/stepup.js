/* The step-up: your username, your password and a code from your authenticator app, asked again
 * before the vault does anything that matters (ADRs #456, #482).
 *
 * The server decides; this collects. It is shown inline beside the act it authorises (reveal,
 * change, delete, agents on, a custodian named) and its values go out in that act's own request,
 * so nothing outlives the one thing it was typed for. The fields are remounted empty after every
 * attempt, right or wrong.
 *
 * ## The second factor is the authenticator code (ADR #482)
 *
 * The same six digits signing in asks for, from the same app. The server says whether the account
 * has an authenticator (`secondFactor`, from the vault's own answer); every account that can reach
 * this has one, since every session is opened by a code. A code already used is refused, so the
 * field asks for the one the app shows now.
 *
 * ## Through the identity provider (ADR #573)
 *
 * An account of the provider's has neither here: it confirms by signing in there again, in a window
 * of its own (`provider.js`), and the act carries the handle of that one sign-in. The consumers of
 * this file do not tell the two apart: `StepUp`'s `onConfirm` and `stepupBody` give either body.
 */

import { html, Component } from "../core/dom.js";
import { PasswordInput } from "./password.js";
import { ProviderWindow } from "./provider.js";
import { post } from "../core/api.js";
import { session } from "../core/session.js";

let fieldSeq = 0;
const EMPTY = { username: "", password: "", otp: "" };

/** The provider's name when this person confirms there, else null. */
const provider = () => (session() || {}).sso || null;
const beginThere = () => post("/api/me/sso/confirm", {});

/** Whether this person's account has an authenticator, for a `secondFactor` no answer brought. */
export const enrolment = () => ((session() || {}).twoFactor || {}).enrolled ? "enrolled" : "not-enrolled";

/** The step-up as a request body: the server's field names, an empty code sent as null. */
export function stepupBody(value) {
  if (value && value.sso) return { sso: value.sso };
  if (provider()) throw new Error(`Confirm with ${provider()} first.`);
  return { username: value.username.trim(), password: value.password, otp: value.otp.trim() || null };
}

/** The same for an account of the provider's: one button, then who it said the person is. */
class ConfirmThere extends Component {
  constructor(props) {
    super(props);
    this.state = { confirmed: false };
  }

  render({ onChange }, { confirmed }) {
    if (confirmed) {
      return html`<p class="ok-note" role="status">${provider()} confirmed it is you (${session().user}).${" "}
        <button type="button" class="linkish" onClick=${() => { onChange({}); this.setState({ confirmed: false }); }}>
          Confirm again</button></p>`;
    }
    return html`<${ProviderWindow} name=${provider()} label=${`Confirm with ${provider()}`} begin=${beginThere}
      onDone=${(flow) => { onChange({ sso: flow }); this.setState({ confirmed: true }); }} />`;
  }
}

/** What confirms it is you, reporting every change — for a card that has its own buttons. */
export function StepUpFields(props) {
  return provider() ? html`<${ConfirmThere} onChange=${props.onChange} />` : html`<${OwnFields} ...${props} />`;
}

/** The three fields of an account with a password and an authenticator here. */
class OwnFields extends Component {
  constructor(props) {
    super(props);
    fieldSeq += 1;
    this.ids = { user: `su-user-${fieldSeq}`, pw: `su-pw-${fieldSeq}`, otp: `su-otp-${fieldSeq}` };
    this.state = { ...EMPTY };
  }

  update(patch) {
    const next = { ...this.state, ...patch };
    this.setState(patch);
    this.props.onChange(next);
  }

  render({ secondFactor }, { username, password, otp }) {
    const enrolled = secondFactor && secondFactor !== "not-enrolled";
    return html`<div class="stepup-fields">
      <div class="pe-field">
        <label for=${this.ids.user}>Username</label>
        <input id=${this.ids.user} value=${username} required maxlength="64"
          autocomplete="username" autocapitalize="none" spellcheck=${false}
          onInput=${(e) => this.update({ username: e.currentTarget.value })} />
      </div>
      <${PasswordInput} id=${this.ids.pw} label="Password" value=${password}
        autocomplete="current-password" onInput=${(v) => this.update({ password: v })} />
      <div class="pe-field stepup-otp">
        <label for=${this.ids.otp}>Authenticator code</label>
        <input id=${this.ids.otp} value=${otp} inputmode="numeric" maxlength="8"
          autocomplete="one-time-code" disabled=${!enrolled}
          placeholder=${enrolled ? "123456" : "no authenticator"}
          aria-describedby=${`${this.ids.otp}-note`}
          onInput=${(e) => this.update({ otp: e.currentTarget.value })} />
        <p class="hint stepup-note" id=${`${this.ids.otp}-note`}>${enrolled
          ? "The 6 digits your authenticator app shows now — not the ones you signed in with."
          : "This account has no authenticator. Sign out and in again to set one up."}</p>
      </div>
    </div>`;
  }
}

/** The step-up as a form of its own: ``onConfirm(body)`` performs the act, and may throw. */
export class StepUp extends Component {
  constructor(props) {
    super(props);
    this.state = { value: { ...EMPTY }, attempt: 0, busy: false, error: null };
  }

  async submit(event) {
    event.preventDefault();
    this.setState({ busy: true, error: null });
    try {
      await this.props.onConfirm(stepupBody(this.state.value));
      this.setState({ busy: false });
    } catch (error) {
      this.setState({ busy: false, error: error.message });
    }
    this.setState({ value: { ...EMPTY }, attempt: this.state.attempt + 1 });
  }

  render({ title, action, consequence, secondFactor, onConfirm, onCancel, danger }, state) {
    const { value, attempt, busy, error } = state;
    const me = session();
    if (provider()) {
      return html`<div class="stepup panel-block" role="group" aria-label=${title}>
        <h4 class="stepup-title">${title}</h4>
        <p class="muted stepup-why">Confirm it is you (${me.user}): sign in with ${provider()} again, in the
          window this opens.${consequence ? ` ${consequence}` : ""}</p>
        <${ProviderWindow} name=${provider()} label=${action} danger=${danger} begin=${beginThere}
          onDone=${(flow) => onConfirm({ sso: flow })}>
          <button type="button" onClick=${onCancel}>Cancel</button>
        <//>
      </div>`;
    }
    return html`<form class="stepup panel-block" onSubmit=${(e) => this.submit(e)} autocomplete="off">
      <h4 class="stepup-title">${title}</h4>
      <p class="muted stepup-why">Confirm it is you${me ? ` (${me.user})` : ""}: your username and
        password again.${consequence ? ` ${consequence}` : ""}</p>
      <${StepUpFields} key=${attempt} secondFactor=${secondFactor}
        onChange=${(next) => this.setState({ value: next })} />
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      <div class="stepup-acts">
        <button type="submit" class=${danger ? "danger" : "primary"}
          disabled=${busy || !value.username || !value.password}>${busy ? "Checking…" : action}</button>
        <button type="button" onClick=${onCancel} disabled=${busy}>Cancel</button>
      </div>
    </form>`;
  }
}
