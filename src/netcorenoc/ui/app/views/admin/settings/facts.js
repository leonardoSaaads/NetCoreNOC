/* What an admin may not loosen and what no one can change: **hardening-only**, **structural** and
 * **read at start-up** (draft §6, drawn as the rest of System since ADR #526).
 *
 * §6.1 is the rule this file keeps:
 *
 * > A structural value is rendered *visibly differently* from a settable one — not a disabled
 * > input. A greyed-out field says "you may not"; a fact says "this is what is true".
 *
 * So nothing here renders an `<input>`. Each value is a row with its name, the one direction it may
 * move (if any) and the value as a pill; the reason it is fixed is one click away (an InfoTip)
 * rather than a paragraph under every row.
 */

import { html } from "../../../core/dom.js";
import { InfoTip } from "../../../widgets/info.js";
import { score } from "../../../core/format.js";
import { RESTART_REQUIRED } from "../../../core/parameters.js";
import { SetCard, SetRow, Value } from "./setrows.js";

/** The scorer's degeneracy bounds: a deployment may make each stricter, never looser. */
const BOUNDS = [
  ["min_tau_s", "Minimum tau", "raise"],
  ["max_tau_s", "Maximum tau", "lower"],
  ["min_weight_sum", "Minimum weight sum", "raise"],
  ["threshold_margin", "Threshold margin", "raise"],
];

/** Facts with no control: name, value (or a function of the scorer), why it is not a setting. */
const FACTS = [
  ["Sealed holdout", () => "Judge & promotion",
   "Its query count is a property of what has been read, not a setting. A control that could " +
   "change it would make the number meaningless."],
  ["Audit hash chain", () => "audit verify",
   "Each row hashes the row before it. There is no repair, because a repairable chain is not " +
   "evidence. Verify it with `python -m netcorenoc audit verify`."],
  ["Asserting bags floor", () => "≥ 50",
   "Pre-registered in PREREGISTRATION-0.10.0 §2.2 before any data was seen. Registering a floor " +
   "after seeing the data is choosing the answer."],
  ["Asserting incidents floor", () => "≥ 30", "Pre-registered alongside the bag floor."],
  ["Evaluation output", () => "byte-identical",
   "The offline evaluation gate reproduces byte-for-byte across releases: a property of the " +
   "pipeline, not something a deployment tunes."],
  ["Capability ceiling", () => "rbac.PERMISSIONS",
   "A stored policy can only take capabilities away. The compiled map is the most any role may " +
   "ever hold."],
  ["Scorer contract", (scorer) => (scorer ? `v${scorer.contract_version}` : "—"),
   "Which scoring contract the running engine implements."],
];

/** A short name for each start-up value; its sentence (`RESTART_REQUIRED`) is the variable's tooltip. */
const NAMES = {
  database: "Database", db_schema: "Schema", trap_host: "Trap address", trap_port: "Trap port",
  http_host: "Console address", http_port: "Console port", audit_retention_days: "Audit log kept (days)",
  tls_enabled: "TLS", log_json: "JSON logs",
};

const MIB = (b) => `${Math.round(b / 1048576)} MiB`;
const OF = (used, limit, fmt) => `${fmt(used)} of ${limit == null ? "no limit" : fmt(limit)}`;

/** cgroup v2, as Compose's `deploy.resources` or a pod's `resources.limits` enforce it. */
const LIMITS = [
  ["Memory", (l) => "memory_used_bytes" in l && OF(l.memory_used_bytes, l.memory_limit_bytes, MIB)],
  ["Memory peak", (l) => l.memory_peak_bytes != null && MIB(l.memory_peak_bytes)],
  ["CPU", (l) => "cpu_limit_cores" in l && (l.cpu_limit_cores == null ? "no limit"
    : `${l.cpu_limit_cores} cores`)],
  ["CPU throttled", (l) => l.cpu_throttled_pct != null && `${l.cpu_throttled_pct}% of periods`],
  ["Processes", (l) => "pids_used" in l && OF(l.pids_used, l.pids_limit, String)],
];

const ORIGIN = { admin: ["set-src set-src-saved", "Saved here"], env: ["set-src", "Environment"] };

/** Hardening-only and structural, as two cards of rows. */
export function Guarantees({ scorer }) {
  return html`<div class="set-stack">
    <${SetCard} id="set-hardening" title="Scorer floors" tag="hardening"
      note="The project's floors. You may tighten them on the Models screen; a looser value is refused.">
      ${scorer ? BOUNDS.map(([key, label, way]) => html`<${SetRow} key=${key} label=${label}
          help=${`You may ${way} it.`}>
          <${Value}>${score(scorer.bounds[key], 4)}<//>
        <//>`)
        : html`<p class="set-note">The scorer's bounds could not be read, so they are not shown
            rather than guessed.</p>`}
    <//>
    <${SetCard} id="set-facts" title="Fixed by design" tag="structural"
      note="Guarantees, not preferences: there is nothing to choose, so there is no control.">
      <dl class="set-facts">${FACTS.map(([name, value, why]) => html`<div class="set-fact" key=${name}>
        <dt>${name}<${InfoTip} label=${`Why ${name.toLowerCase()} is fixed`}>${why}<//></dt>
        <dd><${Value} tone="fact">${value(scorer)}<//></dd>
      </div>`)}</dl>
    <//>
  </div>`;
}

/** What the process reads once, said before anyone expects a save to change it (draft §7.3), then
 * every variable with where its value came from, and the container's real limits. */
export function RestartRequired({ config }) {
  const startup = config.startup || {};
  const limits = config.limits || {};
  const rows = LIMITS.map(([label, read]) => [label, read(limits)]).filter(([, v]) => v);
  return html`<div class="set-stack">
    <${SetCard} id="set-limits" title="Container limits"
      note="Set by the container runtime: deploy.resources in Compose, resources.limits in Kubernetes.">
      ${rows.length ? rows.map(([label, value]) => html`<${SetRow} key=${label} label=${label}>
          <${Value}>${value}<//><//>`)
        : html`<p class="set-note">Not measured: this host exposes no cgroup v2.</p>`}
    <//>
    <${SetCard} id="set-startup" title="Read at start-up" tag="restart"
      note="Set the environment variable, then restart the service. Nothing on this screen changes these.">
      ${RESTART_REQUIRED.map(([key, env, what]) => html`<${SetRow} key=${key} label=${NAMES[key] || key}
          help=${html`<code class="mono" title=${what}>${env}</code>`}>
          ${startup[key] === undefined ? html`<span class="muted">not reported</span>`
            : html`<${Value}>${String(startup[key])}<//>`}
        <//>`)}
    <//>
    <${SetCard} id="set-env" title="Every variable" tag="restart"
      note="As the process runs. Secrets show only whether they are set.">
      <table class="data"><thead><tr><th scope="col">Variable</th><th scope="col">Value</th>
        <th scope="col">From</th></tr></thead>
      <tbody>${(config.effective || []).map(({ name, value, origin }) => {
        const [cls, words] = ORIGIN[origin] || ["set-src", "Default"];
        return html`<tr key=${name}><td class="mono">${name}</td>
          <td class="mono">${value === "" ? html`<span class="muted">${origin === "default" ? "unset" : "empty"}</span>`
            : String(value)}</td>
          <td><span class=${cls}>${words}</span></td></tr>`;
      })}</tbody></table>
    <//>
    <p class="set-callout">
      A form that accepted a new trap port while the receiver kept the old one would leave you
      believing traps were arriving. That is why these are shown, not edited.</p>
  </div>`;
}
