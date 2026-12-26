/* What each of the provider's groups gives here (ADR #571): a role, and the brokers and customers
 * it reaches. Someone in several groups holds the highest role, and reaches what the groups of that
 * role reach together. In none of them, they cannot sign in.
 */

import { html, Component } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";
import { plural } from "../../../core/format.js";
import { AccessScope } from "../people/custscope.js";
import { RoleSwitch } from "../people/people.js";
import { SetCard } from "./setrows.js";

/** The rules as the server takes them: the picker's lists carry a mark of their own. */
export const plainRules = (rules) => rules.map(({ group, role, brokers, customers }) => ({ group, role,
  brokers: brokers == null ? null : [...brokers], customers: customers == null ? null : [...customers] }));

const plane = (list, one) => (list == null ? `every ${one}` : list.length ? plural(list.length, one) : `no ${one}`);
const reach = (rule) => (rule.brokers == null && rule.customers == null ? "Everything"
  : `${plane(rule.brokers, "broker")}, ${plane(rule.customers, "customer")}`);

export class SsoGroups extends Component {
  constructor(props) {
    super(props);
    this.state = { open: null };
  }

  put(at, patch) {
    this.props.onChange(this.props.rules.map((rule, i) => (i === at ? { ...rule, ...patch } : rule)));
  }

  render({ rules, seen, name, onChange }, { open }) {
    const free = seen.filter((g) => !rules.some((r) => r.group === g));
    return html`<${SetCard} id="sso-groups" title="What each group gives"
        note=${`People in none of these cannot sign in. ${name || "The provider"} says who is in which; a change there takes hold at the next sign-in, or at once with provisioning.`}>
      <datalist id="sso-seen">${free.map((g) => html`<option key=${g} value=${g}></option>`)}</datalist>
      <ul class="sso-rules">
        ${rules.map((rule, i) => html`<li key=${i} class="sso-rule">
          <div class="sso-rule-line">
            <input class="mono" list="sso-seen" value=${rule.group} maxlength="256" placeholder="noc-operators" spellcheck=${false}
              aria-label=${`Group ${i + 1}`} onInput=${(e) => this.put(i, { group: e.currentTarget.value })} />
            <${RoleSwitch} value=${rule.role} name=${`Role of ${rule.group || `group ${i + 1}`}`} onChange=${(role) => this.put(i, { role })} />
            <button type="button" class="linkish" aria-expanded=${open === i}
              onClick=${() => this.setState({ open: open === i ? null : i })}>${reach(rule)}</button>
            <button type="button" class="btn-ghost" title="Remove this group" aria-label=${`Remove ${rule.group || `group ${i + 1}`}`}
              onClick=${() => { this.setState({ open: null }); onChange(rules.filter((_r, at) => at !== i)); }}><${Icon} name="cross" /></button>
          </div>
          ${open === i ? html`<div class="sso-rule-reach"><${AccessScope} value=${{ brokers: rule.brokers, customers: rule.customers }}
            onChange=${(next) => this.put(i, next)} /></div>` : null}
        </li>`)}
      </ul>
      <div class="sso-add">
        <button type="button" onClick=${() => onChange([...rules, { group: "", role: "viewer", brokers: null, customers: null }])}>Add a group</button>
        ${free.slice(0, 6).map((g) => html`<button type="button" key=${g} class="chip-static chip-new"
          onClick=${() => onChange([...rules, { group: g, role: "viewer", brokers: null, customers: null }])}>+ ${g}</button>`)}
      </div>
    <//>`;
  }
}
