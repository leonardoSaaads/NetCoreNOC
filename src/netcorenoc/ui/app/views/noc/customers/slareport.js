/* The parts of a customer's month, each drawn from the one answer (ADR #587): the figures, the
 * goals, the circuits that were down, the outages they were worked out from, and what may be
 * missing. A figure the server could not work out is a dash and says so; nothing is computed here
 * but words.
 */

import { html, Component } from "../../../core/dom.js";
import { failureText } from "../../../core/api.js";
import { csv, save } from "../../../core/files.js";
import { plural } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { OutageForm, clockText, lasted } from "./outageform.js";
import { asks, over } from "./slaform.js";

const shown = (value, unit) => (value == null ? "—" : unit === "%" ? `${value}%` : unit === "h" ? lasted(value * 3600) : String(value));

export function Figures({ report }) {
  const all = report.all;
  return html`<dl class="highlights sla-figures">
    <div><dt>Availability</dt><dd>${shown(all.availability, "%")}</dd></div>
    <div><dt>Time down</dt><dd>${lasted(all.down_s)}</dd></div>
    <div><dt>Outages</dt><dd>${all.outages}</dd></div>
    <div><dt>Longest</dt><dd>${lasted(all.longest_s)}</dd></div>
    <div><dt>Circuits</dt><dd>${report.circuits}</dd></div>
  </dl>`;
}

function Verdict({ ok }) {
  if (ok == null) return html`<span class="muted">Nothing to measure</span>`;
  return html`<span class=${ok ? "badge badge-ok" : "badge badge-alarm"}>${ok ? "Met" : "Missed"}</span>`;
}

export function Goals({ report }) {
  if (!report.goals.length) return null;
  return html`<section class="panel-block" aria-label="The contract">
    <h4 class="book-sub">The contract</h4>
    <ul class="sla-goals">${report.goals.map((g, i) => html`<li key=${i}>
      <${Verdict} ok=${g.covers ? g.met === g.covers : null} />
      <div><b>${asks(g, g)}</b> <span class="muted">over ${over(g.months)} · ${g.circuits ? `“${g.circuits}”` : "every circuit"}</span>
        <p class="muted">${g.covers ? `${g.met} of ${plural(g.covers, "circuit")} met it · together ${shown(g.value, g.unit)}`
          : "No circuit has those words."}</p></div></li>`)}</ul>
  </section>`;
}

/** The goals a circuit missed, in words, with what it had. */
function missed(row, goals) {
  return row.goals.map((j, i) => (j && j.ok === false ? `${goals[i].label} ${shown(j.value, goals[i].unit)}${goals[i].months > 1
    ? ` in ${over(goals[i].months)}` : ""}` : null)).filter(Boolean);
}

export class Circuits extends Component {
  constructor(props) {
    super(props);
    this.state = { error: null };
  }

  /** Every circuit of the month, those with nothing to tell included. */
  async download() {
    const { c, every } = this.props;
    try {
      const { report } = await every();
      const goals = report.goals.map((g) => `${asks(g, g)}${g.months > 1 ? ` over ${over(g.months)}` : ""}${g.circuits ? ` (${g.circuits})` : ""}`);
      save(`${c.slug}-${report.month}-circuits.csv`, csv(
        ["circuit", "a_end", "z_end", "bandwidth", "availability_percent", "down_minutes", "outages", "longest_minutes", ...goals],
        report.rows.map((r) => [r.designation, r.a_end, r.z_end, r.bandwidth, r.availability, minutes(r.down_s), r.outages,
          minutes(r.longest_s), ...r.goals.map((j) => (!j || j.ok == null ? "" : `${j.ok ? "met" : "missed"} ${j.value}`))])));
      this.setState({ error: null });
    } catch (error) {
      this.setState({ error: failureText(error) });
    }
  }

  render({ c, report }, { error }) {
    const { rows, goals, clean } = report;
    return html`<section class="panel-block" aria-label="Circuits">
      <div class="sla-head"><h4 class="book-sub">Circuits</h4>
        <button type="button" class="linkish" disabled=${!report.circuits} onClick=${() => this.download()}><${Icon} name="download" /> CSV</button></div>
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      ${rows.length ? html`<div class="table-scroll"><table class="ckt-table">
        <caption class="visually-hidden">Circuits that were down, or missed a goal</caption>
        <thead><tr><th scope="col">Circuit</th><th scope="col">Availability</th><th scope="col">Down</th><th scope="col">Outages</th>
          <th scope="col">Longest</th>${goals.length ? html`<th scope="col">Missed</th>` : null}</tr></thead>
        <tbody>${rows.map((r) => html`<tr key=${r.id}>
          <td><a class="mono" href=${`#/customers/${c.id}/circuits/${r.id}`}>${r.designation}</a>
            <span class="muted sla-ends">${[r.a_end, r.z_end].filter(Boolean).join(" → ")}</span></td>
          <td>${shown(r.availability, "%")}</td><td class="sla-time">${lasted(r.down_s)}</td><td>${r.outages}</td><td class="sla-time">${lasted(r.longest_s)}</td>
          ${goals.length ? html`<td class="sla-missed">${missed(r, goals).map((m) => html`<span class="badge badge-alarm" key=${m}>${m}</span> `)}</td>` : null}</tr>`)}</tbody>
      </table></div>` : null}
      <p class="muted">${rows.length ? "And " : ""}${plural(clean, "circuit")} with no outage.</p>
    </section>`;
  }
}

const minutes = (seconds) => Math.round(seconds / 6) / 10;

export class Outages extends Component {
  constructor(props) {
    super(props);
    this.state = { editing: null };
  }

  long(o) { return (o.ended_at ?? Date.now() / 1000) - o.began_at; }

  download() {
    const { c, sla } = this.props;
    save(`${c.slug}-${sla.report.month}-outages.csv`, csv(
      ["circuit", "went_down", "was_back", "time_zone", "minutes", "minutes_not_counted", "counts", "why_not", "case", "note"],
      sla.outages.map((o) => [o.designation, clockText(o.began), clockText(o.ended), sla.zone, minutes(this.long(o)),
        o.counts ? o.less_minutes : minutes(this.long(o)), o.counts ? "yes" : "no", o.reason_label, o.case, o.note])));
  }

  render({ c, sla, onChanged }, { editing }) {
    const { outages } = sla;
    const close = () => this.setState({ editing: null });
    return html`<section class="panel-block" aria-label="Outages">
      <div class="sla-head"><h4 class="book-sub">Outages <span class="muted">· ${sla.zone} time</span></h4>
        <button type="button" class="linkish" disabled=${!outages.length} onClick=${() => this.download()}><${Icon} name="download" /> CSV</button></div>
      ${outages.length ? html`<div class="table-scroll"><table class="ckt-table">
        <caption class="visually-hidden">The outages this month was worked out from</caption>
        <thead><tr><th scope="col">Circuit</th><th scope="col">Went down</th><th scope="col">Was back</th><th scope="col">Lasted</th>
          <th scope="col">Case</th><th scope="col">Note</th><th scope="col" class="ckt-acts"><span class="visually-hidden">Actions</span></th></tr></thead>
        <tbody>${outages.map((o) => (o.id === editing ? html`<tr key=${o.id}><td colspan="7" class="sla-editing">
          <${OutageForm} customer=${c.id} outage=${o} reasons=${sla.reasons} onDone=${() => { close(); onChanged(); }}
            onCancel=${close} /></td></tr>` : html`<tr key=${o.id}>
          <td class="mono">${o.designation}</td><td class="sla-time">${clockText(o.began)}</td>
          <td class="sla-time">${o.ended ? clockText(o.ended) : html`<span class="badge badge-warn">Still down</span>`}</td>
          <td>${lasted(this.long(o))}${o.counts && !o.less_minutes ? null : html`<span class="muted sla-ends">${o.counts
            ? `${lasted(o.less_minutes * 60)} not counted` : "not counted"}: ${o.reason_label}</span>`}</td>
          <td class="sla-time">${o.case ? html`<a href=${`#/cases/${o.case}`}>#${o.case}</a>` : html`<span class="muted">by hand</span>`}</td>
          <td>${o.note}</td>
          <td class="ckt-acts"><button type="button" class="linkish" aria-label=${`Change the outage of ${o.designation}`}
            onClick=${() => this.setState({ editing: o.id })}>Change</button></td></tr>`))}</tbody>
      </table></div>` : html`<p class="muted">None recorded.</p>`}
    </section>`;
  }
}

/** What the month cannot know, and where to look. */
export function Missing({ sla }) {
  const { report, gaps, since, outages } = sla;
  const down = outages.filter((o) => !o.ended).length;
  return html`<div class="sla-missing muted">
    <p><${Icon} name="info" /> Worked out from the outages above: a trap that never arrived is not here.</p>
    <ul>
      ${down ? html`<li>${plural(down, "outage")} still open.</li>` : null}
      ${since > report.from ? html`<li>Turned on after this month began: before that, only what was written by hand.</li>` : null}
      ${gaps.length ? html`<li>This appliance dropped traps at ${gaps.slice(0, 5).map((g) => clockText(g.began)).join(", ")}${gaps.length > 5 ? "…" : ""}.</li>` : null}
    </ul>
  </div>`;
}
