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
 * ## Three tabs: what is the appliance's alone (ADR #525)
 *
 * **Single sign-on** (the organization's identity provider; ADR #570), **Email** (the SMTP server recovery links go through; ADR #445) and **System** (the three classes
 * above, in `settings/system.js` since ADR #516). Everything that belongs to one network is that
 * broker's: which model decides, its judge, its site training and its autonomy are Brokers → a
 * broker → Learning, and what its devices may send is Brokers → a broker → SNMP. The tabs that used
 * to be here keep their addresses (`?tab=correlation|autonomy|search|snmp`, `#/scorer`): each
 * opens the matching screen of a broker, so a bookmark still lands.
 */

import { html, cx } from "../../../core/dom.js";
import { can } from "../../../core/session.js";
import { EmailPanel } from "./email.js";
import { Icon } from "../../../widgets/icons.js";
import { brokerAlias } from "../../broker/brokers/brokers.js";
import { SsoPanel } from "./sso.js";
import { SystemSettings } from "./system.js";

const TABS = [
  ["system", "System", "config.read", SystemSettings, "settings"],
  ["sso", "Single sign-on", "config.read", SsoPanel, "shield"],
  ["email", "Email", "config.read", EmailPanel, "mail"],
];

/** The tabs that became each broker's own (ADR #525): the old address opens a broker's screen.
 *  SNMP opens the Default broker's, whose policy was the one this tab showed. */
const MOVED = {
  correlation: brokerAlias(null, "learning", { view: "models" }, true),
  autonomy: brokerAlias(null, "learning", { view: "autonomy" }, true),
  search: brokerAlias(null, "learning", { view: "training" }, true),
  snmp: brokerAlias(null, "snmp", {}, true),
};

export function Settings(props) {
  const asked = (props.query && props.query.get("tab")) || props.tab || "system";
  if (MOVED[asked]) {
    const Moved = MOVED[asked];
    const query = new URLSearchParams(String(props.query ?? ""));
    query.delete("tab");  // the Settings tab named it; the broker's screen has its own `view`
    if (asked === "snmp") query.set("broker", "1");
    return html`<${Moved} ...${props} query=${query} />`;
  }
  const allowed = TABS.filter(([, , cap]) => can(cap));
  const tab = allowed.find(([key]) => key === asked) || allowed[0];
  if (!tab) return null;
  const Body = tab[3];
  return html`<div class="settings">
    <div class="access-tabs" role="tablist" aria-label="Settings">
      ${allowed.map(([key, label, , , icon]) => html`<button type="button" key=${key} role="tab"
        aria-selected=${tab[0] === key} class=${cx("access-tab", tab[0] === key && "on")}
        onClick=${() => props.navigate(`#/settings?tab=${key}`)}><${Icon} name=${icon} /> ${label}</button>`)}
    </div>
    <p class="hint settings-moved">Models, autonomy, site training and SNMP are each network's own:${" "}
      <a href="#/brokers">Brokers</a> → a broker.</p>
    <${Body} key=${tab[0]} query=${props.query} navigate=${props.navigate} />
  </div>`;
}
