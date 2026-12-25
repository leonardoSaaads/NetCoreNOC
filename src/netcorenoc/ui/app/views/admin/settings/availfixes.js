/* Settings → System → Availability: each check, and the one button that puts it right (ADR #556).
 *
 * A check that is not OK carries a `fix` from the server (`engine/operate/availfix.py`), of one of
 * four kinds: **act** — the appliance does it now (*Back up now*, *Rehearse a restore*);
 * **go** — the screen where it is set; **copy** — a command for the server, copied with one
 * click; **monitor** — the address an uptime monitor should call. A request already made says
 * so beside its check: asked, taken by the backup service, or done.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { post, failureText } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { relative, timeTitle } from "../../../core/format.js";
import { STATES, StateChip } from "./availcluster.js";

const KIND = { backup: "backup", drill: "restore_drill" };
const ACT_ICON = { backup: "download", drill: "play" };

/** A command or an address, shown, and copied with one click. */
export class CopyFix extends Component {
  constructor(props) {
    super(props);
    this.state = { copied: false };
  }

  async copy() {
    try {
      await globalThis.navigator.clipboard.writeText(this.props.text);
      this.setState({ copied: true });
    } catch { /* the text stays selectable */ }
  }

  render({ label, text }, { copied }) {
    return html`<div class="avl-copy"><span>${label}</span><code>${text}</code>
      <button type="button" aria-label=${`Copy: ${text}`} onClick=${() => this.copy()}>
        <${Icon} name=${copied ? "check" : "copy"} /> ${copied ? "Copied" : "Copy"}</button></div>`;
  }
}

/** One fix: a button, a link, or a command to copy. */
export class Fix extends Component {
  constructor(props) {
    super(props);
    this.state = { busy: false, said: null, error: null };
  }

  async act() {
    this.setState({ busy: true, error: null });
    try {
      const out = await post("/api/availability/act", { act: this.props.fix.act });
      const said = out.backup ? `Backup ${out.backup} started.`
        : out.asked ? "Asked: the backup service starts it within half a minute."
        : "Already asked: the backup service has not taken it yet.";
      this.setState({ busy: false, said });
      if (this.props.onDone) globalThis.setTimeout(this.props.onDone, 4000);
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  render({ fix }, { busy, said, error }) {
    if (fix.go) return html`<a class="button avl-fix" href=${fix.go}>${fix.label} <${Icon} name="chevron" /></a>`;
    if (fix.copy) return html`<${CopyFix} label=${fix.label} text=${fix.copy} />`;
    if (fix.monitor) return html`<${CopyFix} label=${fix.label} text=${`${globalThis.location?.origin || ""}${fix.monitor}`} />`;
    return html`<span class="avl-fix-act"><button type="button" class="primary avl-fix" disabled=${busy}
        onClick=${() => this.act()}><${Icon} name=${ACT_ICON[fix.act]} />
        ${busy ? "Asking…" : fix.label}</button>
      ${said ? html`<small class="ok" role="status">${said}</small>` : null}
      ${error ? html`<small class="err" role="alert">${error}</small>` : null}</span>`;
  }
}

/** What was asked of the backup service for this check, if anything is still open. */
function Asked({ request, done }) {
  if (!request || (done && done >= request.requested_at)) return null;
  const state = request.taken_at ? "running" : "waiting for the backup service";
  return html`<small class="muted">Asked <span title=${timeTitle(request.requested_at)}>${relative(request.requested_at)}</span
    >${` by ${request.requested_by} · ${state}`}</small>`;
}

/** Checks as a list: the state, what is checked, one line, and the fix. */
export function CheckList({ checks, requests = {}, lastGood = {}, onDone, label = "Availability checks",
  empty = "Nothing to check here." }) {
  if (!checks.length) return html`<p class="set-note">${empty}</p>`;
  return html`<ul class="avl-checks" aria-label=${label}>${checks.map((c) => {
    const kind = c.fix?.act ? KIND[c.fix.act] : c.key === "backup" ? "backup" : c.key === "drill" ? "restore_drill" : null;
    return html`<li key=${c.key} class=${cx("avl-check", `avl-check-${(STATES[c.state] || STATES.unknown)[0]}`)}>
      <${StateChip} state=${c.state} />
      <div><b>${c.label}</b><p>${c.detail}</p>
        ${kind ? html`<${Asked} request=${requests[kind]} done=${(lastGood[kind] || {}).finished_at} />` : null}</div>
      ${c.fix ? html`<div class="avl-check-fix"><${Fix} fix=${c.fix} onDone=${onDone} /></div>` : null}</li>`;
  })}</ul>`;
}
