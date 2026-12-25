/* Judge — **which model decides links, how each one learns, and how they compare** (v0.27.0).
 *
 * ## Five tabs (ADR #485)
 *
 * Overview (who decides, the league table) · Charts (every model on shared axes, or one model's
 * ten) · Site labels (this site's paired comparisons and site training) · Live (the running scorer
 * and the shadow) · Record (the legacy challenger path). The tab is in the address (`?tab=`);
 * `?model=` opens Charts on that model.
 *
 * ## The league first (ADRs #423, #427)
 *
 * The screen leads with the league: who decides and why, the two loops in plain words, the table
 * in the judge's order, and the ten charts per model — or every model on shared axes. Then this
 * site's labels (the paired comparisons, the answers to proposals), the in-product site training,
 * and the live monitor. Each block names its dataset in every caption and nothing shares an axis
 * across them. The v0.11.0–v0.14.0 promotion record is folded at the bottom: it is the audit trail
 * of the legacy challenger path, and it stopped being the screen in v0.26.0.
 *
 * `GET /api/promotion` and `POST /api/promotion` had no UI surface in v0.12.0 (draft §4). The
 * read was deferred in v0.11.0 for a stated reason (#163): the v0.7.5 defect was a click gesture
 * in a UI no test executed, and a promotion screen where a mis-click swaps the correlator is that
 * failure mode with a strictly larger consequence. **The prerequisite is now met** — this UI is
 * executed, and the propose control goes through the same destructive-preview machinery as every
 * other consequential action.
 *
 ## A refusal is an explanation, not an error state (draft §5.3)
 *
 * The route returns the verdict, the triggers, the refusal reason and what was unavailable. All
 * of it is displayed. A gate that refuses and cannot say why is indistinguishable from a gate
 * that is broken, and this project's whole claim is that its refusals are legible.
 *
 * ## The seal is displayed and never actionable (draft §6, third class)
 *
 * `seal_query_count` is a fact about what has been read from the sealed holdout. There is no
 * control to change it, and an admin who sees "0 queries" with no control learns something true:
 * it is a guarantee rather than a preference.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { post, readAll } from "../../../core/api.js";
import { withBroker } from "../../../core/brokers.js";
import { Loader, DataTable, SectionHeading, Stat, TimeCell, cell } from "../../../widgets/widgets.js";
import { Icon } from "../../../widgets/icons.js";
import { InfoTip } from "../../../widgets/info.js";
import { count, plural } from "../../../core/format.js";
import { can } from "../../../core/session.js";
import { Destructive } from "../../../widgets/destructive.js";
import { Decision } from "../situations/verdict.js";
import { Evidence } from "./evidence.js";
import { CorrelationHealth } from "../overview/correlation.js";
import { LeagueBoard } from "./league.js";
import { SiteJudge } from "./sitejudge.js";

export class Promotion extends Loader {
  constructor(props) {
    super(props);
    this.what = "the promotion record";
    this.loadingLabel = "Reading the promotion record";
  }

  async load() {
    const got = await readAll({
      promotion: "/api/promotion",
      judge: withBroker("/api/judge", this.props.brokerId),
    });
    if (!got.promotion.ok) throw got.promotion.error;
    return { ...got.promotion.value, judge: got.judge.ok ? got.judge.value : null };
  }

  tab() {
    const q = this.props.query;
    const asked = q && q.get("tab");
    if (TABS.some(([key]) => key === asked)) return asked;
    return q && q.get("model") ? "charts" : "overview";
  }

  go(tab) {
    const base = this.props.base || "#/promotion";
    if (this.props.navigate) this.props.navigate(`${base}${base.includes("?") ? "&" : "?"}tab=${tab}`);
  }

  view(data) {
    const judge = data.judge;
    const tab = this.tab();
    return html`<div class="promotionview judgeview">
      <div class="access-tabs" role="tablist" aria-label="Judge and promotion">
        ${TABS.map(([key, label, icon]) => html`<button type="button" key=${key} role="tab"
          aria-selected=${tab === key} class=${cx("access-tab", tab === key && "on")}
          onClick=${() => this.go(key)}><${Icon} name=${icon} /> ${label}</button>`)}
      </div>
      ${tab === "record" ? this.record(data) : !judge
        ? html`<p class="hint">The judge's measurements could not be read.</p>`
        : tab === "site" ? html`<div class="league">
            <${LeagueBoard} judge=${judge} section="site" />
            <${SiteJudge} site=${judge.site} canSearch=${(judge.models || []).some((m) => m.kind === "gam")} /></div>`
        : tab === "live" ? html`<div class="league">
            <section class="judge-block">
              <header class="judge-head"><h3>Live</h3>
                <span class="dataset-chip dataset-live">live traffic</span></header>
              <${CorrelationHealth} open=${true} />
            </section>
            <${LeagueBoard} judge=${judge} section="live" /></div>`
        : html`<${LeagueBoard} judge=${judge} section=${tab}
            initial=${this.props.query ? this.props.query.get("model") : null} />`}
    </div>`;
  }

  /** The v0.11–v0.14 challenger path's record: the seal, every decision, the model versions. */
  record(data) {
    const promotions = data.promotions || [];
    const versions = data.model_versions || [];
    return html`<div class="league">
      <section class="judge-block">
        <header class="judge-head"><h3>The sealed holdout</h3>
          <${InfoTip} label="About the seal">Displayed, never actionable: the query count is a
            property of what has been read, not a setting. Every decision below records the plan
            hash it was taken against: <code class="mono">${data.plan_sha256}</code><//></header>
        <div class="stat-row">
          <${Stat} label="seal query count" value=${data.seal_query_count}
                   tone=${data.seal_query_count === 0 ? "quiet" : "warn"}
                   note=${data.seal_query_count === 0 ? "never read" : "every read is counted"} />
          <${Stat} label="active model version" value=${data.active_model_version_id ?? "—"} />
          <${Stat} label="active scorer configuration" value=${data.active_config_id ?? "—"} />
        </div>
      </section>
      <section class="judge-block">
        <header class="judge-head"><h3>Decisions</h3>
          <${InfoTip} label="About decisions">Refusals are included: a refusal writes a row exactly
            as an application does.<//></header>
        ${promotions.length
          ? html`<${DataTable} columns=${DECISION_COLUMNS} rows=${promotions.map(toDecision)} />
              <${Decision} row=${promotions[0]} />`
          : html`<p class="muted">No promotion has been proposed. Nothing is promoted automatically.</p>`}
      </section>
      <section class="judge-block">
        <header class="judge-head"><h3>Model versions</h3></header>
        ${versions.length
          ? html`<${DataTable} columns=${VERSION_COLUMNS} rows=${versions.map(toVersion)} />`
          : html`<p class="muted">No model versions have been registered.</p>`}
      </section>
      <${Evidence} data=${data} />
      ${can("promotion.write") && versions.length ? html`<${Propose} versions=${versions} onDone=${this.reload} />` : null}
    </div>`;
  }
}

/** ADR #485: the screen in five tabs instead of one long scroll. */
const TABS = [
  ["overview", "Overview", "promotion"],
  ["charts", "Charts", "chart"],
  ["site", "Site labels", "labelling"],
  ["live", "Live", "pulse"],
  ["record", "Record", "audit"],
];

const DECISION_COLUMNS = [
  { key: "when", label: "decided" },
  { key: "verdict", label: "verdict" },
  { key: "outcome", label: "outcome" },
  { key: "reason", label: "reason" },
  { key: "triggers", label: "triggers" },
  { key: "queries", label: "seal queries", numeric: true },
  { key: "by", label: "by" },
];

function toDecision(row) {
  let triggers = [];
  try { triggers = JSON.parse(row.triggers || "[]"); } catch { triggers = []; }
  return {
    key: row.id,
    tone: row.outcome === "refused" ? "quiet" : null,
    cells: {
      when: cell(html`<${TimeCell} ts=${row.decided_at} />`),
      verdict: html`<b class="mono">${row.verdict}</b>`,
      outcome: html`<span class=${`outcome outcome-${row.outcome === "applied" ? "ok" : "denied"}`}>
        ${row.outcome}</span>`,
      // The whole point of this screen: a refusal that cannot say why is indistinguishable from
      // a broken gate.
      // **The headline only.** The reason is several paragraphs with a bulleted trigger list, and
      // a table cell collapses every newline in it into one run of prose that nobody reads. The
      // expanded decision below carries the whole text in a `<pre>`, where its shape survives.
      reason: row.refusal_reason
        ? html`<span class="refusal-reason">${String(row.refusal_reason).split("\n")[0]}</span>`
        : html`<span class="muted">—</span>`,
      triggers: (Array.isArray(triggers) ? triggers : []).length
        ? html`<span class="mono">${(Array.isArray(triggers) ? triggers : []).map(String).join(", ")}</span>`
        : html`<span class="muted">none</span>`,
      queries: count(row.query_count),
      by: row.approved_by || "—",
    },
  };
}

const VERSION_COLUMNS = [
  { key: "id", label: "#", numeric: true },
  { key: "kind", label: "kind" },
  { key: "hash", label: "params hash" },
  { key: "run", label: "challenger run" },
];

function toVersion(row) {
  return {
    key: row.id,
    cells: {
      id: count(row.id),
      kind: row.kind,
      hash: html`<code class="mono">${row.params_hash}</code>`,
      run: row.challenger_run_id == null
        ? html`<span class="muted">none — can be registered, never applied</span>`
        : count(row.challenger_run_id),
    },
  };
}

/**
 * Choose a candidate, then propose it.
 *
 * v0.13.0 proposed `versions[0]` with no selector, which was defensible when the inventory held one
 * logistic artefact and is not now: v0.14.0 registers five kinds, and a screen that silently picks
 * the newest is a screen where the consequential action depends on a sort order the operator cannot
 * see. The selection is a plain `<select>` and the confirmation names the version it will propose.
 *
 * A version with no challenger run behind it stays selectable **on purpose**. It cannot be applied
 * — the server refuses it with a reason — and letting an admin propose one and read that reason is
 * how the rule becomes visible. Hiding it would leave the operator to infer a rule nobody stated.
 */
class Propose extends Component {
  constructor(props) {
    super(props);
    this.state = { chosen: props.versions[0].id };
  }

  render({ versions, onDone }, { chosen }) {
    const candidate = versions.find((one) => one.id === Number(chosen)) || versions[0];
    return html`<section class="panel-block param-structural">
      <${SectionHeading} title="Propose"
        hint=${"The body names a candidate and nothing else. Which one it names is your choice; " +
               "what happens next is not."} />
      <div class="grid-form">
        <div>
          <label for="promote-candidate">Model version</label>
          <select id="promote-candidate" value=${String(chosen)}
                  onChange=${(e) => this.setState({ chosen: Number(e.target.value) })}>
            ${versions.map((one) => html`<option key=${one.id} value=${String(one.id)}>
              #${one.id} — ${one.kind}${one.challenger_run_id == null ? " (no challenger run)" : ""}
            </option>`)}
          </select>
        </div>
      </div>
      ${candidate.challenger_run_id == null
        ? html`<p class="warnbox">This artefact has <b>no challenger run behind it</b>. It can be
            proposed and the decision will be recorded, but it cannot be applied — the server
            refuses it with that reason, whatever the verdict.</p>`
        : null}
      <${ProposeControl} candidate=${candidate} onDone=${onDone} />
    </section>`;
  }
}

function ProposeControl({ candidate, onDone }) {
  return html`<${Destructive}
    title="Propose a promotion"
    hint="The body names a candidate and nothing else. The server re-derives the floors, the power
          condition, the seal, the verdict and the metrics; the request model has no field for any
          of them."
    previewLabel="Propose model version…"
    confirmLabel=${`Propose model version #${candidate.id}`}
    consequence=${`If the gate accepts, the correlator's active model version changes and every ` +
                  `grouping decision from the next reload onwards is taken by the new artefact. ` +
                  `If it refuses, a row is written recording the refusal and its reason, and ` +
                  `nothing changes. Either way the decision is permanent in the record.`}
    preview=${async () => ({
      measured: false,
      message: "There is no dry run for a promotion: the gate's verdict IS the evaluation, and " +
               "computing it without recording it would create a decision nobody can audit. " +
               `Proposing model version #${candidate.id} records what the gate decided, ` +
               "applied or refused.",
    })}
    apply=${async () => post("/api/promotion", { model_version_id: candidate.id, note: "" })}
    renderResult=${(result) => html`<span>
      Verdict <b class="mono">${result.verdict}</b>, outcome <b>${result.status}</b>.${" "}
      ${result.reason ? `Reason: ${result.reason}` : ""}
      ${(result.unavailable || []).length
        ? html` ${plural(result.unavailable.length, "quantity", "quantities")} could not be
            computed and are recorded as absent rather than as zero.` : ""}
    </span>`}
    onDone=${onDone} />`;
}
