/* A case's files (ADR #602): the line one has under a post, and the tab that lists them all.
 *
 * Both open the same viewer. The list says of each what it is, where it came from and when, newest
 * first; dropping a file on it attaches it. One that was taken out keeps its line, crossed out,
 * with who did it: a case that is a record says what is no longer in it.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, failureText } from "../../../core/api.js";
import { can } from "../../../core/session.js";
import { count, relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { Empty } from "../../../widgets/widgets.js";
import { AttachButton, carried, joined, send } from "./attach.js";
import { FileViewer, facts } from "./fileviewer.js";
import { SessionsCard } from "./sessions.js";

const gone = (f) => `taken out${f.removed_by ? ` by ${f.removed_by}` : ""}, ${relative(f.removed_at)}`;

/** Under a post: what it is, and the phrases a routine looked for in it. A press on it opens it; on a
 * phrase, the lines that have it. What a RADIUS file says is drawn under its line. */
export class FileCard extends Component {
  constructor(props) {
    super(props);
    this.state = { open: false, find: "" };
  }

  render({ sid, file, frozen, onChanged }, { open, find }) {
    if (file.removed_at) {
      return html`<p class="fc-gone muted"><${Icon} name=${file.about.icon} /> <s>${file.name}</s> ${gone(file)}</p>`;
    }
    const found = (file.about.marks || []).filter(([, times]) => times);
    const show = (find) => this.setState({ open: true, find });
    return html`<div class="fc">
      <button type="button" class="fc-open" onClick=${() => show("")}>
        <${Icon} name=${file.about.icon} /> <b>${file.name}</b> <span class="muted">${facts(file)}</span></button>
      ${found.map(([phrase, times]) => html`<button type="button" key=${phrase} class="fc-found"
        title="Open the lines that have it" onClick=${() => show(phrase)}>${phrase} <b>${count(times)}</b></button>`)}
      ${open ? html`<${FileViewer} sid=${sid} file=${file} find=${find} frozen=${frozen} onChanged=${onChanged}
        onClose=${() => this.setState({ open: false })} />` : null}
    </div>
    ${file.about.radius ? html`<${SessionsCard} name=${file.name} about=${file.about} href=${`/api/noc/cases/${sid}/files/${file.id}`} />` : null}`;
  }
}

export class CaseFiles extends Component {
  constructor(props) {
    super(props);
    this.state = { files: null, open: null, over: false, busy: false, said: null };
  }

  componentDidMount() { this.read(); }

  componentDidUpdate(previous) {
    if (["version", "asked"].some((k) => previous[k] !== this.props[k])) this.read();
  }

  /** The list stays while it is read again. */
  async read() {
    try {
      this.setState({ files: (await get(`/api/noc/cases/${this.props.sid}/files`)).files });
    } catch (error) {
      this.setState({ said: failureText(error) });
    }
  }

  async add(more) {
    const { files, said } = joined([], more);
    this.setState({ over: false, said: said || null });
    if (!files.length) return;
    this.setState({ busy: true });
    const { refused } = await send(this.props.sid, files);
    this.setState({ busy: false, said: [said, ...refused].filter(Boolean).join(" ") || null });
    this.changed();
  }

  changed() {
    this.read();
    this.props.onChanged();
  }

  row(f) {
    const about = f.host || f.author || "";
    return html`<tr key=${f.id} class=${cx(f.removed_at && "cf-gone")}>
      <td>${f.removed_at ? html`<span class="cf-name"><${Icon} name=${f.about.icon} /> <s>${f.name}</s></span>`
        : html`<button type="button" class="cf-name linkish" onClick=${() => this.setState({ open: f })}>
          <${Icon} name=${f.about.icon} /> ${f.name}</button>`}
        <span class="cf-facts muted">${f.removed_at ? gone(f) : facts(f)}</span></td>
      <td class="wide-only">${about}</td>
      <td title=${timeTitle(f.created_at)}>${relative(f.created_at)}</td>
      <td>${f.removed_at ? null : html`<a class="cf-get" href=${`/api/noc/cases/${this.props.sid}/files/${f.id}`} download=${f.name}
        aria-label=${`Download ${f.name}`} title="Download"><${Icon} name="download" /></a>`}</td></tr>`;
  }

  render({ sid, frozen }, { files, open, over, busy, said }) {
    const adds = can("cases.work") && !frozen;
    const drop = adds ? { onDragOver: (e) => { e.preventDefault(); this.setState({ over: true }); },
      onDragLeave: (e) => { if (!e.currentTarget.contains(e.relatedTarget)) this.setState({ over: false }); },
      onDrop: (e) => this.add(carried(e)) } : {};
    return html`<section class=${cx("cf", over && "cf-over")} aria-label="Files" ...${drop}>
      ${adds ? html`<div class="cf-bar"><${AttachButton} onFiles=${(files) => this.add(files)} disabled=${busy} />
        <span class="muted" role="status">${busy ? "Uploading…" : "or drop files here"}</span></div>` : null}
      ${said ? html`<p class="err" role="alert">${said}</p>` : null}
      ${!files ? (said ? null : html`<p class="muted">Reading the files…</p>`) : files.length
        ? html`<table class="data cf-list"><thead><tr><th scope="col">File</th><th scope="col" class="wide-only">From</th>
            <th scope="col">Added</th><th scope="col"><span class="visually-hidden">Download</span></th></tr></thead>
          <tbody>${files.map((f) => this.row(f))}</tbody></table>`
        : html`<${Empty} icon="doc" title="No files yet" will="A log, a configuration, a capture, an OTDR trace, a concentrator's RADIUS file: attach it, or let a routine bring it." />`}
      ${open ? html`<${FileViewer} sid=${sid} file=${open} frozen=${frozen} onChanged=${() => this.changed()}
        onClose=${() => this.setState({ open: null })} />` : null}
    </section>`;
  }
}
