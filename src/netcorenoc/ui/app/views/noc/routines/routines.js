/* NOC → Routines: each customer's troubleshooting, written once and run in one call (ADR #492).
 *
 * Formerly Playbooks (ADR #463). A routine is a tree of read-only checks — reach the element, run a
 * command over SSH, read an SNMP value — and what each answer means: check the next thing, resolve,
 * wait, or send the case to the NOC. Inspired by Ansible: declarative steps, a fixed set of modules,
 * nothing evaluated. What is new:
 *
 *   * **a routine is a customer's** — a provider's fault is worked its own way, so a routine may be
 *     for one customer (and is chosen before one for every customer);
 *   * **a routine has a tier** — the least tier of agent that may see and run it; a tier-1 agent
 *     never learns a tier-2 routine exists;
 *   * **an agent runs one on demand** (`noc_run_playbook`): one call instead of a session of
 *     commands, and the routine's conclusion comes back as advice.
 *
 * The screen: routines grouped by customer, filtered by customer, tier and a word; one opened as
 * its steps; and, for a lead, a guided form to write one (`noc/routines/routineform.js`). A lead's screen
 * (ADR #470): anyone else is told so before anything is read.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { Loader, Empty } from "../../../widgets/widgets.js";
import { can } from "../../../core/session.js";
import { count, plural, relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { readNocAccess } from "../../../core/roster.js";
import { RoutineForm } from "./routineform.js";
import { Step, pathText } from "./routinetree.js";
import { Contract, RunNow } from "./routinerun.js";
import { Toggle } from "../../../widgets/toggle.js";

const TIER_WORD = { 1: "Any agent", 2: "Tier 2 and above", 3: "Tier 3 and above", 4: "Tier 4 only" };

/** When it runs, and on what: "when asked · on Ots · critical". */
export function whenText(p) {
  return [p.on_demand ? "when asked" : null, matchText(p.match)].filter(Boolean).join(" · ");
}

function matchText(m) {
  if (!m) return "";
  return [...(m.vendors || []), ...(m.interfaces || []).map((i) => `on ${i}`), ...(m.severities || []), ...(m.trap_oids || []).map((o) => `trap ${o}`)].join(" · ");
}

/** How each version's runs ended, in words: "12 runs — 7 resolved, 3 to the queue, 2 failed". */
const OUTCOME_WORD = [["resolved", "resolved"], ["pending", "waiting"], ["queue", "to the queue"],
  ["advised", "on demand"], ["taken", "taken by a person"], ["timeout", "timed out"], ["error", "failed"],
  ["running", "running"]];

function outcomeText(outcomes) {
  const total = Object.values(outcomes || {}).reduce((n, k) => n + k, 0);
  if (!total) return "not run";
  const parts = OUTCOME_WORD.filter(([k]) => outcomes[k]).map(([k, word]) => `${outcomes[k]} ${word}`);
  return `${plural(total, "run")} — ${parts.join(", ")}`;
}

/** ADR #501: every version a routine had, who wrote it and why, and how its runs ended; one opened
 * shows its tree, and a writer may start an edit from it (a restore is a new version). */
class Versions extends Component {
  constructor(props) {
    super(props);
    this.state = { open: null, doc: null, error: null };
  }

  async show(v) {
    if (this.state.open === v.version) { this.setState({ open: null, doc: null }); return; }
    this.setState({ open: v.version, doc: null, error: null });
    try { this.setState({ doc: await get(`/api/noc/playbooks/${this.props.p.id}/versions/${v.version}`) }); }
    catch (error) { this.setState({ error: failureText(error) }); }
  }

  render({ p, labels, onRestore }, { open, doc, error }) {
    return html`<ol class="rt-versions">${p.versions.map((v) => html`<li key=${v.version}
        class=${cx("rt-version", v.version === p.version && "is-now")}>
      <span class="rt-version-n">v${v.version}</span>
      <div class="rt-version-body">
        <p><b>${v.note || (v.version === 1 ? "First version" : "No note")}</b></p>
        <p class="muted"><span title=${timeTitle(v.written_at)}>${relative(v.written_at)}</span> · ${v.written_by}
          ${" "}· ${outcomeText(v.outcomes)}</p>
        ${v.version === p.version ? html`<span class="badge">Running now</span>`
          : html`<button type="button" class="linkish" aria-expanded=${open === v.version}
            onClick=${() => this.show(v)}>${open === v.version ? "Hide" : "Show its steps"}</button>`}
        ${open === v.version ? html`<div class="rt-version-tree">
          ${error ? html`<p class="err" role="alert">${error}</p>` : !doc ? html`<p class="muted">Reading v${v.version}…</p>`
            : html`<div class="pb-tree"><${Step} doc=${doc.document} name=${doc.document.start} seen=${new Set()} labels=${labels} /></div>
              ${onRestore ? html`<button type="button" onClick=${() => onRestore(doc)}><${Icon} name="reply" /> Start an edit from v${v.version}</button>` : null}`}
        </div>` : null}
      </div>
    </li>`)}</ol>`;
  }
}

export function TierBadge({ tier }) {
  return html`<span class=${cx("rt-tier", `rt-tier-${tier}`)} title=${TIER_WORD[tier]}>T${tier}</span>`;
}

export class RoutineDetail extends Component {
  constructor(props) {
    super(props);
    this.state = { p: null, error: null, busy: false };
  }

  componentDidMount() { this.read(); }

  async read() {
    const first = !this.state.p;
    try {
      this.setState({ p: await get(`/api/noc/playbooks/${this.props.id}`) });
      // Opened from a card above: bring it into view, as a drawer would be.
      if (first && this.base && this.base.scrollIntoView) this.base.scrollIntoView({ block: "nearest" });
    }
    catch (error) { this.setState({ error: failureText(error) }); }
  }

  async toggle(enabled) {
    this.setState({ busy: true });
    try {
      await post(`/api/noc/playbooks/${this.props.id}/enabled`, { enabled });
      await this.read();
      this.props.onChanged();
    } catch (error) { this.setState({ error: failureText(error) }); }
    this.setState({ busy: false });
  }

  render({ labels, onEdit }, { p, error, busy }) {
    if (error) return html`<p class="err" role="alert">${error}</p>`;
    if (!p) return html`<p class="muted">Opening the routine…</p>`;
    return html`<section class="panel-block rt-detail" aria-label=${p.name}>
      <header class="rt-detail-head">
        <span class="rt-glyph"><${Icon} name="playbook" /></span>
        <div><h3>${p.name}</h3>
          <p class="rt-meta"><${TierBadge} tier=${p.tier} />
            <span class="badge">${p.customer || "Every customer"}</span>
            <span class="muted">v${p.version} · ${TIER_WORD[p.tier]}</span></p></div>
        ${can("playbooks.write") ? html`<span class="rt-detail-acts">
          <${Toggle} on=${p.enabled} disabled=${busy} label=${p.enabled ? "On" : "Off"}
            hint="Off: no case runs it, and no agent may" onToggle=${() => this.toggle(!p.enabled)} />
          <button type="button" onClick=${() => onEdit(p)}><${Icon} name="wrench" /> Edit</button></span>` : null}
      </header>
      ${p.description ? html`<p class="rt-desc">${p.description}</p>` : null}
      <p class="rt-when"><b>Runs</b> ${whenText(p)}
        <span class="muted"> · stops after ${p.timeout_s} s</span></p>
      <${Contract} contract=${p.contract} />
      <div class="pb-tree"><${Step} doc=${p.document} name=${p.document.start} seen=${new Set()} labels=${labels} /></div>
      ${p.enabled ? html`<${RunNow} key=${p.id} id=${p.id} contract=${p.contract}
        acts=${Object.values(p.document.steps).some((s) => s.do && s.do.plugin)} />` : null}
      <h4>Recent runs</h4>
      ${p.recent_runs.length ? html`<div class="table-scroll"><table class="data compact-table"><thead><tr>
        <th scope="col">Case</th><th scope="col">Started</th><th scope="col">By</th><th scope="col">Outcome</th>
        <th scope="col" class="wide-only">Steps</th></tr></thead>
        <tbody>${p.recent_runs.map((r) => html`<tr key=${r.id}>
          <td>${r.situation_id == null ? html`<span class="muted">no case</span>`
            : html`<a href=${`#/cases/${r.situation_id}`}>#${r.situation_id}</a>`}</td>
          <td title=${timeTitle(r.started_at)}>${relative(r.started_at)}</td>
          <td>${r.started_by ? r.started_by : html`<span class="muted">automation</span>`}</td>
          <td>${r.outcome || "running"}</td>
          <td class="wide-only">${pathText(p.document, r.trace)}</td></tr>`)}</tbody></table></div>`
        : html`<p class="muted">Not run yet.</p>`}
      ${p.versions && p.versions.length ? html`<h4>How it improved</h4>
        <${Versions} p=${p} labels=${labels} onRestore=${can("playbooks.write")
          ? (old) => onEdit({ ...p, name: old.name, tier: old.tier, customer_id: old.customer_id,
            document: old.document, restoring: old.version }) : null} />` : null}
      <details><summary>As JSON</summary><pre class="pb-json">${JSON.stringify(p.document, null, 2)}</pre></details>
    </section>`;
  }
}

export class Routines extends Loader {
  constructor(props) {
    super(props);
    this.what = "the routines";
    this.loadingLabel = "Reading the routines";
    this.state = { ...this.state, customer: "", tier: 0, q: "", editing: null };
  }

  async load() {
    const access = await readNocAccess();
    if (access && !access.lead) return { closed: access.explanations.lead };
    return get("/api/noc/playbooks");
  }

  routeKey() { return "routines"; }

  open(id) { this.props.navigate(id == null ? "#/routines" : `#/routines/${id}`); }

  saved(view) {
    this.setState({ editing: null });
    this.reload();
    if (view && view.id) this.open(view.id);
  }

  view(data) {
    if (data.closed) return html`<${Empty} icon="playbook" title="Routines are for the NOC's leads" will=${data.closed} />`;
    const { customer, tier, q, editing } = this.state;
    const selected = Number((this.props.params || [])[0]) || null;
    const writer = can("playbooks.write");
    if (editing) {
      return html`<${RoutineForm} routine=${editing === "new" ? null : editing} labels=${data}
        onCancel=${() => this.setState({ editing: null })} onSaved=${(v) => this.saved(v)} />`;
    }
    const needle = q.trim().toLowerCase();
    const rows = data.playbooks.filter((p) => (!customer || String(p.customer_id ?? "") === customer)
      && (!tier || p.tier === tier)
      && (!needle || `${p.name} ${matchText(p.match)}`.toLowerCase().includes(needle)));
    const groups = new Map();
    for (const p of rows) {
      const key = p.customer || "Every customer";
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(p);
    }
    return html`<div class="routines">
      <div class="rt-bar">
        <select aria-label="Customer" value=${customer} onChange=${(e) => this.setState({ customer: e.currentTarget.value })}>
          <option value="">All customers</option>
          ${data.customers.map((c) => html`<option key=${c.id} value=${String(c.id)}>${c.name}</option>`)}
        </select>
        <div class="seg" role="radiogroup" aria-label="Tier">
          ${[0, ...data.tiers].map((t) => html`<button key=${t} type="button" role="radio" aria-checked=${tier === t}
            class=${cx("seg-btn", tier === t && "on")} onClick=${() => this.setState({ tier: t })}>${t ? `T${t}` : "All tiers"}</button>`)}
        </div>
        <input type="search" placeholder="Find a routine" aria-label="Find a routine" value=${q}
          onInput=${(e) => this.setState({ q: e.currentTarget.value })} />
        ${writer ? html`<button type="button" class="primary rt-new" onClick=${() => this.setState({ editing: "new" })}>
          <${Icon} name="playbook" /> New routine</button>` : null}
      </div>
      ${data.playbooks.length ? null : html`<${Empty} icon="playbook" title="No routines yet"
        will="The checks a fault needs, written once and run in one call." />`}
      ${[...groups.entries()].map(([name, list]) => html`<section key=${name} class="rt-group">
        <h3 class="rt-group-head"><${Icon} name=${name === "Every customer" ? "globe" : "building"} /> ${name}
          <span class="tab-count">${count(list.length)}</span></h3>
        <div class="rt-cards">${list.map((p) => html`<button key=${p.id} type="button"
            class=${cx("rt-card", selected === p.id && "is-on", !p.enabled && "is-off")} onClick=${() => this.open(p.id)}>
          <span class="rt-card-top"><${TierBadge} tier=${p.tier} /><b>${p.name}</b>
            <span class=${cx("run-state", p.enabled ? "run-ok" : "run-off")}>${p.enabled ? "On" : "Off"}</span></span>
          <span class="rt-card-when">${whenText(p)}</span>
          <span class="rt-card-foot"><span>${plural(p.checks, "check")}</span><span>${plural(p.runs || 0, "run")}</span>
            <span title=${timeTitle(p.last_run_at)}>${p.last_run_at ? relative(p.last_run_at) : "never run"}</span></span>
        </button>`)}</div>
      </section>`)}
      ${rows.length || !data.playbooks.length ? null : html`<p class="muted">No routine matches these filters.</p>`}
      ${selected ? html`<${RoutineDetail} key=${selected} id=${selected} labels=${data}
        onEdit=${(p) => this.setState({ editing: p })} onChanged=${() => this.reload()} />` : null}
    </div>`;
  }
}

/** `#/playbooks`, kept for links and bookmarks: the same screen under its new name. */
export function PlaybooksAlias(props) { return html`<${Routines} ...${props} />`; }
