/* Signing in through the organization's identity provider (ADRs #570, #574).
 *
 * The card's first button when single sign-on is on. The server answers with the provider's
 * address; the browser leaves for it and comes back to `/`, signed in, or to `#/sso/<code>` — one
 * word of a closed set, which this file has a sentence for. The provider's own words never reach
 * the page: they are in the audit log, where an admin reads them.
 *
 * Two things are remembered across the trip, each in a cookie of a few minutes or hours (this
 * console keeps nothing in the browser's storage, ADR #172): the screen a link had opened, so a
 * case's address still opens the case; and that someone signed out here, so the next sign-in asks
 * for the credentials instead of taking whoever the provider remembers.
 */

import { html, Component } from "../core/dom.js";
import { post, failureText } from "../core/api.js";
import { readCookie, writeCookie } from "../core/theme.js";
import { Icon } from "../widgets/icons.js";

const WHERE = "ncn_return", LEFT = "ncn_signed_out";
const FEW_MINUTES = 900, A_SHIFT = 43200;
/** A screen's address, and never the sign-in's own: what may be opened again after signing in. */
const SCREEN = /^#\/(?!sso\/|reset\/)[\w/?&=.,:%-]{1,200}$/;

/** Why a sign-in through the provider did not happen: a sentence, and what to do about it. */
const REFUSALS = {
  expired: "That sign-in took too long, or was started in another browser. Try again.",
  refused: "The sign-in was refused there. If you did not cancel it, ask whoever manages it.",
  provider: "The sign-in did not work: something is wrong in how the two are set up. An admin finds the reason in the audit log.",
  unreachable: "The sign-in service did not answer. Try again in a moment.",
  invalid: "The answer that came back could not be trusted, so nobody was signed in. Try again.",
  username: "Your account there has no username this console can use. Ask an admin.",
  "second-factor": "This console needs a second factor. Set one up in your organization's account, then sign in again. If you used one, ask an admin.",
  conflict: "An account here already has your username, with its own password. An admin has to move it to single sign-on first.",
  disabled: "Your account here is switched off. Ask an admin.",
  "no-access": "You are signed in there, but none of your groups gives access here. Ask an admin.",
};

/** The refusal in `#/sso/<code>`, taken out of the address bar as it is read; "" otherwise. */
export function ssoRefusal() {
  const where = globalThis.location;
  const match = /^#\/sso\/([a-z-]{1,20})$/.exec((where && where.hash) || "");
  if (!match) return "";
  try { globalThis.history.replaceState(null, "", where.pathname + (where.search || "")); }
  catch { /* a harness without history */ }
  return Object.hasOwn(REFUSALS, match[1]) ? REFUSALS[match[1]] : REFUSALS.provider;
}

/** Someone signed out: the next sign-in asks who is there. */
export function signedOutHere() { writeCookie(LEFT, "1", A_SHIFT); }

/** Signed in: back to the screen the link had asked for, and nothing left to remember. */
export function backWhereItWas() {
  let asked = "";
  try { asked = decodeURIComponent(readCookie(WHERE) || ""); } catch { /* not one of ours */ }
  if (asked) writeCookie(WHERE, "", 0);
  if (readCookie(LEFT)) writeCookie(LEFT, "", 0);
  if (SCREEN.test(asked) && !globalThis.location.hash) globalThis.location.hash = asked;
}

export class SsoButton extends Component {
  constructor(props) {
    super(props);
    this.state = { busy: false };
  }

  async go() {
    this.setState({ busy: true });
    this.props.onProblem("");
    try {
      const { url } = await post("/api/login/sso", { again: readCookie(LEFT) === "1" }, { signingIn: true });
      const hash = globalThis.location.hash || "";
      if (SCREEN.test(hash)) writeCookie(WHERE, hash, FEW_MINUTES);
      globalThis.location.assign(url);
    } catch (error) {
      this.setState({ busy: false });
      this.props.onProblem(failureText(error, "The sign-in service did not answer. Try again in a moment."));
    }
  }

  render({ name }, { busy }) {
    return html`<button type="button" id="ssoBtn" class="primary sso-go" disabled=${busy} onClick=${() => this.go()}>
      <${Icon} name="shield" /> ${busy ? "One moment…" : `Sign in with ${name}`}</button>`;
  }
}
