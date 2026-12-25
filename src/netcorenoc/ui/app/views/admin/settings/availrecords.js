/* Settings → System → Availability: backups, restore drills and key checks, and the thresholds that
 * call one overdue (ADR #540).
 *
 * A backup the appliance never hears of cannot clear its warning. The backup service records each
 * run with `netcorenoc availability record`; a person who rehearsed a restore on a fresh host, or
 * ran a backup by hand, records it here. Records are append-only: a wrong one is corrected by a
 * newer one, never edited. A threshold of 0 turns its check off, and the check then says so.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { post, failureText } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { absolute, relative, timeTitle } from "../../../core/format.js";
import { reportDirty, SaveBar, SetCard, SetRow, UnitInput, Value } from "./setrows.js";

/** kind → [words, the tool usually recorded]. */
export const KINDS = {
  backup: ["Logical backup", "pg_dump"],
  base_backup: ["Base backup (PITR)", "pg_basebackup"],
  restore_drill: ["Restore drill", "pg_restore"],
  key_check: ["Key file check", "secret.key"],
};

function size(bytes) {
  if (bytes == null) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let n = Number(bytes);
  let i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i += 1; }
  return `${n.toFixed(i ? 1 : 0)} ${units[i]}`;
}

function took(run) {
  const s = Number(run.finished_at) - Number(run.started_at);
  return s < 120 ? `${Math.round(s)} s` : s < 7200 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;
}

/** An epoch as a `datetime-local` value, in this browser's time zone. */
function localInput(epoch) {
  const d = new Date(epoch * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function blank() {
  return { kind: "restore_drill", tool: KINDS.restore_drill[1], started: localInput(Date.now() / 1000 - 3600),
    minutes: "60", ok: true, bytes: "", detail: "" };
}

export class BackupRecords extends Component {
  constructor(props) {
    super(props);
    this.state = { form: null, busy: false, outcome: null };
  }

  set(patch) { this.setState({ form: { ...this.state.form, ...patch }, outcome: null }); }

  async save() {
    const { form } = this.state;
    const started = new Date(form.started).getTime() / 1000;
    const body = { kind: form.kind, tool: form.tool.trim(), started_at: started,
      finished_at: started + Number(form.minutes) * 60, ok: form.ok, detail: form.detail.trim(),
      ...(form.bytes ? { bytes: Math.round(Number(form.bytes)) } : {}) };
    this.setState({ busy: true, outcome: null });
    try {
      const saved = await post("/api/availability/records", body);
      this.setState({ busy: false, form: null, outcome: { ok: true, text: `Recorded as #${saved.id}, and audited.` } });
      this.props.onSaved();
    } catch (err) {
      this.setState({ busy: false, outcome: { ok: false, text: failureText(err) } });
    }
  }

  render({ backups, writable }, { form, busy, outcome }) {
    const good = backups.last_good || {};
    const recent = backups.recent || [];
    return html`<${SetCard} id="avl-backups" title="Backups and restore drills"
        note="The newest good run of each kind decides whether one is overdue. Records cannot be edited or removed.">
      ${Object.entries(KINDS).map(([kind, [words]]) => html`<${SetRow} key=${kind} label=${words}>
        ${good[kind] ? html`<${Value}><span title=${timeTitle(good[kind].finished_at)}>${relative(good[kind].finished_at)}</span> · ${good[kind].tool} ·
            took ${took(good[kind])}${good[kind].bytes != null ? ` · ${size(good[kind].bytes)}` : ""}<//>`
          : html`<${Value} tone="warn">None recorded<//>`}
      <//>`)}
      ${recent.length ? html`<details class="set-more"><summary><${Icon} name="doc" /> The last ${recent.length} runs</summary>
        <table class="data avl-table"><thead><tr><th scope="col">Finished</th><th scope="col">Kind</th>
          <th scope="col">Tool</th><th scope="col" class="num">Took</th><th scope="col" class="num">Size</th>
          <th scope="col">Result</th><th scope="col">Recorded by</th></tr></thead>
        <tbody>${recent.map((r) => html`<tr key=${r.id} class=${cx(!r.ok && "avl-failed")}>
          <td title=${timeTitle(r.finished_at)}>${absolute(r.finished_at)}</td>
          <td>${(KINDS[r.kind] || [r.kind])[0]}</td><td class="mono">${r.tool}</td>
          <td class="num">${took(r)}</td><td class="num">${size(r.bytes)}</td>
          <td title=${r.detail || ""}>${r.ok ? "OK" : html`<b>Failed</b>`}${r.detail ? html` <small class="muted">${r.detail}</small>` : null}</td>
          <td>${r.recorded_by}</td></tr>`)}</tbody></table></details>` : null}
      ${writable && !form ? html`<div class="avl-actions">
          <button type="button" onClick=${() => this.setState({ form: blank(), outcome: null })}>
            <${Icon} name="edit" /> Record a run…</button>
          ${outcome ? html`<span class=${outcome.ok ? "ok-note" : "err"} role="status">${outcome.text}</span>` : null}
        </div>` : null}
      ${form ? this.form(form, busy, outcome) : null}
    <//>`;
  }

  form(form, busy, outcome) {
    const ready = form.tool.trim() && form.started && Number(form.minutes) >= 0;
    return html`<form class="avl-form" aria-label="Record a run"
        onSubmit=${(e) => { e.preventDefault(); if (ready) this.save(); }}>
      <label>Kind <select value=${form.kind}
          onChange=${(e) => this.set({ kind: e.currentTarget.value, tool: KINDS[e.currentTarget.value][1] })}>
        ${Object.entries(KINDS).map(([k, [w]]) => html`<option key=${k} value=${k}>${w}</option>`)}</select></label>
      <label>Tool <input class="mono" value=${form.tool} maxlength="40" required autocomplete="off" spellcheck=${false}
        onInput=${(e) => this.set({ tool: e.currentTarget.value })} /></label>
      <label>Started <input type="datetime-local" value=${form.started} required
        onInput=${(e) => this.set({ started: e.currentTarget.value })} /></label>
      <label>Took (minutes) <input type="number" min="0" step="1" value=${form.minutes} required
        onInput=${(e) => this.set({ minutes: e.currentTarget.value })} /></label>
      <label>Size (bytes, optional) <input type="number" min="0" step="1" value=${form.bytes}
        onInput=${(e) => this.set({ bytes: e.currentTarget.value })} /></label>
      <label class="avl-check-box"><input type="checkbox" checked=${form.ok}
        onChange=${(e) => this.set({ ok: e.currentTarget.checked })} /> It succeeded</label>
      <label class="avl-wide">What was done <input value=${form.detail} maxlength="2000"
        placeholder="e.g. restored last night's dump on a fresh VM; the console signed in; 3 h 10 min"
        onInput=${(e) => this.set({ detail: e.currentTarget.value })} /></label>
      <div class="avl-actions">
        <button type="button" disabled=${busy} onClick=${() => this.setState({ form: null, outcome: null })}>Cancel</button>
        <button type="submit" class="primary" disabled=${busy || !ready}>${busy ? "Recording…" : "Record"}</button>
        ${outcome && !outcome.ok ? html`<span class="err" role="alert">${outcome.text}</span>` : null}
      </div>
    </form>`;
  }
}

/** key → [label, unit, help]. */
const LIMITS = [
  ["disk_pct", "Data disk", "%", "Warn when the data filesystem is this full."],
  ["spool_pct", "Trap spool", "%", "Warn when the spool holds this share of its size limit."],
  ["backup_max_age_h", "Backup overdue after", "hours", "The newest good logical or base backup."],
  ["drill_max_age_d", "Restore drill overdue after", "days", "The plan rehearses a restore quarterly."],
  ["probe_max_age_s", "Outside monitor silent after", "seconds", "0 until an outside monitor is set up."],
];

const asText = (values) => Object.fromEntries(LIMITS.map(([k]) => [k, String(values[k] ?? 0)]));

export class Thresholds extends Component {
  constructor(props) {
    super(props);
    this.state = { values: asText(props.thresholds), busy: false, outcome: null };
  }

  changed() {
    const saved = asText(this.props.thresholds);
    return LIMITS.map(([k]) => k).filter((k) => Number(this.state.values[k]) !== Number(saved[k]));
  }

  componentDidUpdate() { reportDirty(this, this.changed().length > 0); }

  componentWillUnmount() { reportDirty(this, false); }

  async save() {
    const body = Object.fromEntries(this.changed().map((k) => [k, Number(this.state.values[k])]));
    this.setState({ busy: true, outcome: null });
    try {
      const saved = await post("/api/availability/thresholds", body);
      this.setState({ busy: false, values: asText(saved.thresholds),
        outcome: { ok: true, text: "Saved — applied at the next check, and audited." } });
      this.props.onSaved();
    } catch (err) {
      this.setState({ busy: false, outcome: { ok: false, text: failureText(err) } });
    }
  }

  render({ thresholds, defaults, bounds, writable }, { values, busy, outcome }) {
    return html`<${SetCard} id="avl-limits" title="Thresholds" tag="mechanism"
        note="0 turns a check off; it is then shown as not set up, never as healthy.">
      ${LIMITS.map(([key, label, unit, help]) => {
        const [low, high] = bounds[key] || [0, 0];
        return html`<${SetRow} key=${key} label=${label} htmlFor=${writable ? `avl-${key}` : null}
            help=${`${help} 0, or ${low}–${high} ${unit}. Default ${defaults[key] || "off"}.`}>
          ${writable ? html`<${UnitInput} id=${`avl-${key}`} value=${values[key]} unit=${unit} min="0" max=${high}
              label=${label} onInput=${(v) => this.setState({ values: { ...values, [key]: v }, outcome: null })} />`
            : html`<${Value}>${thresholds[key] ? `${thresholds[key]} ${unit}` : "off"}<//>`}
        <//>`;
      })}
      ${writable ? html`<${SaveBar} dirty=${this.changed().length > 0} busy=${busy} outcome=${outcome}
        onDiscard=${() => this.setState({ values: asText(thresholds), outcome: null })}
        onSave=${() => this.save()} />` : null}
    <//>`;
  }
}
