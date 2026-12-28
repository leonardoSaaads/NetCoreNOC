/* The window where an operator says which situation these alarms belong to (ADR #588).
 *
 * One step: pick a situation, read what will happen, press the button that says it. New and Open
 * are one list, most likely first, each row with the facts that rank it — devices in common, the
 * same customer, how close they started (`GET /api/situations/{sid}/related`). Nothing is sent by
 * picking a row, so a row can be compared with the next before anything changes.
 *
 * ## Which situation survives
 *
 * An **Open** one always does: it is confirmed work, perhaps with a NOC case, and never disappears
 * into a grouping nobody confirmed. Otherwise the picked one joins this one. The strip under the
 * list draws which joins which and how many alarms the result holds.
 *
 * ## How sure
 *
 * Three words in place of a percentage: people place themselves on three steps and guess at a
 * hundred. They carry 40, 80 and 100 %, and below 50 % a gesture is recorded and teaches the
 * models nothing (`engine/model/confidence.py`), which is what *Unsure* says.
 */
import { html, Component, cx } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { Dialog } from "../../../widgets/dialog.js";
import { Icon } from "../../../widgets/icons.js";
import { Badge, Segmented } from "../../../widgets/widgets.js";
import { age, plural, timeTitle } from "../../../core/format.js";
import * as store from "../../../core/store.js";

const SURE = [["0.4", "Unsure", "Recorded, and the models learn nothing from it"],
  ["0.8", "Likely", "The models learn from it"], ["1", "Certain", "The models learn the most from it"]];
/** More rows than this and the list is worth a filter. */
const MANY = 5;

const name = (s) => s.operator_name || s.model_name || s.derived_name || "unnamed";

/** The console's own list, for when the server cannot rank. */
function peers(sid, status) {
  return (store.get().situations || []).filter((s) => s.id !== sid && s.status === status && (s.alarm_count ?? 0) > 0);
}

/** Why a candidate ranks where it does, in the words an operator checks by eye. */
function reasons(s) {
  const out = [];
  if (s.shared_devices) out.push(`${plural(s.shared_devices, "device")} in common`);
  if (s.same_customer) out.push("same customer");
  if (s.gap_s != null) out.push(s.gap_s < 60 ? "started together" : `started ${age(0, s.gap_s)} apart`);
  return out;
}

/** The server's order (`api/situations/related.py`), over the two statuses together. */
const likelier = (a, b) => (b.shared_devices ?? 0) - (a.shared_devices ?? 0)
  || Number(b.same_customer ?? 0) - Number(a.same_customer ?? 0)
  || (a.gap_s ?? Infinity) - (b.gap_s ?? Infinity);

export class MergeBox extends Component {
  constructor(props) {
    super(props);
    this.state = { list: null, filter: "", pick: null, sure: "0.8" };
  }

  async componentDidMount() {
    const { sid } = this.props;
    const read = async (status) => {
      try {
        const rows = await get(`/api/situations/${sid}/related?status=${status}`);
        return Array.isArray(rows) ? rows : peers(sid, status);
      } catch { return peers(sid, status); }
    };
    const [open, fresh] = await Promise.all([read("open"), read("new")]);
    this.setState({ list: [...open, ...fresh].sort(likelier) });
  }

  /** The picked situation, "split" for one of their own, or null. */
  picked() {
    const { pick, list } = this.state;
    return pick === "split" ? "split" : (list || []).find((s) => s.id === pick) || null;
  }

  go() {
    const target = this.picked();
    if (target) this.props.onGo(target === "split" ? null : target, Number(this.state.sure));
  }

  render({ sid, count, moving, whole, joins, busy, error, onClose }, { list, filter, pick, sure }) {
    const target = this.picked();
    const needle = filter.trim().toLowerCase();
    const shown = (list || []).filter((s) => !needle || `#${s.id} ${name(s)}`.toLowerCase().includes(needle));
    const leaves = target && target !== "split" && (moving || joins(target));
    const act = !target ? (moving && !whole ? "Move" : "Merge")
      : target === "split" ? "Move to a new situation"
      : moving && !whole ? `Move to #${target.id}` : leaves ? `Merge into #${target.id}` : `Merge #${target.id} in`;
    return html`<${Dialog} icon="link" onClose=${onClose} onSubmit=${() => this.go()}
        title=${moving && !whole ? `Move ${plural(moving, "alarm")}` : `Merge situation #${sid}`}
        sub=${moving && !whole ? "Pick where they belong" : "Pick the situation it belongs with"}
        acts=${html`<button type="button" onClick=${onClose}>Cancel</button>
          <button type="submit" class="primary" disabled=${!target || busy}>${busy ? "Working…" : act}</button>`}>
      ${(list || []).length > MANY ? html`<input type="search" value=${filter} aria-label="Find a situation"
        placeholder="Number or name" onInput=${(e) => this.setState({ filter: e.target.value })} />` : null}
      <ul class="picks">
        ${moving && !whole ? html`<${Pick} on=${pick === "split"} onPick=${() => this.setState({ pick: "split" })}
          kind="split" title="A new situation" facts=${["on their own"]} />` : null}
        ${shown.map((s) => html`<${Pick} key=${s.id} on=${pick === s.id} kind=${s.status} row=${s}
          title=${name(s)} facts=${reasons(s)} onPick=${() => this.setState({ pick: s.id })} />`)}
      </ul>
      ${list === null ? html`<p class="hint" role="status">Finding the likely ones…</p>`
        : shown.length === 0 && !moving ? html`<p class="hint">${needle ? "None matches." : "There is no other live situation."}</p>` : null}
      ${target ? html`<${Result} sid=${sid} count=${count} moving=${whole ? count : moving} target=${target} leaves=${leaves} />` : null}
      <div class="sure"><span id="sure-label">How sure are you?</span>
        <${Segmented} label="How sure are you?" options=${SURE} value=${sure} disabled=${busy}
          onChange=${(v) => this.setState({ sure: v })} /></div>
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
    </${Dialog}>`;
  }
}

/** One situation to pick: the whole row is the control. */
function Pick({ on, kind, row, title, facts, onPick }) {
  return html`<li><label class=${cx("pick", on && "on")} data-kind=${kind} data-id=${row?.id}>
    <input type="radio" name="pick" checked=${on} onChange=${onPick} />
    <span class="pick-main"><b>${row ? html`<span class="sid">#${row.id}</span> ` : null}${title}</b>
      <span class="pick-facts">${facts.map((f) => html`<span key=${f}>${f}</span>`)}</span></span>
    ${row ? html`<${Badge} tone=${row.status === "open" ? "quiet" : "alarm"}>${row.status}<//>
      <span class="pick-n">${plural(row.alarm_count, "alarm")}<small class="muted" title=${timeTitle(row.updated_at)}>${age(row.updated_at)}</small></span>` : null}
  </label></li>`;
}

/** What the press will do: which one joins which, and what the result holds. */
function Result({ sid, count, moving, target, leaves }) {
  const moved = moving || (leaves ? count : target.alarm_count);
  const from = leaves || target === "split" ? sid : target.id;
  const to = target === "split" ? null : leaves ? target.id : sid;
  const total = target === "split" ? moved : (leaves ? target.alarm_count : count) + moved;
  return html`<p class="result" role="status">
    <b class="sid">#${from}</b><span class="result-arrow"><small>${plural(moved, "alarm")}</small></span>
    <b>${to ? html`<span class="sid">#${to}</span>` : "New"}</b><span class="muted">${plural(total, "alarm")} in it</span></p>`;
}
