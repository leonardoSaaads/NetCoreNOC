/* Settings — **the screen where principle 9 either lives or dies quietly** (draft §6, §7).
 *
 * Three things this screen owes an operator, and each is structural rather than stylistic:
 *
 *   1. **Three columns, always** (§7.1): environment default, database override, effective value.
 *      An operator's real question during an incident is *"why is this value what it is?"*, and
 *      two sources with one displayed number cannot answer it. A two-source configuration that
 *      hides its precedence is more dangerous than a one-source one.
 *   2. **An impact statement per setting** (§7.2), following the retention precedent — *lowering
 *      retention deletes rows and there is no rollback* — and a preview before anything
 *      destructive.
 *   3. **What needs a restart, said honestly** (§7.3). `Settings` is read once at startup and
 *      never mutated, so most of it does. A settings page that accepted a new `trap_port` and
 *      appeared to succeed, while the receiver kept listening on the old one, is worse than no
 *      settings page: the operator believes traps are arriving.
 *
 * The three classes are *visibly* different, not differently styled: a structural value is a
 * fact with no control, never a greyed-out input. A greyed input says "you may not"; a fact says
 * "this is what is true", and they are different sentences (§6.1).
 *
 * ## Six tabs (v0.26.0, ADR #414; renamed in v0.27.0; two added in v0.30.0)
 *
 * **Models** (who decides links: the league's champion, chosen by the judge or pinned by an admin;
 * the fail-safe formula, folded), **Autonomy** (four grades and the self-suspension trigger),
 * **Site training** (the in-product search that adapts the GAM to this site's labels), **SNMP**
 * (what the trap receiver accepts — versions, communities, SNMPv3 users; ADR #444), **Email** (the
 * SMTP server recovery links go through; ADR #445) and **System** (the three classes above, in
 * `parts/system.js` since ADR #516, as sections beside a side navigation). Each
 * tab opens with what it is for, reads only what it shows, and keeps its place in the address
 * (`?tab=`).
 */

import { html, cx } from "../../dom.js";
import { can } from "../../session.js";
import { Autonomy } from "./parts/autonomy.js";
import { SnmpPanel } from "./parts/snmp.js";
import { EmailPanel } from "./parts/email.js";
import { Icon } from "../../icons.js";
import { Correlation } from "../broker/parts/decider.js";
import { SearchPanel } from "../broker/parts/searchpanel.js";
import { brokerList } from "../../brokers.js";
import { SystemSettings } from "./parts/system.js";

// The key stays `correlation` so every address written since v0.26.0 (and `#/scorer`) still lands
// here; the label says what the tab is about now (v0.27.0): the models and how one is chosen.
// ADR #495: where networks are separated, Models and Site training are each broker's own — Brokers
// → a broker → Learning — and these two tabs are not offered here (`separated`).
const TABS = [
  ["correlation", "Models", "scorer.read", Correlation, "scorer", true],
  ["autonomy", "Autonomy", "scorer.read", Autonomy, "auto", true],
  ["search", "Site training", "model.read", SearchPanel, "cpu", true],
  ["snmp", "SNMP", "config.read", SnmpPanel, "signal"],
  ["email", "Email", "config.read", EmailPanel, "mail"],
  ["system", "System", "config.read", null, "settings"],
];

export function Settings(props) {
  const asked = (props.query && props.query.get("tab")) || props.tab || "correlation";
  const separated = can("brokers.read") && (brokerList() || []).length > 1;
  const allowed = TABS.filter(([, , cap, , , perBroker]) => can(cap) && !(perBroker && separated));
  const tab = allowed.find(([key]) => key === asked) || allowed[0];
  if (!tab) return null;
  const Body = tab[3] || SystemSettings;
  return html`<div class="settings">
    <div class="access-tabs" role="tablist" aria-label="Settings">
      ${allowed.map(([key, label, , , icon]) => html`<button type="button" key=${key} role="tab"
        aria-selected=${tab[0] === key} class=${cx("access-tab", tab[0] === key && "on")}
        onClick=${() => props.navigate(`#/settings?tab=${key}`)}><${Icon} name=${icon} /> ${label}</button>`)}
    </div>
    ${separated ? html`<p class="hint">Which model decides, site training and autonomy are each broker's own:${" "}
      <a href="#/brokers">Brokers</a> → a broker → Learning.</p>` : null}
    <${Body} key=${tab[0]} />
  </div>`;
}
