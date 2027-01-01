/* One case, as a Salesforce case record (ADRs #459-#461, #468).
 *
 * Top to bottom, the order a NOC engineer reads a case in: the record's header — what it is and
 * what can be done now; its highlights (priority, status, level, who holds it, since when); the
 * status path the handbook draws (pending assignment → working → pending → validate resolution →
 * resolved → closed) with the step it is on and what that step asks of the NOC; then the work —
 * the feed, the customer update, its history in the queue — beside its milestones, who holds it
 * among the agents, and the situation it is about.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { can } from "../../../core/session.js";
import { age, relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { NotOpened } from "../../../widgets/widgets.js";
import { Avatar, PersonLink } from "../../../widgets/avatar.js";
import { Clock, Priority, span } from "./caseclock.js";
import { CaseForm } from "./caseform.js";
import { PendForm, ResolveForm } from "./caseacts.js";
import { CaseFeed } from "./casefeed.js";
import { Milestones } from "./casemilestones.js";
import { Assignment, MoveForm } from "./caseassign.js";
import { CaseTickets } from "./casetickets.js";
import { CaseCircuits } from "./casecircuits.js";
import { CaseImpact } from "./caseimpact.js";
import { Measurements } from "./casereadings.js";
import { CaseFiles } from "../files/casefiles.js";
import { DeviceLog } from "../../../widgets/devicelog.js";

const PATH = [
  ["queue", "Pending assignment"], ["working", "Working"], ["pending", "Pending"],
  ["validate", "Validate resolution"], ["resolved", "Resolved"], ["closed", "Closed"],
];
/** How often an open case is read again. Five seconds (ADR #479): an agent works a case in a handful
 * of tool calls a few seconds apart, and at fifteen its posts arrived in bursts the reader waited on. */
const REFRESH_MS = 5000;

/** What the step the case is on asks of the NOC — Salesforce's guidance, in the handbook's words. */
/** Why no workflow button shows: said as the reason, not as a lock the reader does not have. */
function idle(c) {
  if (c.erased_at) return "Closed, and its records erased.";
  if (c.frozen || c.super_state === "closed") return "Closed: nothing more to do.";
  if (c.super_state === "resolved") return "Resolved: nothing more to do.";
  if (c.owner && !c.owner.you) return `Owned by ${c.owner.name}.`;
  return can("cases.work") ? "Nothing to act on now." : "Read-only for you.";
}

function guidance(c) {
  const take = c.clocks && c.clocks.take;
  if (c.status === "auto") return "Automated checks are running a playbook on it before the queue.";
  // ADR #478: a case waiting on the NOC's own access to a device returns the moment it is given.
  if (c.status === "pending_connectivity" || c.status === "pending_device_access") {
    return "The NOC cannot reach its device yet; the restore clock is paused. It returns to its agent the "
      + "moment a credential for the device is switched on for agents (Secrets), at its next update, or when someone posts.";
  }
  // ADR #601: taken to be confirmed, it is worked, and what is left to do is the same.
  const over = c.situation && c.situation.status === "resolved";
  if (c.erased_at) return `What was written in it was erased ${relative(c.erased_at)}, as its customer asks. Its dates and outages stay.`;
  return {
    queue: `Take it${take ? ` within ${span(take.target_s)} of entering the queue` : ""}: the take is the NOC's first promise.`,
    working: "Fill the customer update within 30 minutes of the take, and say when the next one comes.",
    pending: "Waiting on someone outside the NOC; the restore clock is paused. It returns to the queue at its next update — sooner if someone posts.",
    validate: "Its alarms cleared. Confirm the service is restored, then resolve it.",
    resolved: "It closes in a day. A new alarm there is a new situation.",
    closed: "Closed: frozen as the record of what happened.",
  }[over && c.super_state === "working" ? "validate" : c.super_state] || "";
}

function StatusPath({ c, now }) {
  const at = c.super_state;
  const here = PATH.findIndex(([id]) => id === at);
  return html`<div class="path-block">
    <ol class="case-path" aria-label="Status path">
      ${PATH.map(([id, label], i) => html`<li key=${id}
        class=${cx("case-step", i < here && "done", i === here && "here")}
        aria-current=${i === here ? "step" : null}>
        ${i < here ? html`<${Icon} name="check" />` : null}
        <span>${id === "queue" && c.status === "auto" ? "Automated checks" : label}</span>
      </li>`)}
    </ol>
    <p class="path-guide"><b>${c.status_label}</b> <span class="muted">for ${age(c.status_at, now)}.</span>${" "}${guidance(c)}</p>
  </div>`;
}

export class CaseDetail extends Component {
  constructor(props) {
    super(props);
    this.state = { c: null, error: null, mode: null, busy: false, note: null, tab: "feed",
      now: Date.now() / 1000, readAt: 0, asked: 0, reading: false };
  }

  componentDidMount() {
    this.read();
    this.poll = setInterval(() => this.read(), REFRESH_MS);
    this.tick = setInterval(() => this.setState({ now: Date.now() / 1000 }), 1000);
  }

  componentWillUnmount() { clearInterval(this.poll); clearInterval(this.tick); }

  async read() {
    try {
      const c = await get(`/api/noc/cases/${this.props.id}`);
      this.setState({ c, error: null, now: Date.now() / 1000, readAt: Date.now() / 1000 });
    } catch (error) {
      this.setState({ error: error.message });
    }
  }

  /** ADR #596: the whole case read again because somebody asked — its feed and numbers with it. */
  async refresh() {
    this.setState({ reading: true, asked: this.state.asked + 1 });
    await this.read();
    this.setState({ reading: false });
  }

  /** A form keeps the case as it was when it opened: the page goes on being read beside it, and
   * what somebody else changed meanwhile is still a collision the server answers, not a silence. */
  open(mode) { this.setState({ mode, held: this.state.c }); }

  done(c) {
    this.setState({ c, mode: null, busy: false, note: null });
    this.props.onChanged();
  }

  async act(write) {
    this.setState({ busy: true, note: null });
    try {
      this.done(await write());
    } catch (error) {
      this.setState({ busy: false, note: error.message });
    }
  }

  actions(c) {
    const { busy } = this.state;
    // The server lists what this reader may do (`actions`); `can` is the console's own floor.
    const has = (a) => can("cases.work") && c.actions.includes(a);
    const worked = ["take", "pend", "resolve", "release"].some(has);
    return html`<div class="record-actions">
      ${has("take") ? html`<button type="button" class="primary" disabled=${busy}
        onClick=${() => this.act(() => post(`/api/noc/cases/${c.id}/take`, {}))}>${!c.owner ? "Take" : c.owner.you ? "Resume work"
          : "Take it over"}</button>` : null}
      ${has("pend") ? html`<button type="button" disabled=${busy}
        onClick=${() => this.open("pend")}>Set pending…</button>` : null}
      ${has("resolve") ? html`<button type="button" disabled=${busy}
        onClick=${() => this.open("resolve")}>Resolve…</button>` : null}
      ${has("release") ? html`<button type="button" disabled=${busy}
        onClick=${() => this.act(() => post(`/api/noc/cases/${c.id}/release`, { note: "" }))}>Back to the queue</button>` : null}
      ${!worked ? html`<span class="muted">${idle(c)}</span>` : null}
      <button type="button" class=${cx("case-refresh", this.state.reading && "on")} disabled=${this.state.reading}
        aria-label="Refresh this case" title=${`Refresh — read ${relative(this.state.readAt)}`}
        onClick=${() => this.refresh()}><${Icon} name="refresh" /></button>
    </div>`;
  }

  highlights(c) {
    return html`<dl class="highlights">
      <div><dt>Priority</dt><dd><${Priority} priority=${c.priority} label=${c.priority_label} />
        ${c.priority_auto ? html`<span class="muted hl-note">from the Broker</span>` : null}</dd></div>
      <div><dt>Status</dt><dd><span class=${cx("case-status", `case-${c.super_state}`)}>${c.status_label}</span></dd></div>
      <div><dt>Level</dt><dd>${c.agent || c.with_people ? c.level_label : "—"}</dd></div>
      <div><dt>Owner</dt><dd>${c.owner ? html`${c.owner.kind === "person" ? html`<${PersonLink} id=${c.owner.user_id}
        label=${c.owner.name}><${Avatar} id=${c.owner.user_id}
        digest=${c.owner.avatar} name=${c.owner.name} username=${c.owner.name} size=${22} /></${PersonLink}>` : null}
        ${c.owner.name}${c.owner.you ? " (you)" : ""}` : html`<span class="muted">Nobody has taken it</span>`}</dd></div>
      <div><dt>Opened</dt><dd title=${timeTitle(c.opened_at)}>${relative(c.opened_at)}</dd></div>
      <div><dt>Take</dt><dd><${Clock} clock=${c.clocks && c.clocks.take} now=${this.state.now} label="Take" /></dd></div>
    </dl>`;
  }

  history(c) {
    if (!c.cycles || !c.cycles.length) return html`<p class="muted">It has not been in the NOC queue yet.</p>`;
    return html`<div class="table-scroll"><table class="data compact-table">
      <caption class="visually-hidden">Each time the case entered the NOC queue</caption>
      <thead><tr><th scope="col">Why</th><th scope="col">Entered</th>
        <th scope="col">Take</th><th scope="col">Customer update</th></tr></thead>
      <tbody>${c.cycles.map((y, i) => html`<tr key=${i}>
        <td>${y.reason_label}</td><td title=${timeTitle(y.entered_at)}>${relative(y.entered_at)}</td>
        <td><${Clock} clock=${y.take} now=${this.state.now} /></td>
        <td><${Clock} clock=${y.document} now=${this.state.now} /></td>
      </tr>`)}</tbody></table></div>`;
  }

  main(c, catalogue) {
    const { tab } = this.state;
    const edit = can("cases.work") && c.actions.includes("edit");
    const tabs = [["feed", "Feed"], ["files", `Files (${c.files || 0})`], ["update", "Customer update"], ["history", `In the queue (${(c.cycles || []).length})`]];
    return html`<section class="record-main">
      <div class="tabs-line" role="tablist" aria-label="The case">
        ${tabs.map(([id, label]) => html`<button type="button" role="tab" key=${id}
          aria-selected=${tab === id} class=${cx("tab-line", tab === id && "on")}
          onClick=${() => this.setState({ tab: id })}>${label}</button>`)}
      </div>
      ${tab === "feed" ? html`<${CaseFeed} id=${c.id} version=${c.version} newest=${c.newest_post} files=${c.files} asked=${this.state.asked}
        running=${c.running} erased=${c.erased_at} canRun=${c.actions.includes("run")} now=${this.state.now} onRequeued=${() => this.read()} />` : null}
      ${tab === "files" && can("cases.work") ? html`<${DeviceLog} from=${`/api/noc/cases/${c.id}/log`} device=${true}
        version=${this.state.asked} title="What its devices logged" />` : null}
      ${tab === "files" ? html`<${CaseFiles} sid=${c.id} version=${`${c.newest_post}/${c.files}`} asked=${this.state.asked}
        frozen=${c.frozen} onChanged=${() => this.read()} />` : null}
      ${tab === "update" ? html`<div class="case-update">
        ${edit && c.missing.length ? html`<p class="hint">Still to fill before it can wait on
          someone: ${c.missing.map((m) => (catalogue.fields[m] ? catalogue.fields[m].label : "Next update")).join(", ")}.</p>` : null}
        <${CaseForm} c=${c} editable=${edit} fields=${catalogue.fields}
          priorities=${catalogue.priorities} cadence=${catalogue.targets && catalogue.targets.update_cadence_s}
          onSaved=${(x) => this.done(x)} onSent=${() => this.read()} />
      </div>` : null}
      ${tab === "history" ? this.history(c) : null}
    </section>`;
  }

  side(c, now) {
    const s = c.situation;
    return html`<aside class="record-side">
      <${Milestones} c=${c} now=${now} />
      <${CaseImpact} sid=${c.id} asked=${this.state.asked} frozen=${c.frozen}
        onFound=${(found) => this.setState({ reached: found.circuits })} />
      <${Measurements} sid=${c.id} newest=${c.newest_post} asked=${this.state.asked} />
      <${Assignment} c=${c} onMode=${(mode) => this.open(mode)} />
      <${CaseTickets} c=${c} onChanged=${(desks) => this.setState({ c: { ...this.state.c, desks } })} />
      <${CaseCircuits} c=${c} reached=${this.state.reached} onChanged=${(sla) => this.setState({ c: { ...this.state.c, sla } })} />
      ${(c.organizations || []).some((o) => o.customer) ? html`<section class="panel-block" aria-label="Its customers">
        <h3>Its customers</h3>
        ${c.organizations.filter((o) => o.customer).map((o) => html`<p key=${o.id}><a class="tap"
          href=${`#/customers/${o.id}`}>${o.name}: instructions, work contacts, circuits →</a></p>`)}
      </section>` : null}
      <section class="panel-block" aria-label="The situation">
        <h3>The situation</h3>
        <p>${s.name || `Situation #${c.id}`}</p>
        <p class="muted">${`${s.members} alarm${s.members === 1 ? "" : "s"}${s.severity ? ` · ${s.severity} on the Broker` : ""} · ${s.status}`}</p>
        <a class="tap" href=${`#/situations/${c.id}`}>Its traps and elements on the Broker →</a>
      </section>
      ${c.resolution ? html`<section class="panel-block case-resolution">
        <h3>${c.resolution.how_label}</h3>
        <p><b>${c.resolution.cause_label}.</b> ${c.resolution.solution}</p>
        ${c.resolution.alarms_cleared ? html`<p class="hint">Its alarms were verified clear on the device and cleared.</p>` : null}
      </section>` : null}
    </aside>`;
  }

  render({ catalogue, onBack }, { c, error, mode, note, now, held }) {
    if (error && !c) return html`<${NotOpened} icon="cases" error=${error} list="All cases" onBack=${onBack} />`;
    if (!c) return html`<p class="muted">Opening the case…</p>`;
    const close = () => this.setState({ mode: null });
    return html`<article class="case-detail" aria-labelledby=${`case-${c.id}-heading`}>
      <button type="button" class="linkish" onClick=${onBack}>← Cases</button>
      <header class="record-head">
        <span class="record-icon"><${Icon} name="cases" /></span>
        <div class="record-title">
          <p class="record-kind">Case <span class="mono">#${c.id}</span>${c.customer ? html` · <a
            class="case-customer" href=${`#/customers/${c.customer.id}`}><${Icon} name="building" /> ${c.customer.name}</a>` : c.customers ? html` · <span class="muted">${c.customers} customers</span>` : null}${c.broker ? html`<span class="muted"> · broker ${c.broker.name}</span>` : null}</p>
          <h2 id=${`case-${c.id}-heading`}>${c.title || c.situation.name || "Untitled case"}</h2>
        </div>
        ${this.actions(c)}
      </header>
      ${this.highlights(c)}
      <${StatusPath} c=${c} now=${now} />
      ${c.frozen && !c.erased_at ? html`<p class="frozen-banner" role="status"><${Icon} name="lock" />
        <span><b>Closed — kept as it was.</b> Nothing more can be posted, sent or changed on this
        case; it stays here, and in the database, as the record of what happened.</span></p>` : null}
      ${note || error ? html`<p class="err" role="alert">${note || error}</p>` : null}
      ${mode === "pend" ? html`<${PendForm} c=${held} pending=${catalogue.pending} targets=${catalogue.targets}
        statuses=${catalogue.statuses} fields=${catalogue.fields} onDone=${(x) => this.done(x)}
        onCancel=${close} />` : null}
      ${mode === "resolve" ? html`<${ResolveForm} c=${held} causes=${catalogue.causes} fields=${catalogue.fields}
        lacks=${c.missing_to_resolve} onDone=${(x) => this.done(x.id ? x : c)} onCancel=${close} />` : null}
      <${MoveForm} mode=${mode} c=${held || c} onDone=${(x) => this.done(x)} onCancel=${close} />
      <div class="record-body">
        ${this.main(c, catalogue)}
        ${this.side(c, now)}
      </div>
    </article>`;
  }
}
