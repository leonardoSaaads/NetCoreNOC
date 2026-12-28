/* NOC → Customers → Records: what is kept of a customer, and what was done about it (ADR #611).
 *
 * Two things only its admins see. **How long its closed cases are kept**, as the line a case goes
 * along after it closes: until when its files, until when what was written in it, and what always
 * stays. For good until somebody says otherwise. Choosing a shorter time asks the server what that
 * would erase today, and erasing anything takes the person's own proof, on the spot. **What was
 * done**: the audit rows about this customer, and the same rows to take away.
 */

import { html, Component } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { save } from "../../../core/files.js";
import { absolute, count, plural, relative } from "../../../core/format.js";
import { StepUpFields, enrolment, stepupBody } from "../../../signin/stepup.js";
import { AuditRows, OutcomePicker } from "../../../widgets/auditrows.js";
import { Icon } from "../../../widgets/icons.js";

const MONTHS = { 90: "3 months", 180: "6 months", 365: "1 year", 730: "2 years", 1825: "5 years" };
const said = (days) => (days == null ? "For good" : MONTHS[days] || plural(days, "day"));

export function CustomerRecords({ c }) {
  const base = `/api/noc/customers/${c.id}`;
  return html`<div class="records"><${Keeping} base=${base} /><${Done} base=${base} name=${c.name} /></div>`;
}

class Keeping extends Component {
  constructor(props) {
    super(props);
    this.state = { now: null, files: null, cases: null, erases: null, busy: false, error: null, saved: false };
    this.proof = {};
  }

  componentDidMount() { this.read(); }

  show(now) { this.setState({ now, files: now.files_days, cases: now.cases_days, erases: null, busy: false, error: null }); }

  async read() {
    try {
      this.show(await get(`${this.props.base}/records`));
    } catch (error) {
      this.setState({ error: failureText(error) });
    }
  }

  /** Another time chosen: what it would erase today, before anything is saved. */
  async choose(patch) {
    const { files, cases } = { files: this.state.files, cases: this.state.cases, ...patch };
    const forGood = files == null && cases == null;
    const asked = new URLSearchParams({ ...(files == null ? {} : { files_days: files }), ...(cases == null ? {} : { cases_days: cases }) });
    this.setState({ files, cases, erases: forGood ? { files: 0, cases: 0 } : null, error: null, saved: false });
    if (forGood) return;
    try {
      const { erases } = await get(`${this.props.base}/records?${asked}`);
      if (this.state.files === files && this.state.cases === cases) this.setState({ erases });
    } catch (error) {
      this.setState({ error: failureText(error) });
    }
  }

  async save(event) {
    event.preventDefault();
    const { files, cases, erases } = this.state;
    this.setState({ busy: true, error: null });
    try {
      const stepup = erases.files || erases.cases ? { stepup: stepupBody(this.proof) } : {};
      this.show(await post(`${this.props.base}/records`, { files_days: files, cases_days: cases, ...stepup }));
      this.setState({ saved: true });
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  step(key, label, icon) {
    const { now } = this.state;
    const value = this.state[key];
    const days = [...new Set([...now.choices, ...(now[`${key}_days`] ? [now[`${key}_days`]] : [])])].sort((a, b) => a - b);
    return html`<li class="keep-step">
      <span class="keep-mark"><${Icon} name=${icon} /></span>
      <label for=${`keep-${key}`}>${label}</label>
      <select id=${`keep-${key}`} value=${value == null ? "" : String(value)}
        onChange=${(e) => this.choose({ [key]: Number(e.currentTarget.value) || null })}>
        <option value="">${said(null)}</option>
        ${days.map((n) => html`<option key=${n} value=${String(n)}>${said(n)}</option>`)}
      </select>
    </li>`;
  }

  /** What saving erases today, and the proof it takes; nothing where it erases nothing. */
  erases() {
    const { files, cases } = this.state.erases;
    if (!files && !cases) return null;
    const what = [cases ? `all that was written in ${plural(cases, "closed case")}` : null,
      files ? `the files of ${plural(files, "closed case")}` : null].filter(Boolean).join(", and ");
    return html`<p class="warnbox"><b>Erases today</b> ${what}. It cannot be undone.</p>
      <${StepUpFields} secondFactor=${enrolment()} onChange=${(v) => { this.proof = v; }} />`;
  }

  render(_props, { now, files, cases, erases, busy, error, saved }) {
    const changed = now && (files !== now.files_days || cases !== now.cases_days);
    return html`<form class="panel-block keep" aria-labelledby="keep-title" onSubmit=${(e) => this.save(e)}>
      <header class="part-head"><h3 id="keep-title">Closed cases</h3>
        ${now ? html`<p class="muted">${now.closed ? `${count(now.closed)} since ${absolute(now.since).slice(0, 10)}` : "None yet"}
          ${now.shared ? html` · <span title="Kept until the other customer's time is over too">${count(now.shared)} shared with another customer</span>` : null}</p>` : null}
      </header>
      ${!now ? (error ? null : html`<p class="muted">Counting its cases…</p>`) : html`
        <ol class="keep-line">
          <li class="keep-step"><span class="keep-mark"><${Icon} name="check" /></span><span>A case closes</span></li>
          ${this.step("files", "Its files are kept", "doc")}
          ${this.step("cases", "What was written, too", "chat")}
          <li class="keep-step"><span class="keep-mark"><${Icon} name="lock" /></span><span>Its dates, cause and outages stay</span></li>
        </ol>
        ${changed && erases ? this.erases() : null}
        ${changed ? html`<div class="stepup-acts">
          <button type="submit" class=${erases && (erases.files || erases.cases) ? "warn" : "primary"} disabled=${busy || !erases}>
            ${busy ? "Saving…" : erases && (erases.files || erases.cases) ? "Save and erase" : "Save"}</button>
          <button type="button" onClick=${() => this.show(now)}>Cancel</button></div>`
          : saved ? html`<p class="ok-note" role="status">Saved.</p>`
          : now.updated_at ? html`<p class="hint">Set by ${now.updated_by} ${relative(now.updated_at)}.</p>` : null}`}
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
    </form>`;
  }
}

class Done extends Component {
  constructor(props) {
    super(props);
    this.state = { rows: null, more: false, q: "", outcome: "", busy: false, error: null };
    this.typing = null;
  }

  componentDidMount() { this.read(true); }

  componentWillUnmount() { globalThis.clearTimeout(this.typing); }

  async read(reset) {
    const { rows, q, outcome } = this.state;
    const asked = new URLSearchParams({ ...(q.trim() ? { q: q.trim() } : {}), ...(outcome ? { outcome } : {}),
      ...(reset || !rows || !rows.length ? {} : { before: rows[rows.length - 1].id }) });
    this.setState({ busy: true, error: null });
    try {
      const page = await get(`${this.props.base}/audit?${asked}`);
      this.setState({ busy: false, more: page.more, rows: reset ? page.rows : [...rows, ...page.rows] });
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  search(q) {
    this.setState({ q });
    globalThis.clearTimeout(this.typing);
    this.typing = globalThis.setTimeout(() => this.read(true), 350);
  }

  async take() {
    try {
      save("audit.ndjson", await get(`${this.props.base}/audit/export`), "application/x-ndjson");
    } catch (error) {
      this.setState({ error: failureText(error) });
    }
  }

  render(_props, { rows, more, q, outcome, busy, error }) {
    return html`<section class="records-done" aria-labelledby="done-title">
      <header class="part-head"><h3 id="done-title">What was done</h3>
        <button type="button" class="part-act" title="Every row, each with its hash (NDJSON)" onClick=${() => this.take()}>
          <${Icon} name="download" /> Export</button></header>
      <div class="audit-filters" role="search" aria-label="Filter what was done">
        <label class="audit-search"><${Icon} name="search" /><input type="search" placeholder="Action, person or object"
          aria-label="Search" value=${q} onInput=${(e) => this.search(e.currentTarget.value)} /></label>
        <${OutcomePicker} value=${outcome} onPick=${(picked) => this.setState({ outcome: picked }, () => this.read(true))} />
      </div>
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      ${rows === null ? (error ? null : html`<p class="muted">Reading its audit rows…</p>`)
        : rows.length ? html`<${AuditRows} rows=${rows} />`
        : html`<div class="audit-empty"><${Icon} name="audit" /> ${q || outcome ? "Nothing matches." : "Nothing yet."}</div>`}
      ${more ? html`<button type="button" class="audit-more" disabled=${busy} onClick=${() => this.read(false)}>
        ${busy ? "Reading…" : "Load older"}</button>` : null}
    </section>`;
  }
}
