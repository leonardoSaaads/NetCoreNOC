/* NOC → a customer → Communications: its email, the mailbox the customer's cases write from (ADRs #481, #500, #510).
 *
 * The mailbox is one channel among the customer's others (its plugins: a chat, a ticket system), so
 * it is the first card of one shelf (ADR #591). Whom a message goes to is chosen per email, on each
 * case's feed (Send email, Reply, Reply all). ADR #510 sets the mailbox up **here**, in three steps — provider, account,
 * test and save (`mailwizard.js`) — with its own login: the wizard tries the mailbox without
 * storing anything, and Save seals the login in the vault as this customer's SMTP (and IMAP)
 * credential. Access is for the customer's hosts. Replies are read every minute onto the case's
 * feed (a waiting case goes back to the queue); the log says what was sent, read, or refused.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { session } from "../../../core/session.js";
import { MailWizard, ProviderMark } from "../../../widgets/mailwizard.js";
import { PluginShelf } from "../plugins/pluginshelf.js";

const OUTCOME = {
  sent: ["Sent", "ok"], failed: ["Not sent", "alarm"], posted: ["On the case", "ok"],
  unmatched: ["No case", "warn"], refused: ["Refused", "warn"],
};
/** A stored server back to the provider it most likely is, for the wizard to start on. */
const HOSTS = { "smtp.gmail.com": "gmail", "smtp-mail.outlook.com": "outlook", "smtp.office365.com": "microsoft",
  "smtp.mail.yahoo.com": "yahoo", "smtp.mail.me.com": "icloud", "smtp.zoho.com": "zoho" };
const SMTP_SEC = { STARTTLS: "starttls", SMTPS: "tls", plain: "none" };
const IMAP_SEC = { IMAPS: "tls", STARTTLS: "starttls" };

/** The wizard's starting point from what is saved. */
function initialOf(d) {
  const s = d.smtp || {};
  const i = d.imap || {};
  return { provider: HOSTS[s.host] || (s.host ? "custom" : "gmail"), sender: d.sender, sender_name: d.sender_name,
    host: s.host || "", port: s.port || 587, security: SMTP_SEC[s.protocol_version] || "starttls",
    imap_host: i.host || "", imap_port: i.port || 993, imap_security: IMAP_SEC[i.protocol_version] || "tls",
    reads: !!d.imap, password_set: !!d.smtp };
}

/** The body the account routes take, from the wizard's draft. */
function account(draft) {
  return { provider: draft.provider, sender: draft.sender, sender_name: draft.sender_name, username: draft.username,
    password: draft.password, auth: draft.auth, oauth_client_id: draft.oauth_client_id, oauth_tenant: draft.oauth_tenant,
    flow: draft.flow, smtp_host: draft.host, smtp_port: Number(draft.port), smtp_security: draft.security,
    imap_host: draft.imap_host, imap_port: Number(draft.imap_port), imap_security: draft.imap_security };
}

export class CustomerMail extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, error: null, changing: false };
  }

  componentDidMount() { this.load(); }

  async load() {
    try {
      const data = await get(`/api/noc/customers/${this.props.c.id}/mail`);
      this.setState({ data, error: null, changing: false });
    } catch (error) {
      this.setState({ error: error.message });
    }
  }

  /** The mailbox, as the first of this customer's channels: who it is, and that both ways work. */
  mailbox(data) {
    const s = data.smtp;
    const act = data.custodian ? html`<button type="button" class=${cx(!s && "primary")}
      onClick=${() => this.setState({ changing: true })}>${s ? "Change" : "Set up"}</button>` : null;
    const way = (ok, word, title) => html`<span class=${cx("chan-way", ok ? "is-ok" : "is-off")} title=${title}><${Icon}
      name=${ok ? "check" : "cross"} /> ${word}</span>`;
    if (!s) {
      return html`<div class="plg-card is-static"><span class="kind-tile plg-tile plg-own" aria-hidden="true"><${Icon}
          name="mail" /></span><span class="plg-card-text"><b>Email</b><span class="muted">${data.fallback
          ? html`Leaves through <a href="#/settings/email">the appliance's mailbox</a> until this customer has its own.`
          : "Emails about its cases cannot leave yet."}</span></span>
        <span class="plg-card-foot">${data.fallback ? html`${way(true, "Sends", "Through the appliance's mailbox")}
          ${way(data.fallback_reads, "Reads replies", data.fallback_reads ? "From the appliance's mailbox"
            : "Turn it on in Config → Email, or set up this customer's mailbox")}`
          : html`<span class="badge badge-warn">Not set up</span>`}
          ${act || html`<small class="muted">A vault custodian sets it up</small>`}</span></div>`;
    }
    return html`<div class=${cx("plg-card is-static", data.poll_error && "is-failing")}>
      <${ProviderMark} id=${HOSTS[s.host] || "custom"} size=${36} />
      <span class="plg-card-text"><b>${data.sender_name || "Email"}</b><span class="muted">${data.sender}</span>
        ${data.poll_error ? html`<span class="err">${data.poll_error}</span>` : null}</span>
      <span class="plg-card-foot">${way(true, "Sends", `${s.host}:${s.port}`)}
        ${way(data.imap && !data.poll_error, "Reads replies", data.imap
          ? `${data.imap.host}, every ${Math.round(data.look_every_s)} s` : "Replies are not read")}
        ${data.imap && data.polled_at ? html`<small class="muted" title=${timeTitle(data.polled_at)}>${relative(data.polled_at)}</small>` : null}
        ${act}</span></div>`;
  }

  render({ c, navigate }, { data, error, changing }) {
    if (!data) return error ? html`<p class="err" role="alert">${error}</p>` : html`<p class="muted">Reading ${c.name}'s email settings…</p>`;
    const base = `/api/noc/customers/${c.id}/mail`;
    return html`<section class="cust-mail" aria-label=${`${c.name}'s communications`}>
      ${changing ? html`<${MailWizard} providers=${data.providers} initial=${initialOf(data)} withImap
          me=${session().email || ""} onCancel=${() => this.setState({ changing: false })}
          onTry=${(draft, to) => post(`${base}/try`, { to, account: account(draft) })}
          onSave=${async (draft) => { await post(`${base}/account`, account(draft)); await this.load(); }} />`
        : html`<${PluginShelf} c=${c} place="communications" navigate=${navigate} first=${this.mailbox(data)} />`}
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      <section class="panel-block cm-log" aria-labelledby="cm-log-h">
        <h3 id="cm-log-h">Email log</h3>
        ${data.messages.length ? html`<div class="table-scroll"><table class="data">
          <thead><tr><th scope="col">When</th><th scope="col"></th><th scope="col">Outcome</th>
            <th scope="col">Subject</th><th scope="col">From / to</th><th scope="col">Case</th></tr></thead>
          <tbody>${data.messages.map((m) => {
            const [word, tone] = OUTCOME[m.outcome] || [m.outcome, ""];
            const mark = m.direction === "out" ? "send" : "mail";
            return html`<tr key=${m.id}>
              <td title=${timeTitle(m.at)}>${relative(m.at)}</td>
              <td><span class="cm-dir" title=${m.direction === "out" ? "Sent" : "Received"}><${Icon}
                name=${mark} /></span></td>
              <td><span class=${cx("badge", tone && `badge-${tone}`)} title=${m.detail || ""}>${word}</span></td>
              <td class="cm-subject">${m.subject || html`<span class="muted">(no subject)</span>`}</td>
              <td class="muted">${m.direction === "out" ? m.recipients : m.sender}</td>
              <td>${m.situation_id ? html`<a href=${`#/cases/${m.situation_id}`}>#${m.situation_id}</a>` : "—"}</td>
            </tr>`;
          })}</tbody></table></div>`
          : html`<p class="muted">Nothing sent or read yet.</p>`}
      </section>
    </section>`;
  }
}
