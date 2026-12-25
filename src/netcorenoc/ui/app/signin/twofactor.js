/* The sign-in's second step (ADR #482), in the card the password was typed in (ADR #561).
 *
 * `step` is `POST /api/login`'s answer. An enrolled person sees six boxes and nothing else: the
 * sixth digit submits. The first time, the same card walks three short steps — **scan, keep the
 * recovery codes, enter a code** — one at a time, so the card is the same size on a phone and on a
 * wall, and nothing is below the fold.
 *
 * The recovery codes are kept before the first code is asked for, because this is the only screen
 * that will ever show them: "Next" waits until they were copied, saved or shown.
 */

import { html, Component, cx } from "../core/dom.js";
import { post, get, ApiError, failureText } from "../core/api.js";
import { Icon } from "../widgets/icons.js";
import { CodeInput, ManualKey, QrCode, RecoveryCodes } from "./codes.js";
import { CardHead } from "./recover.js";

const STAGES = [
  { id: "scan", icon: "smartphone", label: "Scan" },
  { id: "keep", icon: "key", label: "Recovery" },
  { id: "code", icon: "shield", label: "Code" },
];
const HEADS = {
  scan: ["Scan with your phone", "Google Authenticator, Authy, 1Password or any authenticator app."],
  keep: ["Keep your recovery codes", "Lost your phone? Each one signs you in once."],
  code: ["Enter the 6-digit code", "The one your app shows now."],
  verify: ["Enter your code", "The 6 digits in your authenticator app."],
  recovery: ["Use a recovery code", "One of those you kept. It works once."],
};

/** Where the person is: three marks, the ones behind ticked. */
function Stepper({ stage }) {
  return html`<ol class="tf-stepper" aria-label=${`Step ${stage + 1} of ${STAGES.length}`}>
    ${STAGES.map((step, i) => html`<li key=${step.id} aria-current=${i === stage ? "step" : null}
        class=${cx("tf-stage", i < stage && "is-done", i === stage && "is-now")}>
      <span class="tf-stage-mark"><${Icon} name=${i < stage ? "check" : step.icon} /></span>
      <span class="tf-stage-label">${step.label}</span></li>`)}
  </ol>`;
}

export class SecondStep extends Component {
  constructor(props) {
    super(props);
    this.state = { code: "", busy: false, error: "", stage: 0, kept: false, recovery: false };
  }

  /** What the card is asking for now: a stage of the first time, or a code. */
  asking() {
    if (this.props.step.second_factor === "enroll") return STAGES[this.state.stage].id;
    return this.state.recovery ? "recovery" : "verify";
  }

  to(stage) { this.setState({ stage, code: "", error: "" }); }

  /** The card's one button: the next step, or the code. */
  submit(event) {
    event.preventDefault();
    const asking = this.asking();
    if (asking === "scan" || (asking === "keep" && this.state.kept)) this.to(this.state.stage + 1);
    else if (asking !== "keep") this.send(this.state.code);
  }

  async send(given) {
    const { step, onSignedIn, onRestart } = this.props;
    const code = given.trim();
    if (this.state.busy) return;
    if (!code) { this.setState({ error: "Enter the code from your authenticator app." }); return; }
    this.setState({ busy: true, error: "" });
    try {
      const out = await post("/api/login/code", { challenge: step.challenge, code }, { signingIn: true });
      const me = await get("/api/me");
      onSignedIn({ ...me, user: me.user ?? out.user, role: me.role ?? out.role });
    } catch (error) {
      if (error instanceof ApiError && error.status === 410) {
        onRestart(failureText(error, "This sign-in has expired. Enter your password again."));
        return;
      }
      this.setState({ busy: false, code: "", error: error instanceof ApiError && error.status === 429
        ? "Too many wrong codes. Wait a moment and try again."
        : failureText(error, "That code was not accepted.") });
    }
  }

  back() {
    if (this.state.stage > 0) this.to(this.state.stage - 1);
    else this.props.onRestart("");
  }

  codeField(asking) {
    const { code, busy } = this.state;
    return html`<div class="tf-code">
      <label for="tfCode" class="visually-hidden">${asking === "recovery" ? "Recovery code" : "Authenticator code"}</label>
      <${CodeInput} key=${asking} id="tfCode" value=${code} disabled=${busy} recovery=${asking === "recovery"}
        autoFocus=${true} onInput=${(v) => this.setState({ code: v, error: "" })}
        onDone=${(v) => this.send(v)} />
    </div>`;
  }

  body(asking) {
    const enrol = this.props.step.enrollment;
    if (asking === "scan") {
      return html`<div class="tf-scan">
        <${QrCode} rows=${enrol.qr} label=${`QR code for ${enrol.issuer}: ${enrol.account}`} />
        <${ManualKey} secret=${enrol.secret} /></div>`;
    }
    if (asking === "keep") {
      return html`<${RecoveryCodes} codes=${enrol.recovery_codes} account=${enrol.account}
        onKept=${() => this.setState({ kept: true })} />`;
    }
    return this.codeField(asking);
  }

  render(_props, { busy, error, kept, stage }) {
    const asking = this.asking();
    const enrolling = this.props.step.second_factor === "enroll";
    const [title, hint] = HEADS[asking];
    const action = asking === "scan" ? "Next" : asking === "keep" ? "I've kept them"
      : busy ? "Checking…" : enrolling ? "Turn on and sign in" : "Sign in";
    return html`<form class=${cx("login-card tf-card", enrolling && "is-enrol")} data-asking=${asking}
        onSubmit=${(e) => this.submit(e)} autocomplete="off">
      <${CardHead} title=${title} hint=${hint} />
      ${enrolling ? html`<${Stepper} stage=${stage} />` : null}
      ${this.body(asking)}
      ${error ? html`<p class="err" role="alert" id="tfErr">${error}</p>` : null}
      <div class="tf-actions">
        <button type="button" class="btn-ghost" id="tfBack" onClick=${() => this.back()}>Back</button>
        <button type="submit" class="primary" id="tfBtn" disabled=${busy || (asking === "keep" && !kept)}>${action}</button>
      </div>
      ${enrolling ? null : html`<p class="login-foot"><button type="button" class="linkish" id="tfOther"
        onClick=${() => this.setState({ recovery: asking === "verify", code: "", error: "" })}>
        ${asking === "verify" ? "Lost your phone? Use a recovery code" : "Use the authenticator app"}</button></p>`}
    </form>`;
  }
}
