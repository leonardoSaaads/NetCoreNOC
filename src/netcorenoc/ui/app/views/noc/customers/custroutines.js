/* A customer's Routines (ADR #501): its own troubleshooting trees, beside its book.
 *
 * Instructions say what the customer wants; Routines are how its faults are worked — the checks an
 * agent runs in one call (`noc_run_playbook`) before anyone is called. This tab lists this
 * customer's routines and the shared ones that also run on its cases, opens one as its tree, its
 * runs and **how it improved** (every version, who wrote it and why), and lets a lead write a new
 * one for this customer. It is a lead's (ADR #470): anyone else is told so before anything is read.
 * The plugins a routine works with close the page (ADRs #583, #591), whoever reads.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, failureText } from "../../../core/api.js";
import { Empty } from "../../../widgets/widgets.js";
import { can } from "../../../core/session.js";
import { count, plural, relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { readNocAccess } from "../../../core/roster.js";
import { PluginShelf } from "../plugins/pluginshelf.js";
import { RoutineForm } from "../routines/routineform.js";
import { RoutineDetail, TierBadge, matchText } from "../routines/routines.js";

function Card({ p, on, onOpen }) {
  return html`<button type="button" class=${cx("rt-card", on && "is-on", !p.enabled && "is-off")} onClick=${onOpen}>
    <span class="rt-card-top"><${TierBadge} tier=${p.tier} /><b>${p.name}</b>
      <span class=${cx("run-state", p.enabled ? "run-ok" : "run-off")}>${p.enabled ? "On" : "Off"}</span></span>
    <span class="rt-card-when">${matchText(p.match) || "on demand"}</span>
    <span class="rt-card-foot"><span>v${p.version}</span><span>${plural(p.checks, "check")}</span><span>${plural(p.runs || 0, "run")}</span>
      <span title=${timeTitle(p.last_run_at)}>${p.last_run_at ? relative(p.last_run_at) : "never run"}</span></span>
  </button>`;
}

/* ADR #507: the NOC's heart must be understood at a glance — here as four words in a row, each with
 * its sentence one hover away. */
const FLOW = [
  ["cases", "Case arrives", "The routine whose “when” matches its alarm is the one run."],
  ["bot", "Agent checks", "Every check on this customer's hosts in one call, through a leased token — never a password."],
  ["playbook", "Tree decides", "Each result picks the next check, until a verdict and what to do next."],
  ["sparkle", "It improves", "After the case the agent writes a better version and says why; every version is kept."],
];

function RoutineFlow() {
  return html`<ol class="rt-flow" aria-label="How a routine works">${FLOW.map(([icon, title, text]) => html`<li key=${title}
    title=${text}><${Icon} name=${icon} /> ${title}</li>`)}</ol>`;
}

export class CustomerRoutines extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, error: null, closed: null, editing: null };
  }

  componentDidMount() { this.read(); }

  async read() {
    try {
      const access = await readNocAccess();
      if (access && !access.lead) { this.setState({ closed: access.explanations.lead }); return; }
      this.setState({ data: await get(`/api/noc/playbooks?customer_id=${this.props.c.id}`), error: null });
    } catch (error) { this.setState({ error: failureText(error) }); }
  }

  open(id) { this.props.navigate(`#/customers/${this.props.c.id}/routines${id == null ? "" : `/${id}`}`); }

  saved(view) {
    this.setState({ editing: null });
    this.read();
    if (view && view.id) this.open(view.id);
  }

  render({ c, routineId }, { data, error, closed, editing }) {
    const plugins = html`<${PluginShelf} c=${c} place="routines" navigate=${this.props.navigate} />`;
    if (closed) return html`<${Empty} icon="playbook" title="Routines are for the NOC's leads" will=${closed} />${plugins}`;
    if (error) return html`<p class="err" role="alert">${error}</p>`;
    if (!data) return html`<p class="muted" aria-busy="true">Reading ${c.name}'s routines…</p>`;
    if (editing) {
      return html`<${RoutineForm} routine=${editing === "new" ? null : editing} customerId=${c.id} labels=${data}
        onCancel=${() => this.setState({ editing: null })} onSaved=${(v) => this.saved(v)} />`;
    }
    const own = data.playbooks.filter((p) => p.customer_id === c.id);
    const shared = data.playbooks.filter((p) => p.customer_id == null);
    const writer = can("playbooks.write");
    const group = (title, icon, list, none) => html`<section class="rt-group">
      <h3 class="rt-group-head"><${Icon} name=${icon} /> ${title} <span class="tab-count">${count(list.length)}</span></h3>
      ${list.length ? html`<div class="rt-cards">${list.map((p) => html`<${Card} key=${p.id} p=${p}
        on=${routineId === p.id} onOpen=${() => this.open(p.id)} />`)}</div>` : html`<p class="muted">${none}</p>`}
    </section>`;
    return html`<div class="cust-routines">
      <div class="part-head"><${RoutineFlow} />
        <a class="linkish part-act" href="#/routines">All routines</a>
        ${writer ? html`<button type="button" class="primary" onClick=${() => this.setState({ editing: "new" })}>
          <${Icon} name="plus" /> New routine</button>` : null}</div>
      ${group(`${c.name}'s routines`, "building", own, "None yet: write its checks once, and each new case is checked before anyone is called.")}
      ${group("Shared with every customer", "globe", shared, "No shared routine.")}
      ${routineId ? html`<${RoutineDetail} key=${routineId} id=${routineId} labels=${data}
        onEdit=${(p) => this.setState({ editing: p })} onChanged=${() => this.read()} />` : null}
      ${plugins}
    </div>`;
  }
}
