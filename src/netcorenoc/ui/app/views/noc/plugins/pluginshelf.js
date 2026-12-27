/* The plugins of one tab of a customer's page, and *Add plugin* (ADR #579).
 *
 * Access, Communications and Routines each keep what they always had and gain a shelf: the plugins
 * added there, how each is doing, and one button. The button offers what NetCoreNOC ships for that
 * tab, a document of one's own to write, or a file somebody shared. Whatever is chosen is a draft:
 * it does nothing until an admin of this customer trusts it, on its own page.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { can } from "../../../core/session.js";
import { plural } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { Origin, PluginMark, PluginState, api, page, sentence } from "./pluginui.js";

const FOR = {
  access: "Reach what SSH and SNMP do not.",
  communications: "Telegram, Slack, a webhook, or one of your own.",
  routines: "New tools for routines and agents.",
};
const TAB = { access: "Access", communications: "Communications", routines: "Routines" };
/** The document one's own begins as is for the tab it is written in. */
const madeFor = (starter, place) => starter.replace(/^for: .*$/m, `for: [${place}]`);

/** What can be added here. `own` and `file` are choices like the rest. */
function Picker({ place, shelf, busy, onAdd, onFile, onCancel }) {
  const card = (key, mark, name, about, extra) => html`<button type="button" key=${key} class="kind-card plg-choice"
    disabled=${busy} onClick=${extra}>${mark}<span class="kind-card-text"><b>${name}</b><span>${about}</span></span></button>`;
  const tile = (icon) => html`<span class="kind-tile plg-tile plg-own" aria-hidden="true"><${Icon} name=${icon} /></span>`;
  return html`<section class="kind-picker panel-block plg-picker" aria-labelledby="plg-picker-h">
    <h3 id="plg-picker-h">Add a plugin</h3>
    <div class="kind-grid">
      ${shelf.catalogue.filter((m) => m.places.includes(place)).map((m) => card(m.plugin,
        html`<${PluginMark} plugin=${m.plugin} />`, m.name, m.about, () => onAdd({ shipped: m.plugin })))}
      ${card("own", tile("edit"), "Create your own", "Write a document; it draws its own screen.",
        () => onAdd({ document: madeFor(shelf.starter, place) }, "document"))}
      <label class=${cx("kind-card plg-choice", busy && "is-off")}>${tile("upload")}
        <span class="kind-card-text"><b>Import a file</b><span>A plugin somebody shared, YAML or JSON.</span></span>
        <input type="file" class="visually-hidden" accept=".yaml,.yml,.json" disabled=${busy} aria-label="Import a plugin's file"
          onChange=${(e) => onFile(e.currentTarget.files[0])} /></label>
    </div>
    <div class="stepup-acts"><button type="button" onClick=${onCancel}>Cancel</button></div>
  </section>`;
}

function Row({ p, customer }) {
  return html`<li><a class="plg-row" href=${page(customer, p.place, p.id)}>
    <${PluginMark} plugin=${p.plugin} />
    <span class="plg-row-text"><b>${p.name}</b><span class="muted">${p.about}</span></span>
    <${Origin} official=${p.official} /><${PluginState} p=${p} /><${Icon} name="chevron" /></a>
    ${p.state === "failing" ? html`<p class="plg-why"><${Icon} name="warn" /> ${sentence(p.error)}</p>` : null}</li>`;
}

export class PluginShelf extends Component {
  constructor(props) {
    super(props);
    this.state = { shelf: null, adding: false, busy: false, error: null };
  }

  componentDidMount() { if (can("plugins.read")) this.load(); }

  /** Opened from elsewhere on the tab: the credential picker's last card. */
  componentDidUpdate(before) {
    if (this.props.adding && !before.adding) this.setState({ adding: true });
  }

  async load() {
    try { this.setState({ shelf: await get(api(this.props.c.id)) }); }
    catch (error) { this.setState({ error: failureText(error) }); }
  }

  close() {
    this.setState({ adding: false, error: null });
    if (this.props.onClosed) this.props.onClosed();
  }

  async add(what, tab = "settings") {
    const { c, place, navigate } = this.props;
    this.setState({ busy: true, error: null });
    try {
      const made = await post(api(c.id), { place, ...what });
      navigate(`${page(c.id, place, made.id)}?tab=${tab}`);
    } catch (error) { this.setState({ busy: false, error: failureText(error) }); }
  }

  async file(chosen) {
    if (!chosen) return;
    if (chosen.size > 65_536) { this.setState({ error: "A plugin's document has at most 64 KB." }); return; }
    await this.add({ document: await chosen.text() });
  }

  render({ c, place }, { shelf, adding, busy, error }) {
    if (!can("plugins.read") || (!shelf && !error)) return null;
    const here = shelf ? shelf.plugins.filter((p) => p.place === place) : [];
    const lent = shelf && place === "routines"
      ? shelf.plugins.filter((p) => p.place !== place && p.released && ["on", "failing"].includes(p.state)) : [];
    return html`<section class="plg-shelf" aria-labelledby=${`plg-${place}`}>
      <header class="plg-shelf-head"><h3 id=${`plg-${place}`}><${Icon} name="box" /> Plugins</h3>
        <p class="muted">${FOR[place]} Only ${c.name}'s.</p>
        ${shelf && can("plugins.write") && !adding ? html`<button type="button"
          onClick=${() => this.setState({ adding: true })}><${Icon} name="box" /> Add plugin</button>` : null}</header>
      ${error ? html`<p class="warnbox" role="alert">${sentence(error)}</p>` : null}
      ${adding && shelf ? html`<${Picker} place=${place} shelf=${shelf} busy=${busy} onAdd=${(w, tab) => this.add(w, tab)}
        onFile=${(f) => this.file(f)} onCancel=${() => this.close()} />` : null}
      ${here.length ? html`<ul class="plg-rows">${here.map((p) => html`<${Row} key=${p.id} p=${p} customer=${c.id} />`)}</ul>` : null}
      ${lent.length ? html`<p class="muted plg-lent">Also usable here: ${lent.map((p, i) => html`${i ? ", " : ""}<a
        key=${p.id} href=${page(c.id, p.place, p.id)}>${p.name}</a> (${TAB[p.place]}, ${plural(p.released, "action")})`)}</p>` : null}
    </section>`;
  }
}
