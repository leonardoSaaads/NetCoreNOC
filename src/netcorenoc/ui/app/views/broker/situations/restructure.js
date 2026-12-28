/* Merging and moving: the two gestures that change which alarms are in a situation (ADR #489).
 *
 * They sit in the decision bar beside *Confirm grouping*: an operator who finds a grouping wrong
 * fixes it, by merging it with the situation it belongs to or by moving out the members that do
 * not belong. Neither opens a situation; only *Confirm grouping* does
 * (`store/situations/situations.py` TRANSITIONS). The window they open is `mergebox.js`; this
 * file turns what was picked there into the one request it is.
 *
 * ## One gesture, one request (ADR #436)
 *
 *   * every member ticked is a **merge** of this situation into the picked one — the server
 *     refuses a move that empties its source;
 *   * some members ticked are one `/move`, or a `/split` when they go to a situation of their own;
 *   * nothing ticked is a merge. The picked one joins this one, unless this is New and the picked
 *     one is Open: confirmed work never disappears into a grouping nobody confirmed.
 *
 * `confidence` travels with each, and is never applied here: the server decides what a gesture
 * teaches (`engine/model/confidence.py`).
 */
import { html, Component } from "../../../core/dom.js";
import { failureText } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { plural } from "../../../core/format.js";
import { navigate } from "../../../core/router.js";
import { MergeBox } from "./mergebox.js";

const DONE = { merge: "Merged.", split: "Split into a new situation." };

export class Restructure extends Component {
  constructor(props) {
    super(props);
    this.state = { asking: null, busy: false, error: null, done: null };
  }

  ask(asking) { this.setState({ asking, error: null, done: null }); }

  /** Does this situation join `target`, rather than the other way round? */
  joins(target) { return this.props.status !== "open" && target.status === "open"; }

  /** What `target` (null: a situation of their own) and `confidence` mean here, as one request. */
  request(target, confidence) {
    const { sid, marked, total } = this.props;
    const ids = [...marked];
    const moving = this.state.asking === "move";
    if (target === null) return { kind: "split", path: `/api/situations/${sid}/split`, body: { alarm_ids: ids, confidence } };
    if (moving && ids.length < total) {
      return { kind: "move", path: `/api/situations/${sid}/move`, body: { alarm_ids: ids, to_situation_id: target.id, confidence } };
    }
    return moving || this.joins(target)
      ? { kind: "merge", path: `/api/situations/${target.id}/merge`, body: { from_situation_id: sid, confidence }, open: target.id }
      : { kind: "merge", path: `/api/situations/${sid}/merge`, body: { from_situation_id: target.id, confidence } };
  }

  async go(target, confidence) {
    if (this.state.busy) return;
    const { kind, path, body, open } = this.request(target, confidence);
    this.setState({ busy: true, error: null });
    try {
      const out = await this.props.post(path, body);
      const done = DONE[kind] || `${plural(out?.moved ?? this.props.marked.size, "alarm")} moved.`;
      this.setState({ busy: false, asking: null, done });
      this.props.onDone();
      if (open) navigate(`situations/${open}`);
    } catch (error) {
      this.setState({ busy: false, error: `Not applied: ${failureText(error)}` });
    }
  }

  render({ sid, marked, total }, { asking, busy, error, done }) {
    const n = marked.size;
    const whole = n > 0 && n >= total;
    return html`<span class="restructure">
      <button type="button" class="tap" aria-haspopup="dialog" onClick=${() => this.ask(n > 0 ? "move" : "merge")}>
        <${Icon} name="link" />${" "}${n > 0 && !whole ? `Move ${n} selected…` : "Merge…"}</button>
      ${done ? html`<span class="ok-note" role="status">${done}</span>` : null}
      ${asking ? html`<${MergeBox} sid=${sid} count=${total} moving=${asking === "move" ? n : 0} whole=${whole}
        joins=${(t) => this.joins(t)} busy=${busy} error=${error}
        onClose=${() => this.setState({ asking: null })} onGo=${(t, c) => this.go(t, c)} />` : null}
    </span>`;
  }
}
