/* A broker's administration: switch it off, give its proxy a new token, remove it (ADR #511).
 *
 * Laid out as the "danger zone" large consoles keep at the foot of a record — one row per act, what
 * it does in a sentence, the button at the row's end. The two acts that cannot be taken back ask
 * twice: first the question in plain words ("Remove the broker X?"), then the person's username,
 * password and authenticator code (`stepup.js`), which the server checks before it acts and
 * records in the audit log either way. Only an admin with every broker reaches this (a limited
 * admin has no `brokers.write`, ADR #508).
 *
 * Removing is offered only while the broker holds nothing; otherwise the row says what it holds and
 * offers switching it off, which keeps its map and its situations readable.
 */

import { html, Component } from "../../../core/dom.js";
import { post } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { session } from "../../../core/session.js";
import { count } from "../../../core/format.js";
import { StepUp } from "../../../signin/stepup.js";

/** What switching a broker off does to its traps, by how they arrive. */
const OFF = {
  port: "Its port closes while it is off; its map and situations stay readable.",
  proxy: "Its proxy keeps the traps on its own disk until it is switched on again.",
  cidr: "Its ranges go to the Default broker while it is off; its history stays.",
};

/** ``3 elements · 1 situation`` — what a broker holds, or null when nothing. */
function holds(history) {
  const parts = Object.entries(history || {}).filter(([, n]) => n > 0)
    .map(([k, n]) => `${count(n)} ${n === 1 ? k.slice(0, -1) : k}`);
  return parts.length ? parts.join(" · ") : null;
}

const enrolment = () => ((session() || {}).twoFactor || {}).enrolled ? "enrolled" : "not-enrolled";

export class BrokerAdmin extends Component {
  constructor(props) {
    super(props);
    this.state = { asking: null, confirming: null };
  }

  /** The question, then the step-up: ``asking`` is the act whose question shows. */
  question(b, act) {
    const remove = act === "remove";
    return html`<div class="brk-ask" role="alertdialog" aria-labelledby="brk-ask-q">
      <p id="brk-ask-q" class="brk-ask-q"><${Icon} name="warn" />
        <b>${remove ? `Remove the broker “${b.name}”?` : `Issue a new token for “${b.name}”?`}</b></p>
      <p class="muted">${remove
        ? "It is removed for good: it leaves the sidebar and the lists, and its name and port are free for a new broker. The audit log keeps who removed it and when."
        : "The current token stops at once — even a proxy switched back on later, or a batch it kept on disk, is refused with it. Its proxy forwards nothing until it is given the new one."}</p>
      <div class="brk-ask-acts">
        <button type="button" class="danger" onClick=${() => this.setState({ asking: null, confirming: act })}>
          ${remove ? "Yes, remove it" : "Yes, issue a new token"}</button>
        <button type="button" onClick=${() => this.setState({ asking: null })}>Cancel</button>
      </div>
    </div>`;
  }

  stepUp(b, act) {
    const remove = act === "remove";
    return html`<${StepUp} danger=${remove} secondFactor=${enrolment()}
      title=${remove ? `Confirm: remove “${b.name}”` : `Confirm: a new token for “${b.name}”`}
      action=${remove ? "Remove the broker" : "Issue the new token"}
      consequence=${remove ? "Then the broker is removed." : "Then the old token stops."}
      onCancel=${() => this.setState({ confirming: null })}
      onConfirm=${async (stepup) => {
        const out = remove ? await post(`/api/brokers/${b.id}/delete`, { stepup })
          : await post(`/api/brokers/${b.id}/token`, { stepup });
        this.setState({ confirming: null });
        this.props.onDone(act, out);
      }} />`;
  }

  render({ broker: b, busy, onSwitch }, { asking, confirming }) {
    const held = holds(b.history);
    const row = (act, label, note, extra = {}) => html`<div class="brk-admin-row">
      <div class="brk-admin-text"><b>${label}</b><span class="muted">${note}</span></div>
      <button type="button" class=${extra.danger ? "danger" : ""} disabled=${Boolean(busy) || extra.disabled}
        onClick=${extra.onClick || (() => this.setState({ asking: act, confirming: null }))}>${extra.button || label}</button>
    </div>`;
    return html`<section class="panel-block brk-admin" aria-labelledby="brk-admin-h">
      <h3 id="brk-admin-h"><${Icon} name="shield" /> Administer</h3>
      ${row("switch", b.enabled ? "Switch off" : "Switch on", b.enabled ? OFF[b.intake] : "It takes its traps again.",
        { onClick: onSwitch })}
      ${b.intake === "proxy" ? row("token", "Issue a new token",
        `The current token${b.proxy_token_hint ? ` (…${b.proxy_token_hint})` : ""} stops at once; you confirm with your password and authenticator code.`,
        { button: "New token…" }) : null}
      ${asking === "token" ? this.question(b, "token") : null}
      ${confirming === "token" ? this.stepUp(b, "token") : null}
      <div class="brk-danger">
        ${row("remove", "Remove this broker", held
          ? `It holds ${held}: switch it off instead, so its history stays readable.`
          : "Only while it holds nothing. You confirm with your password and authenticator code.",
          { danger: true, disabled: Boolean(held), button: "Remove…" })}
        ${asking === "remove" ? this.question(b, "remove") : null}
        ${confirming === "remove" ? this.stepUp(b, "remove") : null}
      </div>
    </section>`;
  }
}
