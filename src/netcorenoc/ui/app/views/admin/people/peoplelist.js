/* People & access — the list of people, as a table with its columns aligned (ADR #513).
 *
 * One row per person, under a header, as Grafana and Paperclip list users: who (photo, name,
 * username), role, what they reach — every broker and NOC customer, or how many of each, and
 * whether their permissions are the role's or custom — whether they have two-factor, and when they
 * were added. The super admin's row says so, with a crown. On a phone the access and the dates fold
 * under the name. Choosing a row opens the person. An account the identity provider signs in says
 * so, and one it switched off or gives no access says that (ADR #571).
 */

import { html, Component } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";
import { Avatar } from "../../../widgets/avatar.js";
import { session } from "../../../core/session.js";
import { plural, relative, timeTitle } from "../../../core/format.js";
import { accessOf } from "./people.js";

/** One plane's reach in a word: every, a count, or none. */
function reach(list, one, none) {
  if (list == null) return `All ${one}s`;
  return list.length ? plural(list.length, one) : none;
}

/** Brokers and NOC customers this person reaches, as two chips; the super admin, as one. */
export function AccessChips({ user }) {
  if (user.owner) {
    return html`<span class="badge badge-owner" title="Every broker and every customer, always">
      <${Icon} name="crown" /> Super admin · everything</span>`;
  }
  const a = user.access || {};
  const chip = (icon, label, list, one, none) => html`<span
    class=${list == null ? "pl-chip" : list.length ? "pl-chip pl-some" : "pl-chip pl-none"}
    title=${`${label}: ${reach(list, one, none)}`}><${Icon} name=${icon} /> ${reach(list, one, none)}</span>`;
  return html`${chip("graph", "Brokers", a.brokers, "broker", "No broker")}
    ${chip("headset", "NOC", a.customers, "customer", "No NOC")}`;
}

/** The second factor: this console's own, or the provider's to ask for. */
function Factor({ user, name }) {
  if (user.sso) return html`<span class="muted">At ${name}</span>`;
  return user.two_factor ? html`<span class="pl-ok"><${Icon} name="check" /> On</span>`
    : html`<span class="warn-text"><${Icon} name="warn" /> Not yet</span>`;
}

export class PeopleList extends Component {
  constructor(props) {
    super(props);
    this.state = { q: "" };
  }

  render({ users, rbac, provider, onOpen }, { q }) {
    const through = provider ? provider.name : "Single sign-on";
    const me = session();
    const needle = q.trim().toLowerCase();
    const shown = users.filter((u) => !needle || [u.username, u.display_name, u.role]
      .some((v) => v && v.toLowerCase().includes(needle)));
    return html`<div class="people">
      <div class="people-bar">
        <input type="search" placeholder="Search people" aria-label="Search people" value=${q}
          onInput=${(e) => this.setState({ q: e.currentTarget.value })} />
        <button type="button" class="primary" onClick=${() => onOpen("new")}>Add user</button>
      </div>
      <div class="pl-table" role="table" aria-label="People">
        <div class="pl-row pl-head" role="row">
          <span role="columnheader">Person</span><span role="columnheader">Role</span>
          <span role="columnheader">Reaches</span><span role="columnheader">Two-factor</span>
          <span role="columnheader">Added</span>
        </div>
        ${shown.map((u) => {
          const access = accessOf(rbac, u.role, `user:${u.id}`);
          return html`<button type="button" class="pl-row" role="row" key=${u.id} onClick=${() => onOpen(u.id)}>
            <span class="pl-person" role="cell">
              <${Avatar} id=${u.id} digest=${u.avatar} name=${u.display_name} username=${u.username} size=${36} />
              <span class="person-id"><b>${u.display_name || u.username}</b>
                <span class="muted">@${u.username}${u.username === me.user ? " · you" : ""}</span></span>
            </span>
            <span role="cell"><span class=${`role-pill role-${u.role}`}>${u.role}</span>
              ${u.disabled ? html` <span class="badge badge-warn">No access</span>` : null}</span>
            <span class="pl-access" role="cell"><${AccessChips} user=${u} />
              ${access && access.custom ? html`<span class="badge badge-warn" title="Permissions narrowed for this person">
                custom permissions</span>` : null}</span>
            <span class="pl-2fa" role="cell"><${Factor} user=${u} name=${through} /></span>
            <span class="pl-added muted" role="cell" title=${timeTitle(u.created_at)}>
              ${u.must_change_password ? "must set password" : relative(u.created_at)}</span>
          </button>`;
        })}
      </div>
      ${shown.length ? null : html`<p class="muted">No one matches.</p>`}
    </div>`;
  }
}
