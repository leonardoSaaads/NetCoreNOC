/* One circuit's outage, written by a person (ADR #587).
 *
 * `OutageForm` is the same on a case and on the customer's service level: when it went down, when it
 * was back, and how much of it does not count, with why. On a case a time left empty is the case's
 * own. `CircuitPick` finds the circuit the way the circuit list does, by any word of it. Times are
 * the customer's clock, as the server wrote them; nothing here converts one.
 */

import { html, Component } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";

/** "2h 28m", "1d 3h", "45m": how long something was down, to the minute. */
export function lasted(seconds) {
  const m = Math.max(0, Math.round(seconds / 60));
  if (!m) return seconds > 0 ? "under 1m" : "0m";
  const parts = [[Math.floor(m / 1440), "d"], [Math.floor(m / 60) % 24, "h"], [m % 60, "m"]];
  return parts.filter(([n]) => n).slice(0, 2).map(([n, unit]) => `${n}${unit}`).join(" ");
}

/** "2027-02-03 10:00", from the customer's clock. */
export const clockText = (written) => (written || "").replace("T", " ");

/** Which of the customer's circuits: words of it, and the few that have them all. */
export class CircuitPick extends Component {
  constructor(props) {
    super(props);
    this.state = { q: "", found: null, error: null };
    this.asked = 0;
  }

  async find(q) {
    const asked = ++this.asked;
    this.setState({ q, error: null });
    if (!q.trim()) { this.setState({ found: null }); return; }
    try {
      const query = new URLSearchParams({ q, limit: "6" });
      const { circuits, total } = await get(`/api/noc/customers/${this.props.customer}/circuits?${query}`);
      if (asked === this.asked) this.setState({ found: { circuits, total } });
    } catch (error) {
      if (asked === this.asked) this.setState({ error: failureText(error) });
    }
  }

  render({ id, label = "Circuit", busy, onPick }, { q, found, error }) {
    return html`<div class="pe-field sla-pick">
      <label for=${id}>${label}</label>
      <input id=${id} type="search" autocomplete="off" maxlength="200" value=${q} disabled=${busy}
        placeholder="Name, port, site…" onInput=${(e) => this.find(e.currentTarget.value)} />
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      ${found ? html`<ul aria-label="Circuits found">
        ${found.circuits.map((k) => html`<li key=${k.id}><button type="button" disabled=${busy} onClick=${() => onPick(k)}>
          <b class="mono">${k.designation}</b><span class="muted">${[k.a_end, k.z_end].filter(Boolean).join(" → ")}</span></button></li>`)}
        ${found.circuits.length ? null : html`<li class="muted">No circuit has those words.</li>`}
        ${found.total > found.circuits.length ? html`<li class="muted">${found.total - found.circuits.length} more: add a word.</li>` : null}
      </ul>` : null}
    </div>`;
  }
}

export class OutageForm extends Component {
  constructor(props) {
    super(props);
    const o = props.outage;
    this.state = { circuit: null, busy: false, error: null, removing: false,
      began: o ? o.began : "", ended: o && !o.follows && o.ended ? o.ended : "",
      part: !o || (o.counts && !o.less_minutes) ? "all" : o.counts ? "some" : "none",
      less: o && o.less_minutes ? String(o.less_minutes) : "", reason: (o && o.reason) || "", note: o ? o.note : "" };
  }

  path() {
    const { customer, outage } = this.props;
    return `/api/noc/customers/${customer}/outages${outage ? `/${outage.id}` : ""}`;
  }

  async run(act) {
    this.setState({ busy: true, error: null });
    try {
      this.props.onDone(await act());
    } catch (error) {
      this.setState({ busy: false, error: failureText(error) });
    }
  }

  save(event) {
    event.preventDefault();
    const { began, ended, part, less, reason, note, circuit } = this.state;
    const { outage } = this.props;
    this.run(() => post(this.path(), { began: began || null, ended: ended || null, note,
      counts: part !== "none", less_minutes: part === "some" ? Number(less) || 0 : 0, reason: part === "all" ? "" : reason,
      ...(outage ? { version: outage.version } : { circuit_id: circuit.id }) }));
  }

  render({ customer, outage, reasons, zone = outage && outage.zone, onCancel }, { circuit, busy, error, removing, began, ended, part, less, reason, note }) {
    const id = `outage-${outage ? outage.id : "new"}`;
    const set = (name) => (e) => this.setState({ [name]: e.currentTarget.value });
    const onCase = outage && outage.case;
    if (!outage && !circuit) {
      return html`<div class="panel-block sla-outage"><${CircuitPick} id=${`${id}-circuit`} label="Which circuit was down?"
          customer=${customer} onPick=${(k) => this.setState({ circuit: k })} />
        <div class="stepup-acts"><button type="button" onClick=${onCancel}>Cancel</button></div></div>`;
    }
    return html`<form class="panel-block sla-outage" onSubmit=${(e) => this.save(e)}>
      <h4 class="mono">${(outage || circuit).designation}</h4>
      <div class="pe-fields">
        <div class="pe-field"><label for=${`${id}-began`}>Went down <span class="muted">· ${zone}</span></label>
          <input id=${`${id}-began`} type="datetime-local" required=${!onCase} value=${began} onInput=${set("began")} /></div>
        <div class="pe-field"><label for=${`${id}-ended`}>Was back <span class="muted">· ${onCase ? "empty: with the case" : "empty: still down"}</span></label>
          <input id=${`${id}-ended`} type="datetime-local" value=${ended} onInput=${set("ended")} /></div>
        <div class="pe-field"><label for=${`${id}-part`}>Counts</label>
          <select id=${`${id}-part`} value=${part} onChange=${set("part")}>
            <option value="all">All of it</option><option value="some">All but some minutes</option><option value="none">None of it</option></select></div>
        ${part === "some" ? html`<div class="pe-field"><label for=${`${id}-less`}>Minutes that do not</label>
          <input id=${`${id}-less`} type="number" min="0.1" step="any" required value=${less} onInput=${set("less")} /></div>` : null}
        ${part === "all" ? null : html`<div class="pe-field"><label for=${`${id}-reason`}>Why</label>
          <select id=${`${id}-reason`} required value=${reason} onChange=${set("reason")}>
            <option value="">Choose…</option>${Object.entries(reasons).map(([key, label]) => html`<option key=${key} value=${key}>${label}</option>`)}</select></div>`}
        <div class="pe-field case-wide"><label for=${`${id}-note`}>Note</label>
          <input id=${`${id}-note`} maxlength="500" value=${note} onInput=${set("note")} /></div>
      </div>
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      <div class="stepup-acts">
        <button type="submit" class="primary" disabled=${busy}>${busy ? "Saving…" : "Save"}</button>
        <button type="button" onClick=${onCancel}>Cancel</button>
        ${!outage ? null : removing ? html`<span class="wb-confirm">Recorded by mistake?${" "}
            <button type="button" class="danger" disabled=${busy} onClick=${() => this.run(() => post(`${this.path()}/delete`, {}))}>Remove</button>
            <button type="button" onClick=${() => this.setState({ removing: false })}>Keep</button></span>`
          : html`<button type="button" class="linkish danger-link" onClick=${() => this.setState({ removing: true })}>Remove</button>`}
      </div>
    </form>`;
  }
}
