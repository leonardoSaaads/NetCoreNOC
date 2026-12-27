/* The feedback-corpus retention tiers — **the one control in this product that really destroys.**
 *
 * Every other configuration here is reversible: `scorer_config` is append-only and rollback is a
 * pointer move, governance policies are versioned. **Lowering the audit tier deletes rows and there
 * is no rollback for a DELETE** — moving it from twelve months to three destroys nine months of
 * human labels, the most expensive and least reconstructible asset in the system.
 *
 * Drawn as the rest of System since ADR #526: what the corpus holds now as a few tiles, the three
 * tiers as rows (one line each: what the tier is, and whether lowering it deletes), a line showing
 * the three on one time axis — so `sink < training ≤ audit` is seen, not read — and the apply in a
 * danger zone. Its preview is a **real count from the appliance**: `POST /api/dataset/retention`
 * previews unless `preview=false` is sent, and both the preview and the change are audited.
 */

import { html, Component } from "../../../core/dom.js";
import { post } from "../../../core/api.js";
import { corpusFact, count } from "../../../core/format.js";
import { Destructive } from "../../../widgets/destructive.js";
import { reportDirty, SetCard, SetRow, UnitInput } from "./setrows.js";

const TIERS = ["sink_days", "sink_rows", "training_days", "audit_days"];
/** The figures worth a tile; the rest are a breakdown nobody reads first. */
const TILES = ["dataset_pair.sink", "dataset_observation.sink", "feedback_member", "sink_window_days"];

export class DatasetRetention extends Component {
  constructor(props) {
    super(props);
    this.state = Object.fromEntries(TIERS.map((k) => [k, String(props.data[k])]));
  }

  componentDidUpdate() {
    reportDirty(this, TIERS.some((k) => String(this.state[k]) !== String(this.props.data[k])));
  }

  componentWillUnmount() { reportDirty(this, false); }

  body(preview) {
    return { ...Object.fromEntries(TIERS.map((k) => [k, Number(this.state[k])])), preview };
  }

  render({ data, onSaved }) {
    const stats = data.stats || {};
    const swept = Object.entries(data.audit_swept || {}).filter(([, v]) => v);
    const sink = Number(this.state.sink_days);
    const training = Number(this.state.training_days);
    const audit = Number(this.state.audit_days);
    const ordered = sink < training && training <= audit;
    const dirty = TIERS.some((k) => String(this.state[k]) !== String(data[k]));
    const day = (k, label) => html`<${UnitInput} id=${`ret-${k}`} value=${this.state[k]} unit="days" min="1"
      label=${label} onInput=${(v) => this.setState({ [k]: v })} />`;
    return html`<div class="set-stack">
      <div class="set-tiles">
        ${TILES.filter((k) => k in stats).map((k) => {
          const fact = corpusFact(k, stats[k]);
          return html`<div class="set-tile" key=${k} title=${fact.title}>
            <b>${fact.text}</b><span>${fact.label}</span></div>`;
        })}
        <div class="set-tile"><b>${data.capture_enabled ? "On" : "Off"}</b><span>capture</span></div>
      </div>
      <p class="set-meta">Swept since the service started:${" "}
        ${swept.length ? swept.map(([k, v]) => `${count(v)} ${k}`).join(", ") : "nothing"}.</p>

      <div class="set-cols">
      <${SetCard} id="set-tiers" title="How long the corpus lives" tag="mechanism"
        note="Labels are the hardest data to replace: six months not kept cannot be rebuilt.">
        <${SetRow} label="Sink" htmlFor="ret-sink_days" help="Unlabelled pairs waiting to be judged — by age and by count.">
          <span class="set-pair">${day("sink_days", "Sink tier in days")}
            <${UnitInput} id="ret-sink_rows" value=${this.state.sink_rows} unit="rows" min="1"
              label="Sink tier in rows" onInput=${(v) => this.setState({ sink_rows: v })} /></span>
        <//>
        <${SetRow} label="Training" htmlFor="ret-training_days"
          help="What a model may learn from. Lowering it narrows; it deletes nothing.">
          ${day("training_days", "Training tier in days")}
        <//>
        <${SetRow} label="Audit" htmlFor="ret-audit_days"
          help="The outer edge of the data's life: anything older is deleted."
          aside=${html`<span class="set-tag set-tag-danger">Deletes</span>`}>
          ${day("audit_days", "Audit tier in days")}
        <//>
        <${TierLine} sink=${sink} training=${training} audit=${audit} ordered=${ordered} />
      <//>

      <${SetCard} id="set-danger" title="Danger zone" tone="danger"
        note=${dirty ? "Preview the count first: nothing is deleted until you confirm."
          : "Change a tier above, then preview what it would delete."}>
        <${Destructive}
          title="Apply these tiers"
          hint="The preview is a real count from the appliance, and it is audited too."
          previewLabel="Preview what this would delete"
          confirmLabel="Apply and delete"
          consequence=${"Rows older than the audit tier are deleted in the same audited " +
                        "transaction as the change. A deleted label cannot be recovered."}
          preview=${async () => post("/api/dataset/retention", this.body(true))}
          renderPreview=${(result) => html`<div class="set-preview">
            <p><b>Would delete</b></p>
            <ul>${Object.entries(result.would_delete || {}).map(([k, v]) => html`
              <li key=${k}><b>${count(v)}</b> ${k.replaceAll("_", " ")}</li>`)}</ul>
            <p class="muted">Lowering the training tier would leave ${count(result.training_deletes)} rows
              out of training — it selects, it does not delete.</p>
          </div>`}
          apply=${async () => post("/api/dataset/retention", this.body(false))}
          renderResult=${(result) => html`<span>${"Deleted "}
            ${Object.entries(result.deleted || {}).map(([k, v]) => `${count(v)} ${k}`).join(", ") || "nothing"}.</span>`}
          onDone=${onSaved} />
      <//>
      </div>
    </div>`;
  }
}

/** The three tiers on one time axis: where each ends, and whether their order holds. */
function TierLine({ sink, training, audit, ordered }) {
  const span = Math.max(audit, training, sink, 1);
  const at = (days) => `${Math.min(100, Math.max(0, (days / span) * 100)).toFixed(1)}%`;
  return html`<div class="set-tierline">
    <div class="set-tierbar" role="img"
      aria-label=${`Sink ${sink} days, training ${training} days, audit ${audit} days`}>
      <span class="set-tier set-tier-audit" style=${`width: ${at(audit)}`}></span>
      <span class="set-tier set-tier-training" style=${`width: ${at(training)}`}></span>
      <span class="set-tier set-tier-sink" style=${`width: ${at(sink)}`}></span>
    </div>
    <div class="set-tierkeys">
      <span><i class="set-tier-sink"></i>Sink ${sink} d</span>
      <span><i class="set-tier-training"></i>Training ${training} d</span>
      <span><i class="set-tier-audit"></i>Audit ${audit} d</span>
      ${ordered ? html`<span class="set-ok">${"sink < training ≤ audit"}</span>`
        : html`<span class="err" role="alert">Sink must be shorter than training, and training no
            longer than audit.</span>`}
    </div>
  </div>`;
}
