/* Hiring an agent, and changing one (ADRs #465, #468, #471, #564) — an admin's (`agents.manage`).
 *
 * **Two questions: its name, and the AI provider it thinks with.** Everything else has an answer
 * already — Tier 1, reporting to the NOC team, every customer, a first-line engineer's job, no
 * budget — and stands as one line each that says so and opens on its fields (`widgets/fold.js`).
 * The catalogue (roles, marks, adapters, models) is the server's, read with the list, and the
 * server checks every value again. A change sends only what changed, with the version read.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { post } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { AgentGlyph } from "../overview/nocui.js";
import { RunSettings } from "./agentrun.js";
import { AgentCustomers } from "./agentcustomers.js";
import { Fold } from "../../../widgets/fold.js";
import { InfoTip } from "../../../widgets/info.js";
import { plural } from "../../../core/format.js";

/** The adapters the appliance runs itself: moving to or from one is a new key. */
const HERE = ["claude", "openai"];

const HEARTBEATS = [[0, "Never"], [300, "Every 5 minutes"],
  [900, "Every 15 minutes"], [1800, "Every 30 minutes"], [3600, "Every hour"],
  [21600, "Every 6 hours"], [86400, "Once a day"]];
const ESCALATIONS = [[0, "Standard — 30 min critical · 1 h major · 2 h minor"],
  [900, "15 minutes"], [1800, "30 minutes"], [3600, "1 hour"], [7200, "2 hours"], [14400, "4 hours"]];
const TIMEOUTS = [[300, "5 minutes"], [900, "15 minutes"], [1800, "30 minutes"], [3600, "1 hour"],
  [7200, "2 hours"]];

function initial(agent) {
  const a = agent || {};
  const config = a.adapter_config || {};
  return {
    name: a.name || "", title: a.title || "", role: a.role || "engineer", icon: a.icon || "bot",
    tier: a.tier || 1, reports_to: a.reports_to || 0, entry: Boolean(a.entry), advises: Boolean(a.advises),
    adapter: a.adapter || "claude", instructions: a.instructions || "",
    provider: config.provider || (a.adapter === "openai" ? "" : "anthropic"),
    capabilities: a.capabilities || "", wake_on_assignment: a.wake_on_assignment !== false,
    heartbeat_s: a.heartbeat_s || 0, escalate_after_s: a.escalate_after_s || 0,
    run_timeout_s: a.run_timeout_s || 900, budget: a.budget_month_cents ? a.budget_month_cents / 100 : 0,
    model: config.model || (a.adapter && a.adapter !== "claude" ? "" : "claude-opus-5-5"),
    effort: config.effort || "high",
    secret_id: config.secret_id || "", max_turns: config.max_turns || 20,
    max_run_tokens: config.max_run_tokens || 300000,
    price_in: config.price_in || 0, price_out: config.price_out || 0,
    price_cached: config.price_cached == null ? "" : config.price_cached,
    num_ctx: config.num_ctx || 16384,
    url: config.url || "", timeout_s: config.timeout_s || 10,
    customers: Array.isArray(a.customers) ? a.customers : null,
  };
}

function adapterConfig(st) {
  if (st.adapter === "claude") {
    return { model: st.model, effort: st.effort, secret_id: Number(st.secret_id) || null,
      max_turns: Number(st.max_turns) || 20, max_run_tokens: Number(st.max_run_tokens) || 300000 };
  }
  if (st.adapter === "openai") {
    return { provider: st.provider, model: st.model.trim(), secret_id: Number(st.secret_id) || null,
      max_turns: Number(st.max_turns) || 20, max_run_tokens: Number(st.max_run_tokens) || 300000,
      price_in: Number(st.price_in) || 0, price_out: Number(st.price_out) || 0,
      // ADR #537: blank is "as any input token" — never priced under what the admin set.
      ...(st.price_cached === "" || st.price_cached == null ? {} : { price_cached: Number(st.price_cached) }),
      // ADR #487: a local Ollama's context window; the server ignores it for any other provider.
      ...(st.provider === "ollama" ? { num_ctx: Number(st.num_ctx) || 16384 } : {}) };
  }
  if (st.adapter === "webhook") return { url: st.url.trim(), timeout_s: Number(st.timeout_s) || 10 };
  return {};
}

/** The request body: everything for a hire; for a change, what differs from `agent`. */
function body(st, agent) {
  const all = {
    name: st.name.trim(), title: st.title.trim(), role: st.role, icon: st.icon,
    tier: Number(st.tier), reports_to: Number(st.reports_to) || (agent ? 0 : null),
    entry: st.entry && !st.advises, advises: st.advises, adapter: st.adapter, adapter_config: adapterConfig(st),
    instructions: st.instructions, capabilities: st.capabilities,
    wake_on_assignment: st.wake_on_assignment, heartbeat_s: Number(st.heartbeat_s),
    escalate_after_s: Number(st.escalate_after_s) || (agent ? 0 : null),
    run_timeout_s: Number(st.run_timeout_s), budget_month_cents: Math.round(Number(st.budget) * 100) || 0,
    customers: st.customers,
  };
  if (!agent) return all;
  const was = body(initial(agent), null);
  const changed = { version: agent.version };
  for (const [key, value] of Object.entries(all)) {
    const before = key === "reports_to" || key === "escalate_after_s" ? was[key] || 0 : was[key];
    if (JSON.stringify(value) !== JSON.stringify(before)) changed[key] = value;
  }
  return changed;
}

function choices(pairs, value) {
  const list = pairs.some(([v]) => v === Number(value)) ? pairs : [...pairs, [Number(value), `${value} s`]];
  return list.map(([v, label]) => html`<option key=${v} value=${v}>${label}</option>`);
}

/** A new hire starts ready to work (ADR #478): told its job in the server's words, and the entry
 * point while the NOC has none — with no entry point, no case from the queue reaches an agent. */
function firstHire({ agent, agents, catalogue }) {
  if (agent) return {};
  const live = (agents || []).filter((a) => a.status !== "terminated");
  return { instructions: catalogue.default_instructions || "", entry: !live.some((a) => a.entry) };
}

export class AgentForm extends Component {
  constructor(props) {
    super(props);
    this.state = { ...initial(props.agent), ...firstHire(props), busy: false, error: null };
  }

  set(key) {
    return (e) => {
      const target = e.currentTarget;
      this.setState({ [key]: target.type === "checkbox" ? target.checked : target.value });
    };
  }

  async submit(event) {
    event.preventDefault();
    const { agent } = this.props;
    const payload = body(this.state, agent);
    if (agent && Object.keys(payload).length === 1) return this.props.onCancel();
    this.setState({ busy: true, error: null });
    try {
      const answer = await post(agent ? `/api/noc/agents/${agent.id}` : "/api/noc/agents", payload);
      this.setState({ busy: false });
      this.props.onSaved(answer);
    } catch (error) {
      this.setState({ busy: false, error: error.message });
    }
    return null;
  }

  field(id, label, control, hint, wide) {
    return html`<div class=${cx("pe-field", wide && "case-wide")}>
      <label for=${id}>${label}</label>${control}${hint ? html`<p class="hint">${hint}</p>` : null}
    </div>`;
  }

  identity(p, st, catalogue) {
    return html`<fieldset class="form-section"><legend class="visually-hidden">Who it is</legend>
      <div class="pe-fields pe-two">
        ${this.field(`${p}-name`, "Name", html`<input id=${`${p}-name`} required maxlength="60"
          placeholder="Ana" value=${st.name} onInput=${this.set("name")} />`)}
        ${this.field(`${p}-title`, "Title (optional)", html`<input id=${`${p}-title`} maxlength="80"
          placeholder="Optical transport engineer" value=${st.title} onInput=${this.set("title")} />`)}
      </div>
      <div class="icon-pick" role="radiogroup" aria-label="Its mark">
        ${catalogue.icons.map((icon) => html`<label key=${icon} class=${cx("icon-opt", st.icon === icon && "on")}>
          <input type="radio" name=${`${p}-icon`} value=${icon} checked=${st.icon === icon}
            onChange=${this.set("icon")} class="visually-hidden" />
          <${AgentGlyph} agent=${{ role: st.role, icon }} size="sm" /><span class="visually-hidden">${icon}</span>
        </label>`)}
      </div>
    </fieldset>`;
  }

  /** Its place: role, tier, manager, and whether the queue's cases start with it. */
  place(p, st, { agent, agents, catalogue }) {
    const others = (agents || []).filter((a) => a.status !== "terminated" && (!agent || a.id !== agent.id));
    const boss = others.find((a) => a.id === Number(st.reports_to));
    const nobody = !st.entry && !others.some((a) => a.entry);
    const value = nobody ? "no agent takes cases from the queue" : [`Tier ${st.tier}`,
      `reports to ${boss ? boss.name : "the NOC team"}`,
      st.advises ? "advises only" : st.entry ? "takes cases from the queue" : null].filter(Boolean).join(" · ");
    return html`<${Fold} icon="org" title="Place" value=${value} warn=${nobody}>
      <div class="pe-fields">
        ${this.field(`${p}-role`, "Role", html`<select id=${`${p}-role`} value=${st.role} onChange=${this.set("role")}>
          ${Object.entries(catalogue.roles).map(([k, v]) => html`<option key=${k} value=${k}>${v}</option>`)}</select>`)}
        ${this.field(`${p}-tier`, "Tier", html`<select id=${`${p}-tier`} value=${st.tier} onChange=${this.set("tier")}>
          ${[1, 2, 3, 4].map((t) => html`<option key=${t} value=${t}>Tier ${t}</option>`)}</select>`)}
        ${this.field(`${p}-boss`, "Reports to", html`<select id=${`${p}-boss`} value=${st.reports_to}
          onChange=${this.set("reports_to")}>
          <option value="0">The NOC team (people)</option>
          ${others.map((a) => html`<option key=${a.id} value=${a.id}>${a.name} — ${a.role_label}, Tier ${a.tier}</option>`)}
        </select>`, "Where its cases climb.")}
      </div>
      ${st.advises ? null : html`<label class="check-row"><input type="checkbox" checked=${st.entry}
        onChange=${this.set("entry")} /> Takes cases from the queue</label>`}
      <label class="check-row"><input type="checkbox" checked=${st.advises}
        onChange=${(e) => this.setState({ advises: e.currentTarget.checked, entry: e.currentTarget.checked ? false : st.entry })} />
        Advises only <${InfoTip} label="What advising is">It reads its reports' cases and answers on
          their feed; it never takes or works one.<//></label>
    <//>`;
  }

  job(p, st, catalogue) {
    const standard = st.instructions === (catalogue.default_instructions || "");
    return html`<${Fold} icon="book" title="Job" value=${standard ? "a first-line engineer's"
        : st.instructions.trim() ? "written for it" : "no instructions"}>
      ${this.field(`${p}-instructions`, "Instructions", html`<textarea id=${`${p}-instructions`} rows="10"
        maxlength="65536" value=${st.instructions} onInput=${this.set("instructions")}
        placeholder="Which cases are yours, how you work one, what you check first, when you escalate."></textarea>`, null, true)}
      ${this.field(`${p}-caps`, "What it knows", html`<textarea id=${`${p}-caps`} rows="2" maxlength="2000"
        value=${st.capabilities} onInput=${this.set("capabilities")}
        placeholder="Ciena SAOS and MikroTik RouterOS; optical power levels; LOS and link flaps."></textarea>`,
        "Read by its managers when they route a case to it.", true)}
    <//>`;
  }

  limits(p, st) {
    const beat = HEARTBEATS.find(([v]) => v === Number(st.heartbeat_s));
    const value = [st.wake_on_assignment ? "when a case reaches it" : null,
      Number(st.heartbeat_s) ? (beat ? beat[1].toLowerCase() : `every ${st.heartbeat_s} s`) : null,
      Number(st.budget) ? `US$ ${Number(st.budget).toFixed(2)} a month` : "no budget"].filter(Boolean).join(" · ");
    return html`<${Fold} icon="bolt" title="Wakes" value=${value}>
      <label class="check-row"><input type="checkbox" checked=${st.wake_on_assignment}
        onChange=${this.set("wake_on_assignment")} /> When a case reaches it</label>
      <div class="pe-fields pe-two">
        ${this.field(`${p}-beat`, "And by itself", html`<select id=${`${p}-beat`} value=${st.heartbeat_s}
          onChange=${this.set("heartbeat_s")}>${choices(HEARTBEATS, st.heartbeat_s)}</select>`)}
        ${this.field(`${p}-esc`, "Escalates after", html`<select id=${`${p}-esc`}
          value=${st.escalate_after_s} onChange=${this.set("escalate_after_s")}>${choices(ESCALATIONS, st.escalate_after_s)}</select>`)}
        ${this.field(`${p}-limit`, "A run may last", html`<select id=${`${p}-limit`} value=${st.run_timeout_s}
          onChange=${this.set("run_timeout_s")}>${choices(TIMEOUTS, st.run_timeout_s)}</select>`)}
        ${this.field(`${p}-budget`, "Monthly budget (US$)", html`<input id=${`${p}-budget`} type="number"
          min="0" step="0.01" value=${st.budget} onInput=${this.set("budget")} />`, "0 is none. Reached, it pauses.")}
      </div>
    <//>`;
  }

  render({ agent, catalogue, onCancel }, st) {
    const p = "agent-form";
    const some = Array.isArray(st.customers);
    const ready = st.name.trim() && !(some && !st.customers.length)
      && (!HERE.includes(st.adapter) || Number(st.secret_id));
    return html`<form class="agent-form" onSubmit=${(e) => this.submit(e)} autocomplete="off">
      <header class="agent-form-head">
        <${AgentGlyph} agent=${{ role: st.role, icon: st.icon }} size="lg" />
        <h2>${agent ? `Configure ${agent.name}` : "Hire an agent"}</h2>
      </header>
      <div class="agent-form-cols"><div class="agent-form-main">
      ${this.identity(p, st, catalogue)}
      <fieldset class="form-section"><legend>Thinks with</legend>
        ${agent && HERE.includes(st.adapter) !== HERE.includes(agent.adapter) ? html`<p class="warnbox">
          Moving between the appliance and elsewhere gives ${agent.name} a new key; the old one stops working.</p>` : null}
        <${RunSettings} st=${st} catalogue=${catalogue} hiring=${!agent} set=${(key) => this.set(key)}
          field=${(...args) => this.field(...args)} onChange=${(patch) => this.setState(patch)} />
      </fieldset></div>
      <div class="folds">
        ${this.place(p, st, this.props)}
        <${Fold} icon="building" title="Customers" warn=${some && !st.customers.length}
            value=${!some ? "every customer" : st.customers.length ? plural(st.customers.length, "customer") : "none chosen yet"}>
          <${AgentCustomers} value=${st.customers} onChange=${(customers) => this.setState({ customers })} />
        <//>
        ${this.job(p, st, catalogue)}
        ${this.limits(p, st)}
      </div></div>
      ${st.error ? html`<p class="err" role="alert">${st.error}</p>` : null}
      <div class="stepup-acts">
        <button type="submit" class="primary" disabled=${st.busy || !ready}>
          ${st.busy ? "Saving…" : agent ? "Save the changes" : html`<${Icon} name="bot" /> Hire${st.name.trim() ? ` ${st.name.trim()}` : ""}`}</button>
        <button type="button" onClick=${onCancel}>Cancel</button>
      </div>
    </form>`;
  }
}
