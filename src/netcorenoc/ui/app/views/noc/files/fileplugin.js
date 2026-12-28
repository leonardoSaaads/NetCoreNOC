/* A file handed to one of the customer's own plugins (ADR #604).
 *
 * NetCoreNOC reads text, pictures and OTDR traces. What a capture, a routing dump or a vendor's
 * backup says is read by whatever the customer uses for it, added as a plugin that takes a file:
 * each such action is a button here. The file goes to that customer's plugin and no other, and what
 * it answers is shown here and is on the case's feed.
 */

import { html, Component } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";

/** The actions of this case that take one file, this one's kind among them, with the input it goes in. */
async function readers(sid, name) {
  const { actions } = await get(`/api/noc/cases/${sid}/plugins`);
  return actions.map((a) => {
    const takes = Object.entries(a.inputs || {}).filter(([, spec]) => spec.type === "file");
    const [[input, { ends = [] }] = ["", {}]] = takes;
    const reads = !ends.length || ends.some((end) => name.toLowerCase().endsWith(`.${end}`));
    return takes.length === 1 && reads ? { ...a, file: input } : null;
  }).filter(Boolean);
}

export class ReadWith extends Component {
  constructor(props) {
    super(props);
    this.state = { list: [], open: null, values: {}, busy: false, error: null, answer: null };
  }

  async componentDidMount() {
    try { this.setState({ list: await readers(this.props.sid, this.props.file.name) }); } catch { /* none to offer */ }
  }

  choose(action) {
    this.setState({ open: action, values: {}, error: null, answer: null });
    if (Object.keys(action.inputs).length === 1) this.use(action, {});
  }

  async use(action, values) {
    this.setState({ busy: true, error: null, answer: null });
    try {
      const answer = await post(`/api/noc/cases/${this.props.sid}/plugins`, { use: action.use, action: action.name,
        inputs: { ...values, [action.file]: String(this.props.file.id) } });
      this.setState({ busy: false, answer });
      this.props.onAnswer();
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  render(_props, { list, open, values, busy, error, answer }) {
    if (!list.length) return null;
    const asks = open ? Object.entries(open.inputs).filter(([name]) => name !== open.file) : [];
    return html`${list.map((a) => html`<button type="button" key=${`${a.use}/${a.name}`} disabled=${busy}
        title=${`${a.plugin}, a plugin of this customer`} aria-pressed=${open === a ? "true" : "false"}
        onClick=${() => this.choose(a)}><${Icon} name="play" /> ${a.label}</button>`)}
      ${asks.length ? html`<div class="fp-asks fp-row">${asks.map(([name, spec]) => html`<label key=${name} class="pe-field">
          <span>${spec.about || name}${spec.required ? " *" : ""}</span><input value=${values[name] || ""}
            onInput=${(e) => this.setState({ values: { ...values, [name]: e.currentTarget.value } })} /></label>`)}
        <button type="button" class="primary" disabled=${busy || asks.some(([name, spec]) => spec.required && !values[name])}
          onClick=${() => this.use(open, values)}>${busy ? "Reading…" : open.label}</button></div>` : null}
      ${busy && !asks.length ? html`<p class="muted fp-row" role="status">${open.plugin} is reading it…</p>` : null}
      ${error ? html`<p class="err fp-row" role="alert">${error}</p>` : null}
      ${answer ? html`<div class="fp-row" role="status"><p class=${answer.ok ? "muted" : "err"}>${answer.ok
          ? `${open.plugin} answered. It is on the feed too.` : answer.detail}</p>
        ${answer.ok && answer.output.text ? html`<pre class="fp-answer">${answer.output.text}</pre>` : null}</div>` : null}`;
  }
}
