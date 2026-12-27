/* The AI providers' keys the agents think with (ADRs #471, #481), in the Config area (ADR #590).
 *
 * They are what an agent runs on, not what reaches equipment, so they are listed apart from the
 * customers' credentials. Who stores and reads them is still the vault's rule — a custodian, behind
 * a step-up. `?connect=` opens the form for one provider, `?key=` one stored key.
 */

import { html, Component } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { Empty } from "../../../widgets/widgets.js";
import { AiProviders } from "./aiproviders.js";
import { SecretDetail } from "../secrets/secretdetail.js";

export class Providers extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, error: null };
  }

  componentDidMount() { this.load(); }

  async load() {
    try {
      this.setState({ data: await get("/api/noc/secrets"), error: null });
    } catch (error) {
      this.setState({ error: error.message });
    }
  }

  selected() { return Number(this.props.query && this.props.query.get("key")) || null; }

  open(id) { this.props.navigate(id ? `#/providers?key=${id}` : "#/providers"); }

  render(_, { data, error }) {
    if (error) return html`<p class="err" role="alert">${error}</p>`;
    if (!data) return html`<p class="muted">Reading the AI providers…</p>`;
    if (!data.custodian) {
      return html`<${Empty} icon="bot" title="Only the vault's custodians connect AI providers" will=${data.explanation} />`;
    }
    const selected = this.selected();
    return html`<div class="agents-providers">
      <${AiProviders} data=${data} connect=${this.props.query && this.props.query.get("connect")} selected=${selected} onOpen=${(id) => this.open(id)}
        onChanged=${() => this.load()} />
      ${selected ? html`<${SecretDetail} key=${selected} id=${selected} catalogue=${data.catalogue}
        secondFactor=${data.second_factor} onClose=${() => this.open(null)}
        onChanged=${() => this.load()} onDeleted=${() => { this.open(null); this.load(); }} />` : null}
    </div>`;
  }
}
