/* The controls that NARROW the list: the states with their counts, the broker and the search.
 *
 * **One control per question** (ADR #564). The counts were cards above the tabs, each a filter that
 * selected the tab with the same name two rows below: the same choice, twice, before the first
 * situation. The number is now on the tab, so the queue's size and the way into it are one thing.
 *
 * **The counts are the server's**, over the whole estate and scoped as the listing is: the live
 * list is capped at 50 rows, so counting it would report a floor and call it a count (v0.16.4).
 * Resolved and Any have none: they are history, not a queue.
 */

import { html, cx } from "../../../core/dom.js";
import { count, plural } from "../../../core/format.js";
import { Empty } from "../../../widgets/widgets.js";

/* The three states the schema now has, and the fourth entry that is not a state.
 *
 * `new` leads because it is what the correlator creates and what an untriaged appliance is full of
 * (DECISIONS #254). The titles say what each state MEANS rather than repeating its name: "open" and
 * "new" are not self-explanatory to somebody who has just been handed the console. */
export const SEARCH_NOTE =
  "These are search results, not the live list: they were matched by the server when you typed " +
  "and they do not update on their own. The tab above narrows them. Clear the box to go back to " +
  "the live list.";

export const TABS = [
  ["new", "New", "Formed by the model, and nobody has looked at it yet"],
  // v0.27.0 (ADR #428): alarms the model would have added to a confirmed (Open) situation. They
  // wait here for an operator's answer instead of changing confirmed work behind their back.
  ["pending", "Pending", "The model proposes adding these alarms to an Open situation; accept or reject"],
  ["open", "Open", "An operator has confirmed it; the model never changes it"],
  ["resolved", "Resolved", "It has left — and the card says why"],
  ["", "Any", "Every situation this appliance currently holds"],
];


/** The states as one row of tabs, each with how many are waiting in it. */
export function StateTabs({ stats, status, onPick }) {
  const counts = stats ? { new: stats.new_situations, pending: stats.pending_situations,
    open: stats.working_situations } : {};
  return html`<div class="tabs" role="tablist" aria-label="Situation state">
    ${TABS.map(([value, label, hint]) => html`<button key=${value} type="button" role="tab"
        id=${`tab-${value || "any"}`} class=${cx("tab", status === value && "tab-on")}
        aria-selected=${status === value ? "true" : "false"} aria-controls="sits" title=${hint}
        onClick=${() => onPick(value)}>${label}${counts[value] == null ? null
          : html` <b class=${cx("tab-n", counts[value] > 0 && value !== "open" && "tab-n-hot")}>${count(counts[value])}</b>`}</button>`)}
  </div>`;
}

/** What an empty list says: no match, or a quiet queue — and where the open work is. */
export function NoRows({ query, status, stats, onPick }) {
  const quiet = !query && status === "new";
  const working = quiet && stats ? stats.working_situations || 0 : 0;
  const waiting = quiet && stats ? stats.pending_situations || 0 : 0;
  return html`<${Empty} icon=${quiet ? "check" : "search"}
    title=${query ? "No situation matches." : quiet ? "Nothing new." : "None here."}
    will=${quiet ? "Alarms that belong together appear here as one situation." : null}>
    ${waiting ? html`<button type="button" class="primary" onClick=${() => onPick("pending")}>${plural(waiting, "pending answer")}</button>` : null}
    ${working ? html`<button type="button" onClick=${() => onPick("open")}>${plural(working, "open situation")}</button>` : null}
  <//>`;
}
