/* "Do you trust this plugin?" (ADR #581).
 *
 * Asked before a plugin does anything and again after anything it was trusted for changes. A yes is
 * worth what the question says, so it says what the server read in the document — where it sends,
 * what it learns, whether it writes in cases — and never what the document says of itself. The same
 * dialog chooses which of its actions routines and agents may use.
 */

import { html, Component } from "../../../core/dom.js";
import { post, failureText } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { api, sentence } from "./pluginui.js";

/** Above this many, agents choose worse: say so. */
const MANY = 15;

const list = (words) => words.map((w) => `${w.charAt(0).toLowerCase()}${w.slice(1)}`).join(" · ");

function Fact({ term, children }) { return html`<div><dt>${term}</dt><dd>${children}</dd></div>`; }

function Offer({ offer, on, onToggle }) {
  return html`<li><label class="plg-offer"><input type="checkbox" checked=${on} onChange=${onToggle} />
    <span><b>${offer.label}</b>${offer.changes ? html` <span class="badge badge-warn">Changes things</span>` : html` <span class="badge">Only reads</span>`}
      ${offer.about ? html`<small class="muted">${offer.about}</small>` : null}</span></label></li>`;
}

export class PluginTrust extends Component {
  constructor(props) {
    super(props);
    this.state = { look: null, released: null, busy: false, error: null };
  }

  componentDidMount() {
    if (this.box && this.box.showModal) this.box.showModal();
    this.look();
  }

  path(rest) { return api(this.props.customer.id, `/${this.props.p.id}${rest}`); }

  async look() {
    this.setState({ look: null, error: null });
    try {
      const look = await post(this.path("/look"), {});
      const first = !this.props.p.trusted_at;
      const chosen = (o) => (first ? o.proposed : this.props.p.released.includes(o.name));
      this.setState({ look, released: look.offers.filter(chosen).map((o) => o.name) });
    } catch (error) { this.setState({ error: failureText(error) }); }
  }

  async yes(event) {
    event.preventDefault();
    const { look, released } = this.state;
    this.setState({ busy: true, error: null });
    try {
      this.props.onTrusted(await post(this.path("/trust"), { digest: look.digest, tools: look.tools, released }));
    } catch (error) {
      if (error.status === 409) await this.look();
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  toggle(name) {
    const { released } = this.state;
    this.setState({ released: released.includes(name) ? released.filter((n) => n !== name) : [...released, name] });
  }

  facts({ hosts, facts }) {
    return html`<dl class="plg-facts">
      <${Fact} term="Sends to">${hosts.length ? hosts.map((h) => html`<code key=${h}>${h}</code> `) : "nowhere"}</${Fact}>
      ${facts.told.length ? html`<${Fact} term="Is told when">${list(facts.told)}</${Fact}>` : null}
      ${facts.learns.length ? html`<${Fact} term="Learns of it">${facts.learns.join(", ")}</${Fact}>` : null}
      ${facts.writes ? html`<${Fact} term="Writes">what people say there, in this customer's open cases</${Fact}>` : null}
      ${facts.follows ? html`<${Fact} term="Follows">its cases' tickets there: how they are and what is written on them</${Fact}>` : null}
      ${facts.stocks.length ? html`<${Fact} term="Brings">${list(facts.stocks)}</${Fact}>` : null}
      <${Fact} term="Belongs to">${this.props.customer.name} only: it sees no other customer</${Fact}>
    </dl>`;
  }

  offers({ offers }) {
    const { released } = this.state;
    if (!offers.length) return null;
    return html`<fieldset class="plg-offers"><legend>Routines and agents may use</legend>
      <ul>${offers.map((o) => html`<${Offer} key=${o.name} offer=${o} on=${released.includes(o.name)} onToggle=${() => this.toggle(o.name)} />`)}</ul>
      ${released.length > MANY ? html`<p class="muted">Agents choose better among few: ${released.length} is a lot.</p>` : null}</fieldset>`;
  }

  render({ p, onCancel }, { look, busy, error }) {
    const own = look && !look.official;
    return html`<dialog class="plg-trust" ref=${(el) => { this.box = el; }} aria-labelledby="plg-trust-h"
        onCancel=${(e) => { e.preventDefault(); onCancel(); }}>
      <form method="dialog" onSubmit=${(e) => this.yes(e)}>
        <h3 id="plg-trust-h"><${Icon} name="shield" /> Do you trust this plugin?</h3>
        ${look ? html`<p class=${own ? "warnbox" : "muted"}>${own ? html`<b>${p.name} is not official.</b> Nobody at NetCoreNOC reviewed it:
            say yes only if you know who wrote it.` : html`<b>${p.name}</b> ships with NetCoreNOC and was not changed.`}</p>
          ${this.facts(look)}${this.offers(look)}
          ${look.missing.length ? html`<p class="warnbox">Fill in ${look.missing.join(", ")} first.</p>` : null}`
          : error ? null : html`<p class="muted" role="status">Reading what it does…</p>`}
        ${error ? html`<p class="err" role="alert">${sentence(error)}</p>` : null}
        <div class="stepup-acts">
          <button type="submit" class="primary" disabled=${!look || busy || look.missing.length > 0}>
            ${busy ? "Switching on…" : "Trust and switch on"}</button>
          <button type="button" onClick=${onCancel}>Not now</button>
        </div>
      </form>
    </dialog>`;
  }
}
