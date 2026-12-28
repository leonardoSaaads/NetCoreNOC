/* A plugin's document, and what it draws (ADR #579): where a customer makes one its own.
 *
 * The text on one side; on the other the screen it draws, redrawn as it is written, or the words it
 * may use. The server checks it a moment after the last key and says which line is wrong; nothing is
 * stored until *Save*. A document is text: it can be downloaded, kept in a repository, shared with
 * another customer and imported there — without the settings or a secret, which are not in it.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { post, failureText } from "../../../core/api.js";
import { taken } from "../../../core/files.js";
import { plural } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { PluginFields } from "./pluginfields.js";
import { api, download, sentence } from "./pluginui.js";

const CHECK_AFTER_MS = 500;
const GROUPS = [["events", "Events", "on:"], ["values", "Values", "{case.title}"], ["filters", "Filters", "{case.title|html}"],
  ["field_types", "Kinds of field", "type:"], ["files", "Files of a case", "type: file"],
  ["inventory", "Inventory", "inventory:"], ["places", "Tabs", "for:"]];
/** What a word becomes in the text it is put in. */
const AS = { values: (name) => `{${name}}`, filters: (name) => `|${name}`, events: (name) => `${name}:` };

function Words({ vocabulary, onPick }) {
  return html`<div class="plg-words">${GROUPS.map(([key, title, sample]) => html`<details key=${key} open=${key === "events"}>
    <summary>${title} <code>${sample}</code></summary>
    <dl>${vocabulary[key].map((w) => html`<div key=${w.name}><dt>${onPick ? html`<button type="button" class="linkish mono"
      title="Put it where the cursor is" onClick=${() => onPick((AS[key] || String)(w.name))}>${w.name}</button>`
      : html`<code>${w.name}</code>`}</dt><dd>${w.about}</dd></div>`)}</dl></details>`)}</div>`;
}

export class PluginDocument extends Component {
  constructor(props) {
    super(props);
    this.state = { text: props.p.document, side: "screen", checked: props.p, wrong: null, tried: {}, busy: false, error: null };
    this.read = props.p;
  }

  /** What stands is followed while the document is the one that was opened: a setting somebody else
   * saved is no reason to refuse this, another document is. */
  componentDidUpdate() { if (this.props.p.document === this.read.document) this.read = this.props.p; }

  componentWillUnmount() { clearTimeout(this.timer); this.gone = true; }

  write(text) {
    this.setState({ text, error: null });
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.check(), CHECK_AFTER_MS);
  }

  async check() {
    const { text } = this.state;
    if (!text.trim()) { this.setState({ wrong: { error: "It is empty.", line: null } }); return; }
    try {
      const got = await post(api(this.props.customer, "/check"), { document: text });
      if (this.gone || text !== this.state.text) return;
      this.setState(got.valid ? { checked: got, wrong: null, tried: {} } : { wrong: got });
    } catch (error) { if (!this.gone) this.setState({ wrong: { error: failureText(error), line: null } }); }
  }

  /** Put `words` at the cursor and leave it after them. */
  put(words) {
    const [from, to] = [this.box.selectionStart, this.box.selectionEnd];
    this.write(this.state.text.slice(0, from) + words + this.state.text.slice(to));
    globalThis.requestAnimationFrame(() => { this.box.focus(); this.box.setSelectionRange(from + words.length, from + words.length); });
  }

  /** Select a line, scrolled into view. */
  goTo(line) {
    const before = this.state.text.split("\n").slice(0, line - 1).join("\n");
    const from = before.length + (line > 1 ? 1 : 0);
    const end = this.state.text.indexOf("\n", from);
    this.box.focus();
    this.box.setSelectionRange(from, end < 0 ? this.state.text.length : end);
    this.box.scrollTop = Math.max(0, (line - 4) * (this.box.scrollHeight / this.state.text.split("\n").length));
  }

  async save(patch) {
    const { p, customer, onSaved } = this.props;
    clearTimeout(this.timer);
    this.setState({ busy: true, error: null });
    try {
      const saved = await post(api(customer, `/${p.id}`), { version: this.read.version, ...patch });
      this.read = saved;
      this.setState({ busy: false, text: saved.document, checked: saved, wrong: null, tried: {} });
      onSaved(saved);
    } catch (error) { this.setState({ busy: false, error: failureText(error) }); }
  }

  verdict() {
    const { wrong, checked } = this.state;
    if (wrong) {
      return html`<p class="plg-verdict is-wrong" role="status"><${Icon} name="warn" /> ${wrong.line ? html`<button type="button"
        class="linkish" onClick=${() => this.goTo(wrong.line)}>Line ${wrong.line}</button> ` : null}${sentence(wrong.error)}</p>`;
    }
    const sends = checked.hosts.length ? ` · sends to ${checked.hosts.join(", ")}` : "";
    return html`<p class="plg-verdict" role="status"><${Icon} name="check" /> Valid · ${plural(checked.fields.length, "field")}${sends}</p>`;
  }

  side() {
    const { side, checked, tried } = this.state;
    const { p } = this.props;
    const tab = (id, word) => html`<button type="button" role="tab" aria-selected=${side === id} class=${cx("tab-line", side === id && "on")}
      onClick=${() => this.setState({ side: id })}>${word}</button>`;
    return html`<aside class="plg-side"><div class="tabs-line" role="tablist" aria-label="Beside the document">
        ${tab("screen", "The screen it draws")}${tab("words", "What you can use")}</div>
      ${side === "words" ? html`<${Words} vocabulary=${p.vocabulary} onPick=${p.may.change ? (w) => this.put(w) : null} />`
        : checked.fields.length ? html`<${PluginFields} prefix="plg-try" fields=${checked.fields} values=${{ ...checked.defaults, ...tried }}
            onChange=${(name, value) => this.setState({ tried: { ...tried, [name]: value } })} />`
          : html`<p class="muted">It asks for nothing: add a field and it shows here.</p>`}</aside>`;
  }

  async file(chosen) { if (chosen) this.write(await chosen.text()); }

  render({ p }, { text, wrong, busy, error }) {
    const writes = p.may.change;
    return html`<div class="plg-doc">
      <div class="plg-text">
        <label for="plg-doc" class="visually-hidden">The plugin's document</label>
        <textarea id="plg-doc" class="mono" ref=${(el) => { this.box = el; }} value=${text} readonly=${!writes} spellcheck=${false}
          autocomplete="off" autocapitalize="none" wrap="off" maxlength="65536" onInput=${(e) => this.write(e.currentTarget.value)}></textarea>
        ${this.verdict()}
        ${error ? html`<p class="warnbox" role="alert">${sentence(error)}</p>` : null}
        <div class="stepup-acts">
          ${writes ? html`<button type="button" class="primary" disabled=${busy || Boolean(wrong) || text === p.document}
            onClick=${() => this.save({ document: text })}>${busy ? "Saving…" : "Save"}</button>` : null}
          <button type="button" class="btn-ghost" onClick=${() => download(`${p.plugin}.yaml`, text)}><${Icon} name="download" /> Download</button>
          ${writes ? html`<label class="plg-file"><${Icon} name="upload" /> Import<input type="file" class="visually-hidden"
            accept=".yaml,.yml,.json" onChange=${(e) => this.file(taken(e)[0])} /></label>` : null}
          ${writes && p.shipped ? html`<button type="button" class="linkish" disabled=${busy} title="What was changed here is lost; the settings stay"
            onClick=${() => this.save({ shipped: true })}>Use NetCoreNOC's version ${p.shipped}</button>` : null}
        </div>
      </div>
      ${this.side()}
    </div>`;
  }
}
