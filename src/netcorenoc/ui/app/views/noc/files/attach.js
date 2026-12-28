/* Files a person puts in a case (ADR #602): chosen, dropped on the box, or pasted.
 *
 * Any file but a program, up to 12 MB: the server says what it is from its bytes, hides the
 * passwords it finds in a text and refuses the rest. Each goes up by itself, so one that is refused
 * leaves the others in, and what was refused is said by name.
 */

import { html } from "../../../core/dom.js";
import { api, failureText } from "../../../core/api.js";
import { fileSize, taken } from "../../../core/files.js";
import { Icon } from "../../../widgets/icons.js";

const MOST_BYTES = 12 * 1024 * 1024, MOST_FILES = 20;

/** The files a drop or a paste carries, taken from the browser before it opens them itself. A paste
 * that is text as well — cells of a sheet bring their own picture — is text. */
export function carried(event) {
  const from = event.dataTransfer || event.clipboardData || {};
  const words = event.type === "paste" && [...(from.types || [])].includes("text/plain");
  const files = words ? [] : [...(from.files || [])];
  if (files.length || event.type === "drop") event.preventDefault();
  return files;
}

/** Those already chosen with more, and what is wrong with the ones left out. */
export function joined(chosen, more) {
  const big = more.filter((f) => f.size > MOST_BYTES);
  const files = [...chosen, ...more.filter((f) => f.size <= MOST_BYTES)];
  const said = [...big.map((f) => `${f.name} is larger than 12 MB.`),
    files.length > MOST_FILES ? `At most ${MOST_FILES} files at a time.` : null].filter(Boolean).join(" ");
  return { files: files.slice(0, MOST_FILES), said };
}

/** Send each; the names of those that went, and a sentence for each that did not. */
export async function send(sid, files, under = null) {
  const went = [], refused = [];
  for (const file of files) {
    const query = new URLSearchParams({ name: file.name || "pasted.png", ...(under ? { post: under } : {}) });
    try {
      went.push((await api(`/api/noc/cases/${sid}/files?${query}`, { method: "POST", body: file,
        headers: { "Content-Type": "application/octet-stream" } })).name);
    } catch (error) {
      refused.push(`${file.name} was not attached: ${failureText(error)}.`);
    }
  }
  return { went, refused };
}

export function AttachButton({ onFiles, disabled, label = "Attach" }) {
  return html`<label class="fa-button"><${Icon} name="clip" /> ${label}<input type="file" multiple class="visually-hidden"
    aria-label="Attach files" disabled=${disabled} onChange=${(e) => onFiles(taken(e))} /></label>`;
}

/** What is about to go, each with a way to leave it out. */
export function Chosen({ files, onRemove }) {
  if (!files.length) return null;
  return html`<ul class="fa-chosen">${files.map((f, i) => html`<li key=${`${i}${f.name}`}><${Icon} name="doc" /> ${f.name}${" "}
    <span class="muted">${fileSize(f.size)}</span><button type="button" class="chip-x" aria-label=${`Leave out ${f.name}`}
      onClick=${() => onRemove(i)}>×</button></li>`)}</ul>`;
}
