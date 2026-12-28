/* A text of the case, read here (ADR #602): a log, a configuration, JSON, a table.
 *
 * A log has more lines than a screen, so the server gives some at a time and searches the whole of
 * it: what is typed in Find, or one of the phrases a routine was told to look for, leaves only the
 * lines that hold it, and the number of a line opens the file around it. A configuration has a
 * second view, what changed since the same file last came from the same device, with a sign beside
 * each line and never a colour alone.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, failureText } from "../../../core/api.js";
import { count, plural, relative } from "../../../core/format.js";

/** The lines asked for at a time, and how many stand before the one somebody jumps to. */
const MOST = 400, BEFORE = 12;
/** How long after the last key a search is asked. */
const SETTLES_MS = 300;

/** A line with what is looked for marked in it. */
function Marked({ line, find }) {
  const wanted = find.toLowerCase(), low = line.toLowerCase();
  // A letter whose capital is two (İ) would shift what is cut: such a line is shown unmarked.
  if (!wanted || low.length !== line.length) return line;
  const out = [];
  let from = 0;
  for (let at = low.indexOf(wanted); at >= 0; at = low.indexOf(wanted, from)) {
    out.push(line.slice(from, at), html`<mark>${line.slice(at, at + wanted.length)}</mark>`);
    from = at + wanted.length;
  }
  return [...out, line.slice(from)];
}

/** Numbered lines; `onGo` makes each number a way to the file around it. */
export function Lines({ at, lines, find = "", here, onGo, label }) {
  return html`<ol class="ft-lines" tabindex="0" aria-label=${label}>
    ${lines.map((line, i) => html`<li key=${at[i]} class=${cx(at[i] === here && "ft-here")}>
      ${onGo ? html`<button type="button" class="ft-no" title="Show what is around it"
        aria-label=${`Line ${at[i]}: show what is around it`} onClick=${() => onGo(at[i])}>${at[i]}</button>`
        : html`<span class="ft-no" aria-hidden="true">${at[i]}</span>`}
      <code><${Marked} line=${line} find=${find} /></code></li>`)}
  </ol>`;
}

export class FileText extends Component {
  constructor(props) {
    super(props);
    this.state = { typed: "", find: "", here: null, page: null, busy: false, error: null };
  }

  componentDidMount() { this.read(1, this.props.find || ""); }
  componentWillUnmount() { globalThis.clearTimeout(this.waits); }

  /** From line `first`; `more` adds to what is shown. An answer to an older question is dropped. */
  async read(first, find, { here = null, more = false, end = false } = {}) {
    const asked = this.asked = {};
    this.setState({ busy: true, error: null, find, here });
    const query = new URLSearchParams({ first, lines: MOST, ...(find ? { find } : {}) });
    try {
      const got = await get(`${this.props.href}/text?${query}`);
      if (asked !== this.asked) return;
      const was = more ? this.state.page : null;
      const page = was ? { ...got, at: [...was.at, ...got.at], lines: [...was.lines, ...got.lines] } : got;
      this.setState({ page, busy: false });
      if (here) this.box?.querySelector(".ft-here")?.scrollIntoView?.({ block: "center" });
      if (end) this.box?.querySelector(".ft-lines")?.lastElementChild?.scrollIntoView?.({ block: "end" });
    } catch (error) {
      if (asked === this.asked) this.setState({ busy: false, error: failureText(error) });
    }
  }

  look(typed, now = false) {
    this.setState({ typed });
    globalThis.clearTimeout(this.waits);
    this.waits = globalThis.setTimeout(() => this.read(1, typed.trim()), now ? 0 : SETTLES_MS);
  }

  render({ name, marks }, { typed, find, here, page, busy, error }) {
    const first = page && page.at[0];
    return html`<div class="ft" ref=${(el) => { this.box = el; }}>
      <div class="ft-bar">
        <input type="search" class="ft-find" value=${typed} maxlength="200" placeholder="Find in this file"
          aria-label="Find in this file" onInput=${(e) => this.look(e.currentTarget.value)}
          onKeyDown=${(e) => { if (e.key === "Enter") { e.preventDefault(); this.look(typed, true); } }} />
        ${(marks || []).map(([phrase, times]) => html`<button type="button" key=${phrase} disabled=${!times}
          class=${cx("ft-mark", find === phrase && "on")} aria-pressed=${find === phrase ? "true" : "false"}
          onClick=${() => this.look(find === phrase ? "" : phrase, true)}>${phrase} <b>${count(times)}</b></button>`)}
        ${page && page.next && !find ? html`<button type="button" class="ft-mark" disabled=${busy}
          onClick=${() => this.read(page.total - MOST + 1, "", { end: true })}>Last lines</button>` : null}
        <span class="ft-said muted" role="status">${!page ? "" : find
          ? `${plural(page.found, "line")} of ${count(page.total)}`
          : `Lines ${count(first || 0)}–${count(page.at.at(-1) || 0)} of ${count(page.total)}`}</span>
      </div>
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      ${!page ? (error ? null : html`<p class="muted">Reading it…</p>`)
        : !page.lines.length ? html`<p class="muted">No line has “${find}”.</p>`
        : html`${!find && first > 1 ? html`<button type="button" class="ft-more" disabled=${busy}
              onClick=${() => this.read(1, "")}>From the first line</button>` : null}
          <${Lines} at=${page.at} lines=${page.lines} find=${find} here=${here} label=${name}
            onGo=${find ? (n) => { this.setState({ typed: "" }); this.read(Math.max(n - BEFORE, 1), "", { here: n }); } : null} />
          ${page.next ? html`<button type="button" class="ft-more" disabled=${busy}
            onClick=${() => this.read(page.next, find, { here, more: true })}>${busy ? "Reading…" : "Show more"}</button>` : null}`}
    </div>`;
  }
}

const SIGN = { new: "+", gone: "−" };
const SAID = { new: "added: ", gone: "removed: " };

/** What is not as it was the last time this file came from this device. */
export class FileChanges extends Component {
  constructor(props) {
    super(props);
    this.state = { told: null, error: null };
  }

  async componentDidMount() {
    try {
      this.setState({ told: await get(`${this.props.href}/changes`) });
    } catch (error) {
      this.setState({ error: failureText(error) });
    }
  }

  render({ host }, { told, error }) {
    if (error) return html`<p class="err" role="alert">${error}</p>`;
    if (!told) return html`<p class="muted">Comparing…</p>`;
    if (!told.before) return html`<p class="muted">Nothing to compare yet: it is the first of this name from ${host}.</p>`;
    const { rows, before } = told;
    const since = html`<a href=${`#/cases/${before.case}`}>case #${before.case}</a>, ${relative(before.at)}`;
    if (!rows.length) return html`<p class="ft-since">The same as in ${since}.</p>`;
    return html`<div class="ft">
      <p class="ft-since"><b class="ft-added">+${count(told.new)}</b> <b class="ft-gone">−${count(told.gone)}</b> since ${since}</p>
      <ol class="ft-lines ft-changes" tabindex="0" aria-label="What changed">
        ${rows.map((r, i) => (r.kind === "skip" ? html`<li key=${i} class="ft-skip" aria-hidden="true">⋯</li>`
          : html`<li key=${i} class=${`ft-${r.kind}`}><span class="ft-no" aria-hidden="true">${r.at}</span>
            <span class="ft-sign" aria-hidden="true">${SIGN[r.kind] || ""}</span>
            <code>${SAID[r.kind] ? html`<span class="visually-hidden">${SAID[r.kind]}</span>` : null}${r.line}</code></li>`))}
      </ol>
      ${told.more ? html`<p class="muted">There is more: download both to compare them whole.</p>` : null}
    </div>`;
  }
}
