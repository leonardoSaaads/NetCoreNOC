/* The controls that NARROW the list: the counts, the search box and the four tabs.
 *
 * **Split out of `views/broker/situations/situations.js` in v0.16.4**, on a seam that release created and then had
 * to honour. That module's own header says it owns *"finding a situation — the list, the three
 * tabs and the search"*, and this release added a fourth narrowing control (the count cards, which
 * are filters rather than figures) and gave all of them a bordered block to sit in. At 19 006
 * bytes the file went past the module-graph guard's ceiling — a third of the 52 738-byte file
 * v0.12.0 replaced — and the honest repair to a file over budget is to notice what it had become
 * two of. The screen keeps the **list**; this keeps everything that decides which rows are in it.
 *
 * ## Why the tiles are here rather than on the Overview (item 3)
 *
 * They were five tiles on the Overview — active alarms, open situations, devices, alarm classes,
 * p95 latency — where an operator reads a number and then navigates somewhere else to act on it.
 * Three arrive here instead, and the difference is not where they sit: **each one is a filter**.
 * Pressing *New* selects the New tab, which is the gesture the number was making an operator want.
 * A tile that only displays is a tile that costs a screen row for nothing.
 *
 * ## Why the counts come from the server and not from the list beside them
 *
 * The live list this screen renders is capped at **50 rows**, so counting the statuses in it would
 * report a floor and call it a count — the invented number the health control refuses one file
 * over. `new_situations` and `working_situations` are two more `COUNT(*)` on a route that already
 * ran five, scoped by the same rule the listing uses.
 *
 * ## The block, and what the maintainer reported about it (item 5)
 *
 * *"Too small, crowded, and touching the table."* The third was structural: the tab row sat 12 px
 * above the first card with nothing between them, so it read as part of that situation rather than
 * as a filter over all of them. The field now takes the row, the tabs are one segmented control
 * with a shared border, and the whole thing is a bordered header with space under it.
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


/**
 * The three counts an operator working situations needs, **on the screen where they act on them**
 * (v0.16.4, item 3).
 *
 * They were five tiles on the Overview — active alarms, open situations, devices, alarm classes,
 * p95 latency — where an operator reads them and then navigates somewhere else to do anything
 * about them. Three arrive here instead, and the difference is not where they sit: **each one is a
 * filter**. Pressing *New* selects the New tab, which is the gesture the number was making an
 * operator want. A tile that only displays is a tile that costs a screen row for nothing.
 *
 * **Every figure is counted server-side over the whole estate and scoped by the same rule the
 * listing uses.** The live list this screen renders from is capped at 50 rows, so counting the
 * statuses in it would report a floor and call it a count — which is the invented number the
 * health control refuses one file over. `new_situations` and `working_situations` are two more
 * `COUNT(*)` on a route that already ran five.
 *
 * `devices`, `classes` and the p95 latency do not follow them here. They are facts about the
 * appliance rather than about the queue, they are still on the Overview, and the health control in
 * the top bar holds the latency now — on every screen rather than on one.
 */
export function Counts({ stats, status, onPick }) {
  if (!stats) return null;
  const tiles = [
    ["active alarms", stats.active_alarms, null, "alarm",
     "Alarms the appliance believes are still on. Not situations — one situation can hold many."],
    ["new", stats.new_situations, "new", "warn",
     "Formed by the model and nobody has looked at them yet. This is the queue."],
    ["pending", stats.pending_situations, "pending", "warn",
     "Alarms the model proposes adding to a confirmed situation. They wait for your answer."],
    ["open", stats.working_situations, "open", null,
     "Confirmed by an operator. The model never adds to them on its own."],
  ];
  return html`<div class="stat-row count-cards">
    ${tiles.map(([label, value, tab, tone, why]) => {
      const selected = tab != null && tab === status;
      // A tile that filters is a BUTTON, and one that does not is a div. The difference is not
      // decoration: a control an operator can press must be reachable by keyboard and must say
      // what pressing it does, and a `<div onClick>` is neither.
      if (tab == null) {
        return html`<div key=${label} class=${cx("stat", tone && `stat-${tone}`)} title=${why}>
          <div class="stat-value">${count(value ?? 0)}</div>
          <div class="stat-label">${label}</div>
        </div>`;
      }
      return html`<button key=${label} type="button"
          class=${cx("stat", "stat-filter", tone && `stat-${tone}`, selected && "stat-on")}
          aria-pressed=${selected ? "true" : "false"}
          title=${`${why} Press to show only these.`}
          onClick=${() => onPick(tab)}>
        <div class="stat-value">${count(value ?? 0)}</div>
        <div class="stat-label">${label}</div>
      </button>`;
    })}
  </div>`;
}

/** What an empty list says: no match for this filter, or a quiet network (moved from the list). */
export function NoRows({ query, status }) {
  const quiet = !query && status === "new";
  return html`<${Empty}
    title=${quiet ? "The network is quiet." : "No situations match this filter."}
    will=${query
      ? "The search reads the operator's name, the derived name, the device, the trap OID " +
        "and the instance — and only the ones your account is shown. Clearing the box " +
        "returns to the live list."
      : !quiet
      ? "Clearing the filter will show everything the appliance currently holds."
      : "Situations appear here the moment two or more alarms correlate. Nothing has to be " +
        "configured first: the appliance learns alarm classes, network elements and their " +
        "affinities from the trap stream itself."}
    meanwhile=${quiet
      ? "Point your devices' trap destination at this appliance. The Alarm classes screen " +
        "fills in as soon as the first trap arrives, before any grouping happens."
      : null} />`;
}
