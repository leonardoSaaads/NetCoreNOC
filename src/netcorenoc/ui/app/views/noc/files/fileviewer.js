/* One file of a case, opened (ADR #602).
 *
 * What it is shown with is chosen by its kind, from `SHOWN`: a trace is drawn, a picture is a
 * picture, a text is read line by line — with, before its lines, what a RADIUS file says
 * (`sessions.js`). Anything else is taken away with Download, or read by a
 * plugin of the customer's (`fileplugin.js`). To show another kind is one line in that table.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { post } from "../../../core/api.js";
import { can } from "../../../core/session.js";
import { plural, relative } from "../../../core/format.js";
import { fileSize } from "../../../core/files.js";
import { Icon } from "../../../widgets/icons.js";
import { Dialog } from "../../../widgets/dialog.js";
import { Destructive } from "../../../widgets/destructive.js";
import { FileText, FileChanges } from "./filetext.js";
import { ReadWith } from "./fileplugin.js";
import { TraceCard } from "./trace.js";
import { SessionsCard } from "./sessions.js";

const text = ({ file, href, find }) => html`<${FileText} href=${href} name=${file.name} marks=${file.about.marks} find=${find} />`;

const SHOWN = {
  otdr: ({ file, href }) => html`<${TraceCard} name=${file.name} about=${file.about} href=${href} />`,
  image: ({ file, href }) => html`<img class="fv-picture" src=${href} alt=${file.name}
    width=${file.about.width} height=${file.about.height} />`,
  text,
  json: text,
  data: () => html`<p class="fv-sealed"><${Icon} name="lock" /> <span>This is not text: download it and open it
    in its own program. Passwords inside it are not hidden.</span></p>`,
};

/** What a file is, in a few words: `Log · 1,204 lines · 3 secrets hidden · 34 KB`. JSON says no
 * lines: it often comes in one, and is laid out to be read. */
export function facts({ about, size, kind }) {
  return [about.label, about.cut ? `cut at ${about.cut}` : null, about.lines && kind !== "json" ? plural(about.lines, "line") : null,
    about.hidden ? `${plural(about.hidden, "secret")} hidden` : null, fileSize(size)].filter(Boolean).join(" · ");
}

export class FileViewer extends Component {
  constructor(props) {
    super(props);
    this.state = { view: props.file.about.radius && !props.find ? "sessions" : "file" };
  }

  render({ sid, file, find, frozen, onClose, onChanged }, { view }) {
    const href = `/api/noc/cases/${sid}/files/${file.id}`;
    const compared = file.host && (file.kind === "text" || file.kind === "json");
    const views = [file.about.radius ? ["sessions", "Sessions"] : null, ["file", "File"], compared ? ["changes", "What changed"] : null].filter(Boolean);
    const from = [file.host ? `from ${file.host}` : null, file.created_at ? relative(file.created_at) : null];
    const worked = can("cases.work") && !frozen;
    return html`<${Dialog} title=${file.name} icon=${file.about.icon} wide=${SHOWN[file.kind] === SHOWN.data ? true : "full"} onClose=${onClose}
        sub=${[facts(file), ...from].filter(Boolean).join(" · ")}>
      <div class="fv-bar">
        ${views.length > 1 ? html`<div class="seg" role="tablist" aria-label="Show">
          ${views.map(([id, label]) => html`<button type="button" role="tab"
            key=${id} aria-selected=${view === id} class=${cx("seg-btn", view === id && "on")}
            onClick=${() => this.setState({ view: id })}>${label}</button>`)}</div>` : null}
        <a class="fv-get" href=${href} download=${file.name}><${Icon} name="download" /> Download</a>
        ${worked && file.may_remove ? html`<${Destructive} compact=${true} title=${`Take ${file.name} out`} previewLabel="Take it out…"
          consequence="Its bytes are erased; the case keeps its name and who took it out." confirmLabel="Take it out"
          preview=${async () => file} renderPreview=${(f) => html`<p>${f.name}, ${facts(f)}</p>`}
          apply=${() => post(`${href}/remove`)} onDone=${() => { onChanged(); onClose(); }} />` : null}
        ${worked ? html`<${ReadWith} sid=${sid} file=${file} onAnswer=${onChanged} />` : null}
      </div>
      ${view === "sessions" ? html`<${SessionsCard} name=${file.name} about=${file.about} href=${href} open=${true} />`
        : view === "changes" ? html`<${FileChanges} href=${href} host=${file.host} />` : (SHOWN[file.kind] || SHOWN.data)({ file, href, find })}
    </${Dialog}>`;
  }
}
