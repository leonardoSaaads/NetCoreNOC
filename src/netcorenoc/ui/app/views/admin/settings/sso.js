/* Settings → Single sign-on: the organization's identity provider (ADRs #570-#574).
 *
 * In the order it is set up: the provider and what to give it, what each group gives, who may still
 * use a password, a test, and only then the switch. The test is a whole sign-in with what is typed
 * here, in a window of its own; it says what the provider sent and what this console would do with
 * it, and the server refuses to switch on a connection no test signed in with. Saving asks who is
 * there again: whoever decides which provider is trusted decides who is an administrator here.
 *
 * The client secret is write-only, and typed again when the issuer changes: a stored secret goes
 * only where it was given for. Groups are `ssogroups.js`, provisioning `ssoscim.js`, and the steps
 * at each provider `ssoguides.js`.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { can, session } from "../../../core/session.js";
import { plural, relative } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { Fold } from "../../../widgets/fold.js";
import { Loading, Failed } from "../../../widgets/widgets.js";
import { ProviderWindow } from "../../../signin/provider.js";
import { StepUp } from "../../../signin/stepup.js";
import { SaveBar, SetCard, SetHead, SetRow } from "./setrows.js";
import { SsoGroups, plainRules } from "./ssogroups.js";
import { SsoGuide } from "./ssoguides.js";
import { CopyLine, Provisioning } from "./ssoscim.js";

/** What a test proves: with any of these changed, another test is due. */
const CONNECTION = ["issuer", "client_id", "client_secret", "ca_pem", "public_url", "scopes",
  "username_claim", "groups_claim", "second_factor", "acr"];
const FIELDS = ["enabled", "name", ...CONNECTION, "passwords", "rules"];

const enrolment = () => ((session() || {}).twoFactor || {}).enrolled ? "enrolled" : "not-enrolled";
const pick = (from, names) => Object.fromEntries(names.map((n) => [n, from[n]]));

function draftOf(data) {
  const here = (globalThis.location && globalThis.location.origin) || "";
  return { ...pick(data, FIELDS), client_secret: null, public_url: data.public_url || here };
}
const bodyOf = (draft) => ({ ...draft, rules: plainRules(draft.rules) });
const connectionOf = (draft) => JSON.stringify(pick(draft, CONNECTION));

/** What the test sign-in brought back, and what it would do here. */
export function TestReport({ said, secondFactor }) {
  const row = (ok, name, value, advice) => html`<li class=${ok ? "is-ok" : "is-off"}>
    <${Icon} name=${ok ? "check" : "warn"} /><span><b>${name}</b> ${value}${ok || !advice ? null
      : html`<small>${advice}</small>`}</span></li>`;
  const { groups, second_factor: factor } = said;
  return html`<ul class="sso-report" role="status">
    ${row(true, "Signed in as", `${said.username}${said.name ? ` (${said.name})` : ""}`)}
    ${row(groups != null && groups.length > 0, "Groups:", groups == null ? "none were sent" : groups.join(", ") || "none",
      "Have the provider send them, in the claim named under Details.")}
    ${row(said.role != null, "Here they would be:", said.role || "nobody — no group of theirs gives a role",
      "Give one of these groups a role above.")}
    ${row(factor != null || secondFactor === "provider", "Second factor:", factor || "the provider does not say",
      "With “It must say one was used”, this sign-in would be refused. Set one up there, or trust the provider to ask.")}
    ${row(said.confirms, "Asks again before what matters:", said.confirms ? "yes" : "no",
      "Its sign-in does not say when it happened (the auth_time claim): people it signs in could not confirm an act here.")}
  </ul>`;
}

export class SsoPanel extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, error: null, draft: null, proof: null, saving: false, outcome: null };
  }

  componentDidMount() { this.load(); }

  async load() {
    try {
      const data = await get("/api/sso");
      this.setState({ data, draft: draftOf(data), error: null, proof: null, saving: false });
    } catch (error) {
      this.setState({ error });
    }
  }

  set(patch) { this.setState({ draft: { ...this.state.draft, ...patch }, outcome: null, saving: false }); }

  dirty() { return JSON.stringify(bodyOf(this.state.draft)) !== JSON.stringify(bodyOf(draftOf(this.state.data))); }

  /** Whether what is typed is what a test signed in with: the last one, or the one saved. */
  proven() {
    const { data, draft, proof } = this.state;
    const now = connectionOf(draft);
    return (proof && proof.of === now) || (data.tested && now === connectionOf(draftOf(data)));
  }

  async save(stepup) {
    const { draft, proof } = this.state;
    const tested = proof && proof.of === connectionOf(draft) ? proof.flow : null;
    const out = await post("/api/sso", { ...bodyOf(draft), tested, stepup });
    const { changed, lost } = out.people_moved;
    const moved = [changed.length && `${plural(changed.length, "person", "people")} changed role or reach`,
      lost.length && `${lost.join(", ")} lost access`].filter(Boolean).join("; ");
    await this.load();
    this.setState({ outcome: { ok: true, text: `Saved.${moved ? ` ${moved}.` : ""}` } });
  }

  field(name, label, help, extra = {}) {
    const { draft } = this.state;
    const id = `sso-${name}`;
    return html`<${SetRow} label=${label} help=${help} htmlFor=${id}>
      <input id=${id} class=${cx("set-wide", extra.mono && "mono")} type=${extra.type || "text"} value=${draft[name] ?? ""}
        placeholder=${extra.placeholder} autocomplete=${extra.autocomplete || "off"} spellcheck=${false}
        onInput=${(e) => this.set({ [name]: extra.secret ? e.currentTarget.value || null : e.currentTarget.value })} />
    <//>`;
  }

  provider(data, draft) {
    const base = draft.public_url.trim().replace(/\/+$/, "");
    const details = [draft.ca_pem && "private authority", draft.scopes && `asks for ${draft.scopes}`,
      `username in ${draft.username_claim}`, `groups in ${draft.groups_claim}`].filter(Boolean).join(" · ");
    return html`<${SetCard} id="sso-provider" title="Your identity provider"
        note="Keycloak, Microsoft Entra ID, Okta or any OpenID Connect provider. One that speaks only SAML joins through Keycloak.">
      ${this.field("public_url", "This console's address", "Where people reach it, over https.", { mono: true, placeholder: "https://noc.example.com" })}
      <${SetRow} label="Give the provider these" help="It refuses to send people anywhere else.">
        <div class="set-wide"><${CopyLine} label="Redirect address" value=${base + data.paths.redirect} />
          <${CopyLine} label="Back-channel logout" value=${base + data.paths.logout} />
          <${SsoGuide} /></div>
      <//>
      ${this.field("name", "Name", "The button says “Sign in with …”.", { placeholder: "Keycloak" })}
      ${this.field("issuer", "Issuer", "Its address, exactly as the provider writes it.", { mono: true, placeholder: "https://login.example.com/realms/acme" })}
      ${this.field("client_id", "Client ID", null, { mono: true, placeholder: "netcorenoc" })}
      ${this.field("client_secret", "Client secret", data.client_secret_set
        ? "One is saved. Type another to replace it, or again if the issuer changes." : "Kept sealed; never shown again.",
        { type: "password", secret: true, autocomplete: "new-password", placeholder: data.client_secret_set ? "••••••••" : "" })}
      <${SetRow} label="Second factor" htmlFor="sso-2fa" help="Everyone here has one. A provider either says a sign-in used it, or is trusted to ask.">
        <select id="sso-2fa" class="set-wide" value=${draft.second_factor} onChange=${(e) => this.set({ second_factor: e.currentTarget.value })}>
          <option value="proved">It must say one was used</option>
          <option value="provider">I trust the provider to ask for one</option></select>
      <//>
      <div class="sso-fold"><${Fold} icon="settings" title="Details" value=${details}>
        ${this.field("groups_claim", "Groups claim", "Where the token holds the groups; a dot goes one level down (resource_access.noc.roles).", { mono: true })}
        ${this.field("username_claim", "Username claim", "Each person's name here.", { mono: true })}
        ${this.field("scopes", "More scopes", "Asked for beside openid, profile and email.", { mono: true, placeholder: "groups" })}
        ${this.field("acr", "Sign-in levels", "Asked for (acr_values), and accepted as proof of a second factor.", { mono: true })}
        <${SetRow} label="Private certificate authority" htmlFor="sso-ca" help="In PEM, when the provider's certificate is signed by your own.">
          <textarea id="sso-ca" class="set-wide mono" rows="3" value=${draft.ca_pem} placeholder="-----BEGIN CERTIFICATE-----"
            onInput=${(e) => this.set({ ca_pem: e.currentTarget.value })}></textarea>
        <//>
      <//></div>
    <//>`;
  }

  passwords(data, draft) {
    const { username, ready, used_at: usedAt } = data.emergency;
    const way = (value, title, text) => html`<label class="check-row"><input type="radio" name="sso-passwords"
      checked=${draft.passwords === value} disabled=${value === "emergency" && !ready && draft.passwords !== value}
      onChange=${() => this.set({ passwords: value })} /><span><b>${title}</b> ${text}</span></label>`;
    return html`<${SetCard} id="sso-passwords" title="Passwords"
        note="The super admin always keeps one: they are who gets in when the provider does not answer.">
      <div class="sso-ways">
        ${way("everyone", "Whoever has one may use it.", "Accounts made here, beside the provider's.")}
        ${way("emergency", `Only ${username || "the super admin"}, for emergencies.`,
          "Every such sign-in is written in the audit log and every admin is told by email.")}
        ${ready ? null : html`<p class="set-warn"><${Icon} name="warn" /> ${username || "The super admin"} could not get in today:
          they must sign in once, choose their password and set up an authenticator first.</p>`}
        ${usedAt ? html`<p class="muted acct-lead">Last used ${relative(usedAt)}.</p>` : null}
      </div>
    <//>`;
  }

  test(draft) {
    const { proof } = this.state;
    const current = proof && proof.of === connectionOf(draft) ? proof : null;
    const proven = this.proven();
    return html`<${SetCard} id="sso-test" title="Test, then switch on" note="Sign in once yourself with what is written above. Nothing is saved by it.">
      <div class="sso-ways">
        <${ProviderWindow} name=${draft.name || "the provider"} label=${proven ? "Test again" : "Test the sign-in"}
          begin=${() => post("/api/sso/test", bodyOf(draft))} explain=${(out) => out.detail}
          onDone=${(flow, out) => this.setState({ proof: { flow, of: connectionOf(draft), said: out.said } })} />
        ${current ? html`<${TestReport} said=${current.said} secondFactor=${draft.second_factor} />` : null}
        <label class="check-row"><input type="checkbox" id="sso-on" checked=${draft.enabled}
          disabled=${!proven && !draft.enabled} onChange=${(e) => this.set({ enabled: e.currentTarget.checked })} />
          <span><b>Offer “Sign in with ${draft.name || "…"}”</b> on the sign-in screen.${proven ? ""
            : draft.enabled ? " Test it again first: the connection changed." : " Test it first."}</span></label>
      </div>
    <//>`;
  }

  render(_props, { data, error, draft, proof, saving, outcome }) {
    if (error) return html`<${Failed} error=${error} retry=${() => this.load()} what="the single sign-on settings" />`;
    if (!data) return html`<${Loading} label="Reading the single sign-on settings" />`;
    const writable = can("config.write");
    const dirty = writable && this.dirty();
    const seen = [...new Set([...data.pushed_groups.map((g) => g.name), ...data.seen_groups,
      ...((proof && proof.said.groups) || [])])].sort();
    return html`<div class="set-stack sso">
      <${SetHead} icon="shield" title="Single sign-on"
          note="People sign in with your organization's accounts, and their groups decide what they may do here.">
        <span class=${cx("badge", data.enabled && "badge-ok")}>${data.enabled ? "On" : "Off"}${data.people
          ? ` · ${plural(data.people, "person", "people")}` : ""}${data.without_access ? ` · ${data.without_access} without access` : ""}</span>
      <//>
      <fieldset class="as-is set-stack" disabled=${!writable}>
        ${this.provider(data, draft)}
        <${SsoGroups} rules=${draft.rules} seen=${seen} name=${draft.name} onChange=${(rules) => this.set({ rules })} />
        ${this.passwords(data, draft)}
        ${writable ? this.test(draft) : null}
      </fieldset>
      ${saving ? html`<${StepUp} secondFactor=${enrolment()} title="Confirm: who may sign in" action="Save"
          consequence=${data.enabled && !draft.enabled ? `Everyone signed in with ${data.name} is signed out.` : ""}
          onCancel=${() => this.setState({ saving: false })} onConfirm=${(s) => this.save(s)} />`
        : html`<${SaveBar} dirty=${dirty} outcome=${outcome} saveLabel="Save…" onSave=${() => this.setState({ saving: true })}
            onDiscard=${() => this.setState({ draft: draftOf(data), proof: null, outcome: null })} />`}
      ${data.issuer ? html`<${Provisioning} data=${data} writable=${writable} onChanged=${() => this.load()} />` : null}
    </div>`;
  }
}
