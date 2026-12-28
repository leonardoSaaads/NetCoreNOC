/* The plugins of one tab of a customer's page, and *Add plugin* (ADRs #579, #591).
 *
 * Access, Communications and Routines each keep what they always had and gain a shelf of cards: one
 * for each plugin added there, how it is doing, and a last one to add another. A tab may put a card
 * of its own first (`first`): the mailbox, on Communications, is one channel among the others. The button offers what NetCoreNOC ships for that
 * tab, a document of one's own to write, or a file somebody shared. Whatever is chosen is a draft:
 * it does nothing until an admin of this customer trusts it, on its own page.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { taken } from "../../../core/files.js";
import { can } from "../../../core/session.js";
import { plural } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { Origin, PluginMark, PluginState, api, page, sentence } from "./pluginui.js";

/** The shelf's name on each tab, and what the card that adds one says. */
const FOR = {
  access: ["Plugins", "What SSH and SNMP do not reach"],
  communications: ["Channels", "Telegram, Slack, a webhook…"],
  routines: ["Plugins", "New tools for routines and agents"],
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
          onChange=${(e) => onFile(taken(e)[0])} /></label>
    </div>
    <div class="stepup-acts"><button type="button" onClick=${onCancel}>Cancel</button></div>
  </section>`;
}

function Card({ p, customer }) {
  return html`<li><a class=${cx("plg-card", p.state === "failing" && "is-failing")} href=${page(customer, p.place, p.id)}>
    <${PluginMark} plugin=${p.plugin} />
    <span class="plg-card-text"><b>${p.name}</b><span class="muted">${p.state === "failing" ? sentence(p.error) : p.about}</span></span>
    <span class="plg-card-foot"><${PluginState} p=${p} /><${Origin} official=${p.official} /></span></a></li>`;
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

  render({ c, place, first }, { shelf, adding, busy, error }) {
    const readable = can("plugins.read") && (shelf || error);
    if (!readable && !first) return null;
    const here = shelf ? shelf.plugins.filter((p) => p.place === place) : [];
    const lent = shelf && place === "routines"
      ? shelf.plugins.filter((p) => p.place !== place && p.released && ["on", "failing"].includes(p.state)) : [];
    const [title, hint] = FOR[place];
    const may = shelf && can("plugins.write") && !adding;
    return html`<section class="plg-shelf" aria-labelledby=${`plg-${place}`}>
      <header class="plg-shelf-head"><h3 id=${`plg-${place}`}>${title}</h3></header>
      ${error ? html`<p class="warnbox" role="alert">${sentence(error)}</p>` : null}
      ${adding && shelf ? html`<${Picker} place=${place} shelf=${shelf} busy=${busy} onAdd=${(w, tab) => this.add(w, tab)}
        onFile=${(f) => this.file(f)} onCancel=${() => this.close()} />` : null}
      ${first || here.length || may ? html`<ul class="plg-cards">${first ? html`<li>${first}</li>` : null}
        ${here.map((p) => html`<${Card} key=${p.id} p=${p} customer=${c.id} />`)}
        ${may ? html`<li><button type="button" class="plg-card plg-card-add" onClick=${() => this.setState({ adding: true })}>
          <span class="kind-tile plg-tile plg-own" aria-hidden="true"><${Icon} name="plus" /></span>
          <span class="plg-card-text"><b>Add plugin</b><span class="muted">${hint}</span></span></button></li>` : null}</ul>` : null}
      ${lent.length ? html`<p class="muted plg-lent">Also usable here: ${lent.map((p, i) => html`${i ? ", " : ""}<a
        key=${p.id} href=${page(c.id, p.place, p.id)}>${p.name}</a> (${TAB[p.place]}, ${plural(p.released, "action")})`)}</p>` : null}
    </section>`;
  }
}
