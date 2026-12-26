/* Provisioning (ADR #572): the provider creates, changes and switches off the people here itself,
 * over SCIM 2.0 — so someone who leaves the company loses this console at once, and not at their
 * next sign-in. An address and a token to paste there; the token is shown once. Stopping it asks
 * nothing: the off switch is the one that must be reached.
 */

import { html, Component } from "../../../core/dom.js";
import { post, del, failureText } from "../../../core/api.js";
import { session } from "../../../core/session.js";
import { plural, relative, timeTitle } from "../../../core/format.js";
import { CopyButton } from "../../../widgets/copy.js";
import { StepUp } from "../../../signin/stepup.js";
import { SetCard, SetRow } from "./setrows.js";

const enrolment = () => ((session() || {}).twoFactor || {}).enrolled ? "enrolled" : "not-enrolled";

/** An address to paste at the provider. */
export function CopyLine({ label, value }) {
  return html`<div class="sso-copy"><span class="muted">${label}</span>
    <code class="mono">${value}</code><${CopyButton} text=${value} what=${label} /></div>`;
}

export class Provisioning extends Component {
  constructor(props) {
    super(props);
    this.state = { asking: false, token: null, error: null };
  }

  async issue(stepup) {
    const { token } = await post("/api/sso/scim-token", { stepup });
    this.setState({ asking: false, token, error: null });
    this.props.onChanged();
  }

  async stop() {
    try {
      await del("/api/sso/scim-token");
      this.setState({ token: null, error: null });
      this.props.onChanged();
    } catch (error) {
      this.setState({ error: failureText(error) });
    }
  }

  render({ data, writable }, { asking, token, error }) {
    const { scim, pushed_groups: groups } = data;
    return html`<${SetCard} id="sso-scim" title="Provisioning"
        note="The provider creates people here, moves them between groups and switches them off, without waiting for a sign-in (SCIM 2.0).">
      <${SetRow} label="Address" help="With the token below, sent as a bearer token.">
        <div class="set-wide"><${CopyLine} label="SCIM address" value=${data.public_url.replace(/\/+$/, "") + data.paths.scim} /></div>
      <//>
      <${SetRow} label="Token" help=${scim.token_set ? html`Made <span title=${timeTitle(scim.since)}>${relative(scim.since)}</span>.` : "None: nothing is provisioned."}>
        ${token ? html`<div class="token-issued set-wide" role="status"><p><b>Paste it at the provider now.</b> It will not be shown again.</p>
            <div class="token-value"><input readonly value=${token} aria-label="Provisioning token" autocomplete="off"
              onFocus=${(e) => e.currentTarget.select()} /><${CopyButton} text=${token} primary=${true} /></div></div>`
          : asking || !writable ? null : html`<div class="set-pair">
            <button type="button" onClick=${() => this.setState({ asking: true })}>${scim.token_set ? "Replace it…" : "Make a token…"}</button>
            ${scim.token_set ? html`<button type="button" class="warn" onClick=${() => this.stop()}>Stop provisioning</button>` : null}</div>`}
        ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      <//>
      ${asking ? html`<div class="sso-ways"><${StepUp} secondFactor=${enrolment()} title="Confirm: a provisioning token" action="Make the token"
        consequence=${scim.token_set ? "The one before stops at once." : ""}
        onCancel=${() => this.setState({ asking: false })} onConfirm=${(s) => this.issue(s)} /></div>` : null}
      ${groups.length ? html`<${SetRow} label="Groups provisioned"><ul class="set-chips">${groups.map((g) => html`<li key=${g.name}>
        ${g.name} · ${plural(g.members, "person", "people")}</li>`)}</ul><//>` : null}
    <//>`;
  }
}
