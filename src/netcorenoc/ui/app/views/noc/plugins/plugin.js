/* One plugin of one customer (ADRs #579, #581): how it is doing, and its three faces.
 *
 * *Settings* is the screen its document draws. *Document* is the document, for whoever wants more
 * than its fields: another text, another field, another moment. *Activity* is what it was told.
 * Above them, whatever stands between it and working — a field to fill, an admin's yes, the other
 * side's refusal — with the button that settles it.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { plural, relative, timeTitle } from "../../../core/format.js";
import { Destructive } from "../../../widgets/destructive.js";
import { Icon } from "../../../widgets/icons.js";
import { Toggle } from "../../../widgets/toggle.js";
import { PluginDocument } from "./plugindoc.js";
import { PluginForm } from "./pluginform.js";
import { PluginLog } from "./pluginlog.js";
import { PluginStock } from "./pluginstock.js";
import { PluginTrust } from "./plugintrust.js";
import { Origin, PluginMark, PluginState, api, page, sentence } from "./pluginui.js";

const TABS = [["settings", "Settings", "settings"], ["document", "Document", "code"], ["activity", "Activity", "pulse"]];
const TAB = { access: "Access", communications: "Communications", routines: "Routines" };
const REFRESH_MS = 5000;

export class PluginPage extends Component {
  constructor(props) {
    super(props);
    const asked = props.query && props.query.get("tab");
    this.state = { p: null, error: null, tab: TABS.some(([id]) => id === asked) ? asked : "settings", reviewing: false,
      busy: false, said: null, wrong: null };
  }

  componentDidMount() {
    this.load();
    this.timer = setInterval(() => { if (this.state.p && !this.state.busy) this.load(); }, REFRESH_MS);
  }

  componentWillUnmount() { clearInterval(this.timer); this.gone = true; }

  path(rest = "") { return api(this.props.c.id, `/${this.props.id}${rest}`); }

  async load() {
    try {
      const p = await get(this.path());
      if (!this.gone) this.setState({ p, error: null });
    } catch (error) {
      if (!this.gone && (!this.state.p || error.status === 404)) this.setState({ p: null, error: failureText(error) });
    }
  }

  took(p, said = null) { this.setState({ p, busy: false, said, wrong: null, reviewing: false }); }

  async act(rest, body, said) {
    this.setState({ busy: true, said: null, wrong: null });
    try {
      const got = await post(this.path(rest), body);
      if (rest === "/try") {
        // What an unofficial one's other side said helps whoever writes it; Telegram's JSON, nobody.
        this.setState({ busy: false, said: got.text && !this.state.p.official ? `It works. The answer: ${got.text}` : "It works." });
        await this.load();
      } else this.took(got, said);
    } catch (error) { this.setState({ busy: false, wrong: failureText(error) }); }
  }

  /** What stands between it and working, with what settles it. */
  gate(p) {
    if (p.state === "failing") {
      return html`<p class="plg-why" role="status"><${Icon} name="warn" /> <span>${sentence(p.error)} <span class="muted">Since
        ${" "}<span title=${timeTitle(p.error_at)}>${relative(p.error_at)}</span>${p.waiting ? `; ${p.waiting} waiting` : ""}. It is tried again by itself.</span></span></p>`;
    }
    if (!["new", "changed"].includes(p.state)) return null;
    const why = p.state === "changed" ? "It changed since it was trusted, so it is off." : "It does nothing yet.";
    const next = p.missing.length ? `Fill in ${p.missing.join(", ")}.`
      : p.may.trust ? "Read what it does, then switch it on." : `An admin of ${this.props.c.name} reviews it and switches it on.`;
    return html`<div class="plg-gate" role="status"><${Icon} name="shield" /><p><b>${why}</b> ${next}</p>
      ${p.may.trust && !p.missing.length ? html`<button type="button" class="primary"
        onClick=${() => this.setState({ reviewing: true })}>Review and switch on</button>` : null}</div>`;
  }

  /** What routines and agents may use of it, when it is trusted. */
  lent(p) {
    if (["new", "changed"].includes(p.state) || !p.offers.length) return null;
    const names = p.offers.filter((o) => p.released.includes(o.name)).map((o) => o.label);
    return html`<p class="plg-lent"><${Icon} name="bot" /> <span>Routines and agents may use: ${names.length ? html`<b>${names.join(", ")}</b>` : "nothing"}.
      ${p.may.trust ? html` <button type="button" class="linkish" onClick=${() => this.setState({ reviewing: true })}>Change</button>` : null}</span></p>`;
  }

  remove(p) {
    if (!p.may.remove) return null;
    return html`<${Destructive} compact title=${`Remove ${p.name}`} previewLabel="Remove this plugin…" confirmLabel=${`Remove ${p.name}`}
      consequence="Its settings, its secrets and its history are deleted." preview=${async () => ({ waiting: p.waiting })}
      renderPreview=${(n) => html`<p>${n.waiting ? `${plural(n.waiting, "notice")} still waiting will not be sent.` : "Nothing is waiting to be sent."}</p>`}
      apply=${() => post(this.path("/remove"), {})} onDone=${() => this.props.navigate(page(this.props.c.id, this.props.place))} />`;
  }

  render({ c, place, navigate }, { p, error, tab, reviewing, busy, said, wrong }) {
    const back = html`<button type="button" class="linkish plg-back" onClick=${() => navigate(page(c.id, place))}>
      <${Icon} name="chevron" /> ${TAB[place]}</button>`;
    if (error) return html`<div class="plg-page">${back}<p class="err" role="alert">${sentence(error)}</p></div>`;
    if (!p) return html`<div class="plg-page">${back}<p class="muted">Opening the plugin…</p></div>`;
    const trusted = !["new", "changed"].includes(p.state);
    const on = ["on", "failing"].includes(p.state);
    return html`<section class="plg-page" aria-labelledby="plg-h">
      ${back}
      <header class="plg-head"><${PluginMark} plugin=${p.plugin} size=${44} />
        <div class="plg-head-text"><h2 id="plg-h">${p.name}</h2><p class="muted">${p.about}</p>
          <span class="plg-state"><${Origin} official=${p.official} /><${PluginState} p=${p} /></span></div>
        <div class="plg-acts">
          ${trusted ? html`<${Toggle} on=${on} label=${on ? "On" : "Off"} disabled=${busy || (on ? !p.may.stop : !p.may.trust)}
            onToggle=${() => this.act("/switch", { enabled: !on }, null)} />` : null}
          ${p.tries && !p.missing.length && p.may.stop ? html`<button type="button" disabled=${busy} onClick=${() => this.act("/try", {}, null)}>
            <${Icon} name="play" /> ${busy ? "Trying…" : "Try it"}</button>` : null}</div>
      </header>
      ${this.gate(p)}
      ${said ? html`<p class="ok-note" role="status"><${Icon} name="check" /> ${said}</p>` : null}
      ${wrong ? html`<p class="warnbox" role="alert">${sentence(wrong)}</p>` : null}
      ${this.lent(p)}
      <${PluginStock} p=${p} customer=${c.id} busy=${busy} onRead=${() => this.act("/again", {}, null)} />
      <div class="tabs-line" role="tablist" aria-label=${p.name}>${TABS.map(([id, word, icon]) => html`<button type="button" role="tab" key=${id}
        aria-selected=${tab === id} class=${cx("tab-line", tab === id && "on")} onClick=${() => this.setState({ tab: id })}>
        <${Icon} name=${icon} /> ${word}</button>`)}</div>
      ${tab === "settings" ? html`<${PluginForm} key=${`s-${p.id}`} p=${p} customer=${c.id} customerName=${c.name}
        onSaved=${(saved) => this.took(saved, "Saved.")} onReview=${() => this.setState({ reviewing: true })} />` : null}
      ${tab === "document" ? html`<${PluginDocument} key=${`d-${p.id}`} p=${p} customer=${c.id} onSaved=${(saved) => this.took(saved, "Saved.")} />` : null}
      ${tab === "activity" ? html`<${PluginLog} p=${p} busy=${busy} onAgain=${(id) => this.act("/again", { delivery_id: id }, "Back in the queue.")} />` : null}
      ${tab === "settings" ? this.remove(p) : null}
      ${reviewing ? html`<${PluginTrust} p=${p} customer=${c} onCancel=${() => this.setState({ reviewing: false })}
        onTrusted=${(now) => this.took(now, "Trusted and on.")} />` : null}
    </section>`;
  }
}
