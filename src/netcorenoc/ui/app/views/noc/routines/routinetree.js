/* NOC → Routines → one routine: its steps as a tree, each with what it does and what each answer
 * leads to, and a run's path through them, in words. */

import { html, cx } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";

const END = { resolve: "Resolve", pending: "Wait", queue: "NOC queue", report: "Report" };

function condition(cond) {
  const parts = [];
  if ("ok" in cond) parts.push(cond.ok ? "it worked" : "it failed");
  if (cond.contains) parts.push(`the answer contains “${cond.contains}”`);
  if (cond.not_contains) parts.push(`the answer lacks “${cond.not_contains}”`);
  if ("within" in cond) parts.push(`${cond.value || "every number"} is ${cond.within ? "within" : "outside"} its limits`);
  if (cond.vendor) parts.push(`the element is ${cond.vendor}`);
  if (cond.number_after) {
    const bound = "below" in cond ? `below ${cond.below}` : `above ${cond.above}`;
    parts.push(`the number after “${cond.number_after}” is ${bound}`);
  }
  // ADR #533: a test on a value the run read, saved or was given.
  if (cond.value) {
    const v = cond.value;
    const by = cond.by ? ` by more than ${cond.by}` : "";
    if ("is" in cond) parts.push(`${v} is “${cond.is}”`);
    if ("is_not" in cond) parts.push(`${v} is not “${cond.is_not}”`);
    if (cond.is_one_of) parts.push(`${v} is one of ${cond.is_one_of.join(", ")}`);
    if (cond.has) parts.push(`${v} has “${cond.has}”`);
    if ("is_set" in cond) parts.push(cond.is_set ? `${v} was read` : `${v} was not read`);
    if (!cond.number_after && "above" in cond) parts.push(`${v} is above ${cond.above}`);
    if (!cond.number_after && "below" in cond) parts.push(`${v} is below ${cond.below}`);
    if (cond.above_value) parts.push(`${v} is above ${cond.above_value}${by}`);
    if (cond.below_value) parts.push(`${v} is below ${cond.below_value}${by}`);
    if (cond.differs_from) parts.push(`${v} differs from ${cond.differs_from}${by}`);
  }
  if (cond.any) parts.push(`(${cond.any.map(condition).join(" or ")})`);
  return parts.join(" and ");
}

function action(step) {
  if (!step.do) return "decide";
  const [name, args] = Object.entries(step.do)[0];
  const on = args.host && args.host !== "{ip}" ? html` on <code>${args.host}</code>` : "";
  if (name === "reach") return html`<${Icon} name="signal" /> Reach the management port${on}`;
  if (name === "ping") return html`<${Icon} name="signal" /> Ping${on} <span class="muted">· no credential</span>`;
  if (name === "trace") return html`<${Icon} name="chart" /> Trace the path${on} <span class="muted">· no credential</span>`;
  if (name === "routine") return html`<${Icon} name="playbook" /> Call routine <a href=${`#/routines/${args.id}`}>#${args.id}</a>`;
  if (name === "plugin") {
    const given = Object.entries(args.inputs || {}).map(([k, v]) => `${k}=${v}`).join(", ");
    return html`<${Icon} name="box" /> ${args.use}: <code>${args.action}</code>${given ? html` <span class="muted">${given}</span>` : ""}`;
  }
  const until = step.until ? html` <span class="muted">· until ${condition(step.until.if)}</span>` : "";
  if (name === "fetch") return html`<${Icon} name="image" /> Bring <code>${args.path}</code>${on} into the case`;
  if (name === "ssh") return html`<${Icon} name="terminal" /> Run <code>${args.command}</code>${on}${until}`;
  return html`<${Icon} name="code" /> SNMP GET <code>${args.oids.join(", ")}</code>${on}${until}`;
}

/** The numbers a step reads and the limits each should keep. */
function reads(save) {
  const said = Object.entries(save || {}).filter(([, how]) => how.label).map(([, how]) => {
    const unit = how.unit ? ` ${how.unit}` : "";
    const limits = [how.min === undefined ? "" : `at least ${how.min}${unit}`, how.max === undefined ? "" : `at most ${how.max}${unit}`];
    const words = limits.filter(Boolean).join(", ");
    return `${how.label}${words ? ` (${words})` : ""}`;
  });
  return said.length ? html`<span class="rt-step-reads"><${Icon} name="chart" /> ${said.join(" · ")}</span>` : null;
}

/** One step and everything below it, depth first — the tree as a flow of cards. */
export function Step({ doc, name, seen, labels }) {
  const step = doc.steps[name];
  if (seen.has(name)) return html`<span class="muted">↩ back to “${name}”</span>`;
  const next = new Set([...seen, name]);
  if (step.end) {
    return html`<span class=${cx("pb-leaf", `pb-${step.end}`)}><b>${END[step.end]}</b>${step.end === "resolve"
      ? html` — ${labels.causes[step.cause] || step.cause}${step.clear_alarms ? ", clearing the alarms" : ""}`
      : step.end === "pending" ? html` — ${labels.pending[step.status] || step.status}`
      : step.end === "report" ? html` <code>${step.result}</code> — ${step.summary}` : ""}</span>`;
  }
  return html`<div class="rt-step"><span class="rt-step-do">${action(step)}</span>${reads(step.save)}
    <ul class="pb-branches">${step.next.map((b, i) => html`<li key=${i}>
      <span class="pb-if">${b.if ? `if ${condition(b.if)}` : "otherwise"}</span>
      <${Step} doc=${doc} name=${b.go} seen=${next} labels=${labels} />
    </li>`)}</ul>
  </div>`;
}

const DO_WORD = { reach: "Reach", ping: "Ping", trace: "Trace", routine: "Routine", ssh: "SSH", snmp_get: "SNMP", plugin: "Plugin", fetch: "File" };

/** A run's path in words: each check it made and whether it worked (never the step's inner id). */
export function pathText(doc, trace) {
  return trace.map((t) => {
    const step = doc.steps[t.step];
    const word = step && step.do ? DO_WORD[Object.keys(step.do)[0]] || t.step : t.step;
    return `${word} ${t.ok ? "✓" : "✗"}`;
  }).join(" → ");
}
