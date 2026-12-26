/* Sign-in, the forced first password change, two-factor (ADR #482), and recovery by email.
 *
 * ## One card (ADR #561)
 *
 * One card in the middle of the page, whatever the person is doing, and never taller than the
 * window: the password, then the code, then nothing. The network artwork (`/login-bg.svg`,
 * self-hosted, so `img-src 'self'` holds) is behind it. Each thing asked for is asked once — after
 * a right password the forced change shows who is signing in, not the two fields just typed.
 *
 * ## Through the organization first (ADRs #570, #574)
 *
 * With single sign-on, the card is one button and, under it, a link to the password form — for the
 * accounts that have one, or, when passwords are kept for emergencies, for the super admin alone.
 *
 * ## Two steps (ADR #482)
 *
 * A right password opens no session: `POST /api/login` answers with a challenge and the card turns
 * into the second step (`twofactor.js`). Only `POST /api/login/code` opens the session.
 *
 * A `must_change_password` principal cannot reach anything but the change itself — the server's
 * bootstrap gate (`api/perimeter.py`, `BOOTSTRAP_ALLOWED`) enforces that, and this screen agrees
 * with it. The forced change keeps its three affordances from `password.js` (V.2): a confirmation,
 * the server's length rule shown as it is typed, and reveal — a typo there is unrecoverable.
 *
 * The failure message stays deliberately uninformative — *"check your credentials"*, never
 * *"no such user"* — because distinguishing the two is a username oracle. The recovery request
 * answers in the server's one sentence for the same reason.
 *
 * ADR #551: an account with no recovery address is asked for one — required of an admin
 * (`recovery_email: "required"`), offered to anyone else. It is the person's own address, where a
 * reset link goes, never the appliance's sender in Settings → Email.
 */

import { html, Component } from "../core/dom.js";
import { post, get, ApiError, failureText } from "../core/api.js";
import { setPasswordPolicy } from "../core/session.js";
import { PasswordInput, PasswordMeter, pairProblem } from "./password.js";
import { CardHead, ForgotForm, ResetForm, resetToken } from "./recover.js";
import { Icon } from "../widgets/icons.js";
import { SecondStep } from "./twofactor.js";
import { SsoButton, ssoRefusal } from "./sso.js";

export class Login extends Component {
  constructor(props) {
    super(props);
    const token = props.mustChange ? null : resetToken();
    const refused = props.mustChange ? "" : ssoRefusal();
    this.state = {
      username: "", password: "", newPassword: "", confirmPassword: "",
      // `known`: the username and password were just accepted, so the forced change asks neither.
      mustChange: !!props.mustChange, known: false, error: refused, notice: "", busy: false, email: "", askEmail: null,
      mode: token ? "reset" : "signin", token, recovery: false, second: null,
      // `asked`: the server said how people sign in here; until then the card is only its heading,
      // so nobody starts typing in a form that is about to go.
      asked: !!props.mustChange, sso: null, byPassword: false,
    };
    this.submit = this.submit.bind(this);
  }

  async componentDidMount() {
    // Nothing about any account; a failure simply leaves the password form alone.
    let options = {};
    try { options = await get("/api/login/options"); } catch { /* neither is offered */ }
    this.setState({ asked: true, recovery: !!options.recovery, sso: options.sso || null });
  }

  componentDidUpdate(_props, before) {
    const { known, asked, byPassword } = this.state;
    if (known && !before.known) globalThis.document.getElementById("lp2")?.focus?.();
    else if (asked !== before.asked || byPassword !== before.byPassword) {
      globalThis.document.getElementById("lu")?.focus?.();
    }
  }

  async submit(event) {
    event.preventDefault();
    if (this.state.busy) return;
    // The mismatch is caught HERE, before anything is sent: the server never sees the second entry.
    if (this.state.mustChange) {
      const problem = pairProblem(this.state.newPassword, this.state.confirmPassword);
      if (problem) { this.setState({ error: problem }); return; }
    }
    this.setState({ busy: true, error: "", notice: "" });
    const body = { username: this.state.username, password: this.state.password };
    if (this.state.mustChange) body.new_password = this.state.newPassword;
    if (this.state.mustChange && this.state.askEmail && this.state.email.trim()) body.email = this.state.email.trim();
    try {
      const out = await post("/api/login", body, { signingIn: true });
      if (out.must_change_password) {
        // The policy travels with the demand: there is no session yet to ask /api/me for.
        setPasswordPolicy(out.password_policy);
        this.setState({ mustChange: true, known: true, busy: false, askEmail: out.recovery_email || null });
        return;
      }
      // ADR #482: a right password opens no session — the second step does. A forced change is
      // already made at this point, so "Back" returns to an ordinary sign-in with the new one.
      this.setState({ busy: false, second: out, mustChange: false, known: false,
        newPassword: "", confirmPassword: "" });
    } catch (error) {
      this.setState({ busy: false, error: this.refusal(error) });
    }
  }

  refusal(error) {
    if (error instanceof ApiError && error.status === 400 && this.state.mustChange) {
      return failureText(error, "That new password was not accepted.");
    }
    // ADR #574: the password was right, and passwords are for emergencies here.
    if (error instanceof ApiError && error.status === 403) return failureText(error);
    return error instanceof ApiError && error.status === 429
      ? "Too many attempts. Wait a moment and try again."
      : "Sign-in failed. Check your credentials.";
  }

  /** From recovery to the password form, which is what a reset password is for. */
  back(notice = "") { this.setState({ mode: "signin", token: null, error: "", notice, byPassword: true }); }

  /** Back to the username and password: a new challenge, or another person, needs both again. */
  restart(notice = "") {
    this.setState({ second: null, mustChange: false, known: false, password: "", newPassword: "",
      confirmPassword: "", busy: false, error: "", notice });
  }

  signedIn(me) {
    this.setState({ second: null, password: "" });
    this.props.onSignedIn(me);
  }

  /** Who is signing in: the two fields, or the name once they were accepted. */
  who() {
    const { username, password, known, mustChange } = this.state;
    if (known) {
      // The hidden field is for the password manager: it files the new password under this name.
      return html`<p class="login-who"><${Icon} name="account" /><b>${username}</b>
        <button type="button" class="linkish" onClick=${() => this.restart()}>Not you?</button>
        <input class="visually-hidden" type="text" autocomplete="username" value=${username} readonly=${true}
          tabindex="-1" aria-hidden="true" /></p>`;
    }
    return html`<div class="login-field">
        <label for="lu">Username</label>
        <input id="lu" name="username" autocomplete="username" autocapitalize="none" spellcheck=${false}
          value=${username} onInput=${(e) => this.setState({ username: e.target.value })} />
      </div>
      <${PasswordInput} id="lp" label=${mustChange ? "Current password" : "Password"}
        autocomplete="current-password" value=${password} onInput=${(v) => this.setState({ password: v })} />`;
  }

  /** The forced change: a new password twice, and a recovery address where one is missing. */
  change() {
    const { newPassword, confirmPassword, askEmail, email } = this.state;
    return html`
      <div class="login-new">
        <${PasswordInput} id="lp2" label="New password" autocomplete="new-password"
          describedBy="lp2-meter" value=${newPassword} onInput=${(v) => this.setState({ newPassword: v })} />
        <${PasswordMeter} id="lp2-meter" value=${newPassword} />
      </div>
      <${PasswordInput} id="lp3" label="New password again" autocomplete="new-password"
        value=${confirmPassword} onInput=${(v) => this.setState({ confirmPassword: v })} />
      ${askEmail ? html`<div class="login-field">
        <label for="le">Your recovery email${askEmail === "required" ? "" : " (optional)"}</label>
        <input id="le" name="email" type="email" autocomplete="email" autocapitalize="none" spellcheck=${false}
          required=${askEmail === "required"} placeholder="you@example.com" value=${email}
          title="Where a reset link goes if you lose this password"
          onInput=${(e) => this.setState({ email: e.target.value })} /></div>` : null}`;
  }

  /** Single sign-on's card: the one button, and the way to the password form. */
  through() {
    const { sso, error, notice } = this.state;
    return html`<div class="login-card">
      <${CardHead} title="Sign in" />
      ${notice ? html`<p class="ok-note" role="status">${notice}</p>` : null}
      <${SsoButton} name=${sso.name} onProblem=${(text) => this.setState({ error: text, notice: "" })} />
      ${error ? html`<p class="err" id="loginErr" role="alert">${error}</p>` : null}
      <p class="login-foot"><button type="button" class="linkish" id="byPassword"
        onClick=${() => this.setState({ byPassword: true, error: "", notice: "" })}>
        ${sso.passwords === "emergency" ? "Emergency access" : "Sign in with a password"}</button></p>
    </div>`;
  }

  /** Under the password form: a forgotten password, and the way back to single sign-on. */
  foot() {
    const { recovery, sso } = this.state;
    return html`<p class="login-foot">${recovery
      ? html`<button type="button" class="linkish" id="forgotBtn"
          onClick=${() => this.setState({ mode: "forgot", error: "", notice: "" })}>Forgot your password?</button>`
      : sso ? null : html`<span class="muted">Forgot your password? Ask an admin.</span>`}
      ${sso ? html`<button type="button" class="linkish" id="bySso"
        onClick=${() => this.setState({ byPassword: false, password: "", error: "", notice: "" })}>
        Sign in with ${sso.name}</button>` : null}</p>`;
  }

  card() {
    const { mode, token, mustChange, error, notice, busy, second, asked, sso, byPassword } = this.state;
    if (mode === "forgot") return html`<${ForgotForm} onBack=${(n) => this.back(n)} />`;
    if (mode === "reset") return html`<${ResetForm} token=${token} onBack=${(n) => this.back(n)} />`;
    if (second) {
      return html`<${SecondStep} step=${second} onSignedIn=${(me) => this.signedIn(me)}
        onRestart=${(n) => this.restart(n)} />`;
    }
    if (!asked) return html`<div class="login-card" aria-busy="true"><${CardHead} title="Sign in" /></div>`;
    if (sso && !byPassword && !mustChange) return this.through();
    const emergency = sso && sso.passwords === "emergency";
    return html`<form class="login-card" onSubmit=${this.submit}>
      <${CardHead} title=${mustChange ? "Choose your password" : emergency ? "Emergency access" : "Sign in"}
        hint=${mustChange ? "Yours from now on."
          : emergency ? `The super admin's, for when ${sso.name} does not answer. Every admin is told.` : null} />
      ${notice ? html`<p class="ok-note" role="status">${notice}</p>` : null}
      <div class="login-fields">
        ${this.who()}
        ${mustChange ? this.change() : null}
      </div>
      ${error ? html`<p class="err" id="loginErr" role="alert">${error}</p>` : null}
      <button type="submit" id="loginBtn" class="primary" disabled=${busy}>
        ${busy ? "One moment…" : mustChange ? "Set password" : "Sign in"}</button>
      ${mustChange ? null : this.foot()}
    </form>`;
  }

  render() {
    return html`<div id="login" class="login"><div class="login-panel">${this.card()}</div></div>`;
  }
}
