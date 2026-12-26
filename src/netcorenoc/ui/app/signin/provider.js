/* A window at the identity provider, and the wait for how it ended (ADR #573).
 *
 * Used to confirm an act (`stepup.js`) and to test a configuration (Settings → Single sign-on).
 * The window is opened **in the click**, blank, and led to the provider once the server gives its
 * address: a browser blocks one opened later. It holds no way back to this page (`opener` is cut
 * first), so what the provider serves cannot move the console somewhere else.
 *
 * Whether the window is still open says nothing — a provider's page may cut the tie from its side
 * too, and then it reads as closed. So the outcome is asked of the server, which knows it.
 */

import { html, Component } from "../core/dom.js";
import { post, ApiError, failureText } from "../core/api.js";
import { Icon } from "../widgets/icons.js";

const EVERY_MS = 1000;
const LOOKS = "popup,width=520,height=720";

/** What a refused confirmation means to the person who just tried; the rest is the server's text. */
const REFUSED = {
  mismatch: "Someone else signed in there. Confirm with your own account.",
  "not-fresh": "The provider let you through without asking for your credentials, so it proves nothing. An admin sets it to ask again.",
  "second-factor": "The provider did not say a second factor was used. Set one up in your account there.",
  refused: "The sign-in was refused there.",
};

function opened(url) {
  const page = globalThis.open(url || "about:blank", "_blank", LOOKS);
  if (page) { try { page.opener = null; } catch { /* already another site's */ } }
  return page;
}

/**
 * `begin()` answers `{ url, flow }`; `onDone(flow, outcome)` runs once the provider vouched.
 * `children` sit beside the button, for a Cancel.
 */
export class ProviderWindow extends Component {
  constructor(props) {
    super(props);
    this.state = { url: null, blocked: false, busy: false, error: "" };
  }

  componentWillUnmount() { this.stop(); }

  stop() {
    this.run = null;
    clearTimeout(this.timer);
    try { if (this.page) this.page.close(); } catch { /* another site's by now */ }
    this.page = null;
  }

  end(patch) {
    this.stop();
    this.setState({ url: null, blocked: false, busy: false, error: "", ...patch });
  }

  async start() {
    this.stop();
    const run = this.run = {};
    this.page = opened();
    this.setState({ busy: true, error: "", url: null, blocked: !this.page });
    try {
      const { url, flow } = await this.props.begin();
      if (this.run !== run) return;
      if (this.page) this.page.location.replace(url);
      this.setState({ url });
      this.wait(run, flow);
    } catch (error) {
      if (this.run === run) this.end({ error: failureText(error) });
    }
  }

  wait(run, flow) {
    this.timer = setTimeout(async () => {
      let out = { status: "waiting" };
      try {
        out = await post("/api/me/sso/flow", { flow });
      } catch (error) {
        // The network's own hiccup is not an answer; the server's refusal is.
        if (error instanceof ApiError) out = { status: "refused", detail: failureText(error) };
      }
      if (this.run !== run) return;
      if (out.status === "waiting") this.wait(run, flow);
      else if (out.status === "refused") {
        this.end({ error: this.props.explain ? this.props.explain(out) : REFUSED[out.code] || out.detail });
      } else {
        this.stop();
        try { await this.props.onDone(flow, out); this.end({}); }
        catch (error) { this.end({ error: failureText(error) }); }
      }
    }, EVERY_MS);
  }

  render({ label, name, danger, disabled, children }, { url, blocked, busy, error }) {
    return html`<div class="pw-window">
      <div class="stepup-acts">
        <button type="button" class=${danger ? "danger" : "primary"} disabled=${disabled || busy}
          onClick=${() => this.start()}><${Icon} name="external" /> ${busy ? `Waiting for ${name}…` : label}</button>
        ${children}
      </div>
      ${url ? html`<p class="muted" role="status">${blocked ? "Your browser blocked the window." : "Finish in the window that opened."}${" "}
        <button type="button" class="linkish" onClick=${() => { this.page = opened(url); this.setState({ blocked: !this.page }); }}>
          ${blocked ? "Open it" : "Open it again"}</button> · <button type="button" class="linkish"
          onClick=${() => this.end({})}>Stop waiting</button></p>` : null}
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
    </div>`;
  }
}
