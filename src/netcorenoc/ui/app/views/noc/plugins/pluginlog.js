/* What a plugin was told, and how it went (ADR #580). What it gave up on stays, with the other
 * side's own reason, and *Send again* puts it back where it stopped. */

import { html, cx } from "../../../core/dom.js";
import { plural, relative, timeTitle } from "../../../core/format.js";
import { Empty } from "../../../widgets/widgets.js";

const OUTCOME = { done: ["Done", "ok"], waiting: ["Waiting", "warn"], failed: ["Gave up", "alarm"], skipped: ["Not needed", ""] };

export function PluginLog({ p, busy, onAgain }) {
  if (!p.deliveries.length) {
    return html`<${Empty} icon="pulse" title="Nothing yet" will="What it is told about cases shows here, and how each one went." />`;
  }
  const words = Object.fromEntries(p.vocabulary.events.map((e) => [e.name, e.about]));
  return html`<div class="table-scroll"><table class="data">
    <thead><tr><th scope="col">When</th><th scope="col">Case</th><th scope="col">What happened</th><th scope="col">Outcome</th></tr></thead>
    <tbody>${p.deliveries.map((d) => {
      const [word, tone] = OUTCOME[d.status] || [d.status, ""];
      return html`<tr key=${d.id}>
        <td title=${timeTitle(d.created_at)}>${relative(d.created_at)}</td>
        <td class="plg-case">${d.situation_id ? html`<a href=${`#/cases/${d.situation_id}`}>#${d.situation_id}</a> ${d.title || ""}` : "—"}</td>
        <td>${words[`case.${d.event}`] || words[d.event] || d.event}</td>
        <td><span class="plg-state"><span class=${cx("badge", tone && `badge-${tone}`)}>${word}</span>
          ${d.detail && d.status !== "done" ? html`<small class="muted">${d.detail}</small>` : null}
          ${d.status !== "failed" && d.attempts > 1 ? html`<small class="muted">${plural(d.attempts, "attempt")}</small>` : null}
          ${d.status === "failed" && p.may.change ? html`<button type="button" class="linkish" disabled=${busy}
            onClick=${() => onAgain(d.id)}>Send again</button>` : null}</span></td>
      </tr>`;
    })}</tbody></table></div>`;
}
