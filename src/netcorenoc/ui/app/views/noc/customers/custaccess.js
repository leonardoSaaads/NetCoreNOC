/* NOC → a customer → Access: the credentials that reach its equipment and its mail server
 * (ADR #481).
 *
 * The owner's model: an agent working a case identifies the customer whose equipment the situation
 * touches and goes straight to that customer's credentials — SSH, SNMP, secure Telnet, an API —
 * rather than searching one vault-wide list. So a customer's book holds them: listed here, stored
 * here with the customer already chosen, opened here one at a time (`secretdetail.js`, behind a
 * step-up). Who sees them is the vault's rule, unchanged: only a custodian; anyone else reads the
 * sentence why.
 *
 * ADR #507: **hosts only** — SSH, SNMP, Telnet, SFTP, an API. The customer's mailbox is set up on
 * its Communications tab, which keeps its own login (in the same vault); a mail credential is neither listed
 * nor offered here. Above the list, one line says what is kept and what no agent ever sees.
 *
 * Above them, the customer's **brokers** that may lend their own way in (`custbrokers.js`): the two
 * accesses are kept apart, and this one is used without being seen.
 *
 * What none of those kinds reaches — a REST API, a device no protocol here speaks to — is a plugin
 * (ADR #579): offered where somebody looks for it, among the kinds, and kept below. The plugins are
 * shown to whoever may read them, custodian or not: they hold no credential of the vault.
 */

import { html, Component } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { can } from "../../../core/session.js";
import { Empty } from "../../../widgets/widgets.js";
import { InfoTip } from "../../../widgets/info.js";
import { Icon } from "../../../widgets/icons.js";
import { SecretDetail } from "../secrets/secretdetail.js";
import { SecretForm } from "../secrets/secretform.js";
import { CredentialTable } from "../secrets/credlist.js";
import { FromBrokers } from "./custbrokers.js";
import { PluginShelf } from "../plugins/pluginshelf.js";

/** The catalogue a customer's credential is chosen from: what reaches its hosts (not AI, not mail). */
const hostKinds = (catalogue) => ({ ...catalogue, kinds: catalogue.kinds.filter((k) => k.group === "device") });
const MAIL = new Set(["smtp", "imap"]);
export class CustomerAccess extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, error: null, creating: false, open: null, adding: false };
  }

  componentDidMount() { if (can("secrets.read")) this.load(); }

  async load() {
    try {
      this.setState({ data: await get(`/api/noc/secrets?customer_id=${this.props.c.id}`), error: null });
    } catch (error) {
      this.setState({ error: error.message });
    }
  }

  render({ c, navigate }, { adding, open }) {
    return html`${open ? null : html`<${FromBrokers} c=${c} />`}${this.credentials()}<${PluginShelf} c=${c} place="access" navigate=${navigate} adding=${adding}
      onClosed=${() => this.setState({ adding: false })} />`;
  }

  credentials() {
    const { c } = this.props;
    const { data, error, creating, open } = this.state;
    if (!can("secrets.read")) {
      return html`<${Empty} icon="vault" title="Your role does not see credentials" will="An editor or an admin does." />`;
    }
    if (error) return html`<p class="err" role="alert">${error}</p>`;
    if (!data) return html`<p class="muted">Reading ${c.name}'s credentials…</p>`;
    if (!data.custodian) {
      return html`<${Empty} icon="vault" title="Only the vault's custodians see these credentials"
        will=${data.explanation} />`;
    }
    const rows = data.secrets.filter((s) => !MAIL.has(s.kind));
    const agents = rows.filter((s) => s.agent_access).length;
    return html`<section class="cust-access" aria-label=${`${c.name}'s credentials`}>
      <div class="part-head">
        <h3>Credentials</h3>
        <${InfoTip} label="How credentials are kept">Sealed in the vault: only its custodians store or open one. An agent
          leases a token for its case and never sees a password; each use is in the audit log.<//>
        ${rows.length ? html`<p class="muted">${agents ? `${agents} of ${rows.length} switched on for agents` : "None switched on for agents"}</p>` : null}
        ${can("secrets.write") && !creating ? html`<button type="button" class="primary"
          onClick=${() => this.setState({ creating: true })}><${Icon} name="key" /> New credential</button>` : null}
      </div>
      ${creating ? html`<${SecretForm} catalogue=${hostKinds(data.catalogue)} secondFactor=${data.second_factor}
        customerId=${c.id}
        onSaved=${(saved) => { this.setState({ creating: false, open: saved.id }); this.load(); }}
        onPlugin=${can("plugins.write") ? () => this.setState({ creating: false, adding: true }) : null}
        onCancel=${() => this.setState({ creating: false })} />` : null}
      ${rows.length ? html`<${CredentialTable} rows=${rows} selected=${open}
          onOpen=${(id) => this.setState({ open: open === id ? null : id })} />`
        : html`<${Empty} icon="vault" title=${`No credentials for ${c.name} yet`}
          will="One for each device or group of devices: SSH, SNMP, Telnet, SFTP or an API." />`}
      ${open ? html`<${SecretDetail} key=${open} id=${open} catalogue=${data.catalogue}
        secondFactor=${data.second_factor} onClose=${() => this.setState({ open: null })}
        onChanged=${() => this.load()} onDeleted=${() => { this.setState({ open: null }); this.load(); }} />` : null}
    </section>`;
  }
}
