/* Settings → System: the appliance itself, one question per section (ADR #516, redrawn by #526).
 *
 * Five sections, chosen on the left and kept in the address (`?tab=system&section=`):
 *
 *   * **General** — what an admin sets and what it costs: the trap sources, how long history is
 *     kept, the classification time. Each value says where it comes from (a badge: the environment's
 *     default, or saved here), and the three-column table (draft §7.1) is one click away;
 *   * **Data retention** — how long the labelled corpus lives: the one control that destroys, with
 *     its preview (`retention.js`);
 *   * **Guarantees** — what is enforced and cannot be loosened: facts, never disabled inputs
 *     (draft §6.1, `facts.js`);
 *   * **Restart** — what is read at start-up, so a change there needs one (draft §7.3).
 *   * **Availability** — where it runs, drawn, the checks with the button that puts each right,
 *     backups and drills (ADR #540, #556, `availability.js`). It and Environment take the whole
 *     width (ADR #556); the forms keep a readable line.
 *
 * As Paperclip's settings do: rows of *name and one line of cost* beside *the control*, in cards
 * tagged with what you may do with them, and one save bar that appears only while something
 * differs. A lowering that deletes is not saved by that bar: it opens the preview first.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { post, readAll, failureText } from "../../../core/api.js";
import { Loading, Failed, Partial, DataTable } from "../../../widgets/widgets.js";
import { can } from "../../../core/session.js";
import { Destructive } from "../../../widgets/destructive.js";
import { Icon } from "../../../widgets/icons.js";
import { DatasetRetention } from "./retention.js";
import { Guarantees, RestartRequired } from "./facts.js";
import { AvailabilitySettings } from "./availability.js";
import { LeaveGuard, reportDirty, SaveBar, SetCard, SetHead, SetRow, Source, UnitInput, Value }
  from "./setrows.js";

const SECTIONS = [
  ["general", "General", "settings", "Applies at once — no restart. Every change is audited."],
  ["retention", "Data retention", "corpus", "How long the labelled corpus is kept."],
  ["guarantees", "Guarantees", "shield", "What is enforced, and cannot be loosened."],
  ["restart", "Environment", "bolt", "Every variable and where it came from, and the container's limits (ADR #541)."],
  ["availability", "Availability", "pulse", "Where it runs, and what to fix so it can be recovered."],
];

/** ADR #556: the sections that are pictures and tables take the whole width; forms keep a
 * line length a reader can follow. */
const WIDE = new Set(["availability", "restart"]);

export class SystemSettings extends Component {
  constructor(props) {
    super(props);
    this.state = { status: "loading", results: null, error: null, section: null, held: null };
    this.reload = this.reload.bind(this);
    // A section with unsaved changes is not left by a click, nor by closing the tab, unnoticed.
    this.dirty = false;
    this.onDirty = (dirty) => { this.dirty = dirty; if (!dirty && this.state.held) this.setState({ held: null }); };
    this.warn = (e) => { if (this.dirty) { e.preventDefault(); e.returnValue = ""; } };
  }

  componentDidMount() { this.reload(); window.addEventListener("beforeunload", this.warn); }

  componentWillUnmount() { window.removeEventListener("beforeunload", this.warn); }

  async reload() {
    try {
      const results = await readAll({
        config: "/api/config",
        retention: "/api/dataset/retention",
        scorer: "/api/scorer",
      });
      if (!results.config.ok) {
        this.setState({ status: "error", error: results.config.error });
        return;
      }
      this.setState({ status: "ready", results });
    } catch (error) {
      this.setState({ status: "error", error });
    }
  }

  open(key, force = false) {
    if (this.dirty && !force) { this.setState({ held: key }); return; }
    this.dirty = false;
    this.setState({ held: null });
    if (this.props.navigate) this.props.navigate(`#/settings?tab=system&section=${key}`);
    else this.setState({ section: key });
  }

  render({ query }, { status, results, error, section, held }) {
    if (status === "loading") return html`<${Loading} label="Reading configuration" />`;
    if (status === "error") {
      return html`<${Failed} error=${error} retry=${this.reload} what="the configuration" />`;
    }
    const config = results.config.value;
    const scorer = results.scorer.ok ? results.scorer.value : null;
    const shown = SECTIONS.filter(([key]) => key !== "retention" || (results.retention.ok && can("config.write")));
    const asked = (query && query.get("section")) || section || "general";
    const current = shown.find(([key]) => key === asked) || shown[0];
    const [key, label, icon, note] = current;
    return html`<div class="sys">
      <nav class="sys-nav" aria-label="System sections">${shown.map(([k, l, i]) => html`<button
          type="button" key=${k} class=${cx("sys-nav-item", key === k && "on")}
          aria-current=${key === k ? "page" : null} onClick=${() => this.open(k)}>
          <${Icon} name=${i} /><span>${l}</span></button>`)}
      </nav>
      <div class=${cx("sys-body", WIDE.has(key) && "sys-body-wide")}>
        <${SetHead} icon=${icon} title=${label} note=${note} />
        ${held && held !== key ? html`<${LeaveGuard} from=${label}
            to=${(shown.find(([k]) => k === held) || [held, held])[1]}
            onStay=${() => this.setState({ held: null })} onLeave=${() => this.open(held, true)} />` : null}
        <${Partial} results=${results} />
        ${key === "general" ? html`<${General} config=${config} onDirty=${this.onDirty}
            writable=${can("config.write")} onSaved=${this.reload} />`
          : key === "retention" ? html`<${DatasetRetention} data=${results.retention.value}
              onDirty=${this.onDirty} onSaved=${this.reload} />`
            : key === "guarantees" ? html`<${Guarantees} scorer=${scorer} />`
              : key === "availability" ? html`<${AvailabilitySettings} onDirty=${this.onDirty} />`
                : html`<${RestartRequired} config=${config} />`}
      </div>
    </div>`;
  }
}

/** The values as `/api/config` gives them, as the form holds them (strings, as inputs do). */
function initial(config) {
  const kpi = config.kpi || {};
  return {
    allowlist: config.allowlist ?? "",
    retention_days: String(config.retention_days ?? 0),
    kpi_target_s: String(kpi.target_s ?? 60),
    kpi_limit_s: String(kpi.limit_s ?? 120),
  };
}

const ranges = (text) => String(text || "").split(",").map((r) => r.trim()).filter(Boolean);

/** General: the live-reloadable values. `config.read` without `config.write` is a real state
 *  (F9): it gets every value as a fact and the precedence table, and no control. */
class General extends Component {
  constructor(props) {
    super(props);
    this.state = { values: initial(props.config), busy: false, outcome: null, confirming: false };
  }

  componentDidUpdate() {
    const before = initial(this.props.config);
    reportDirty(this, Object.keys(before).some((k) => String(this.state.values[k]) !== String(before[k])));
  }

  componentWillUnmount() { reportDirty(this, false); }  // gone by Back or a link: nothing to hold

  set(patch) {
    this.setState({ values: { ...this.state.values, ...patch }, outcome: null, confirming: false });
  }

  async save() {
    const { values } = this.state;
    this.setState({ busy: true, outcome: null });
    const body = {
      allowlist: ranges(values.allowlist).join(","),
      retention_days: Number(values.retention_days),
      ...(this.props.config.kpi ? {
        kpi_target_s: Number(values.kpi_target_s),
        kpi_limit_s: Number(values.kpi_limit_s),
      } : {}),
    };
    try {
      await post("/api/config", body);
      const saved = { allowlist: body.allowlist, retention_days: String(body.retention_days),
        kpi_target_s: String(body.kpi_target_s ?? values.kpi_target_s),
        kpi_limit_s: String(body.kpi_limit_s ?? values.kpi_limit_s) };
      this.setState({ busy: false, confirming: false, values: saved,
        outcome: { ok: true, text: "Saved — in effect now, and audited." } });
      this.props.onSaved();
    } catch (err) {
      this.setState({ busy: false, outcome: { ok: false, text: failureText(err) } });
    }
  }

  render({ config, writable }, { values, busy, outcome, confirming }) {
    const before = initial(config);
    const precedence = config.precedence || {};
    const kpiEnv = (precedence.kpi || {});
    const kpiEntry = (k) => ({ env: kpiEnv.env ? kpiEnv.env[k] : null,
      override: kpiEnv.override ? kpiEnv.override[k] : null });
    const dirty = Object.keys(before).some((k) => String(values[k]) !== String(before[k]));
    const lowering = Number(values.retention_days) < Number(config.retention_days);
    const narrowing = !ranges(before.allowlist).length && ranges(values.allowlist).length > 0;
    const field = (id, k, unit, extra = {}) => writable
      ? html`<${UnitInput} id=${id} value=${values[k]} unit=${unit} ...${extra}
          onInput=${(v) => this.set({ [k]: v })} />`
      : html`<${Value}>${before[k]} ${unit}<//>`;
    return html`<div class="set-stack">
      ${writable ? null : html`<p class="set-note" role="note"><${Icon} name="eye" /> You can read these
        settings, not change them: your account holds${" "}<code>config.read</code> without${" "}<code>config.write</code>.</p>`}

      <${SetCard} id="set-intake" title="Trap intake" tag="mechanism">
        <${SetRow} label="Accepted sources" htmlFor=${writable ? "cfgAllow" : null}
          help="The networks allowed to send traps, as CIDR ranges. Empty accepts every source."
          aside=${html`<${Source} entry=${precedence.allowlist} format=${(v) => v || "every source"} />`}>
          ${writable ? html`<input id="cfgAllow" class="mono set-wide" value=${values.allowlist}
              placeholder="Every source — e.g. 10.0.0.0/8, 192.168.1.0/24" autocomplete="off" spellcheck=${false}
              onInput=${(e) => this.set({ allowlist: e.currentTarget.value })} />`
            : html`<${Value}>${before.allowlist || "Every source"}<//>`}
          ${ranges(values.allowlist).length ? html`<ul class="set-chips" aria-label="Ranges">
              ${ranges(values.allowlist).map((r) => html`<li key=${r} class="mono">${r}</li>`)}</ul>` : null}
          ${narrowing ? html`<p class="set-warn" role="note"><${Icon} name="warn" /> Traps from outside these
            ranges are refused at the socket — not quarantined.</p>` : null}
        <//>
      <//>

      <${SetCard} id="set-history" title="History" tag="mechanism">
        <${SetRow} label="Keep history for" htmlFor=${writable ? "cfgRet" : null}
          help="Cleared alarms and closed situations. The background sweep applies it."
          aside=${html`<${Source} entry=${precedence.retention_days} format=${(v) => `${v} days`} />`}>
          ${field("cfgRet", "retention_days", "days", { min: "0.1", step: "0.1", label: "Days of history" })}
          <p class="consequence set-warn" role="note"><${Icon} name="warn" /> Lowering it deletes the older
            history. This cannot be undone.</p>
        <//>
      <//>

      ${config.kpi ? html`<${SetCard} id="set-kpi" title="Classification time" tag="mechanism"
          note="Measured per trap, from its arrival. It never discards: a late trap is still classified.">
        <${SetRow} label="Target" htmlFor=${writable ? "cfgKpiTarget" : null}
          help="Past it, a trap counts as late on the Overview."
          aside=${html`<${Source} entry=${kpiEntry("target_s")} format=${(v) => `${v} s`} />`}>
          ${field("cfgKpiTarget", "kpi_target_s", "seconds", { min: "1", max: "86400", label: "Target in seconds" })}
        <//>
        <${SetRow} label="Limit" htmlFor=${writable ? "cfgKpiLimit" : null}
          help="Past it, a breach raises a warning. At or above the target."
          aside=${html`<${Source} entry=${kpiEntry("limit_s")} format=${(v) => `${v} s`} />`}>
          ${field("cfgKpiLimit", "kpi_limit_s", "seconds", { min: "1", max: "86400", label: "Limit in seconds" })}
        <//>
      <//>` : null}

      <details class="set-more">
        <summary><${Icon} name="info" /> Where each value comes from</summary>
        <${PrecedenceTable} rows=${[
          ["NETCORENOC_ALLOWLIST", precedence.allowlist, config.allowlist, "empty = accept every source"],
          ["NETCORENOC_RETENTION_DAYS", precedence.retention_days, config.retention_days, "days"],
          ...(config.kpi ? [
            ["NETCORENOC_KPI_TARGET_S", kpiEntry("target_s"), config.kpi.target_s, "seconds"],
            ["NETCORENOC_KPI_LIMIT_S", kpiEntry("limit_s"), config.kpi.limit_s, "seconds"],
          ] : []),
        ]} />
      </details>

      ${confirming ? html`<${Destructive}
        title="Lower how long history is kept"
        hint=${`From ${config.retention_days} to ${values.retention_days} days.`}
        previewLabel="Show me what this destroys"
        confirmLabel=${`Lower to ${values.retention_days} days`}
        consequence=${"Cleared and closed history older than the new bound is deleted by the " +
                      "background sweep, and cannot be reconstructed."}
        preview=${async () => ({
          measured: false,
          message: "This bound has no preview: the appliance does not count the rows without " +
                   "applying it. The corpus tiers under Data retention do preview.",
        })}
        apply=${async () => this.save()}
        onDone=${this.props.onSaved} />` : null}

      ${writable ? html`<${SaveBar} dirty=${dirty} busy=${busy} outcome=${outcome}
        danger=${lowering} saveLabel=${lowering ? "Review the deletion…" : "Save changes"}
        onDiscard=${() => this.setState({ values: before, outcome: null, confirming: false })}
        onSave=${() => (lowering ? this.setState({ confirming: true }) : this.save())} />` : null}
    </div>`;
  }
}

/** The three columns. One component, so no screen can render two of them and call it precedence. */
function PrecedenceTable({ rows }) {
  const columns = [
    { key: "setting", label: "setting" },
    { key: "env", label: "environment default", title: "what the process started with" },
    { key: "db", label: "database override", title: "what an admin saved from this console" },
    { key: "effective", label: "effective", title: "what the appliance is actually using" },
  ];
  return html`<${DataTable}
    caption="The environment sets the default; a value saved here wins."
    columns=${columns}
    rows=${rows.map(([env, override, effective, note]) => ({
      key: env,
      cells: {
        setting: html`<code class="mono">${env}</code>`,
        env: override && override.env != null && override.env !== ""
          ? html`<code class="mono">${override.env}</code>`
          : html`<span class="muted">(unset${note ? ` — ${note}` : ""})</span>`,
        db: override && override.override != null && override.override !== ""
          ? html`<code class="mono">${override.override}</code>`
          : html`<span class="muted">(none)</span>`,
        // An empty effective value must SAY it is empty: a blank cell is the ambiguity the table
        // exists to remove ("no value" or "the console failed to render one").
        effective: effective === "" || effective == null
          ? html`<span class="muted">(empty — every source accepted)</span>`
          : html`<b class="mono">${String(effective)}</b>`,
      },
    }))} />`;
}

export { PrecedenceTable };
