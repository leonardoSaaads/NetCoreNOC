/* Measuring, in the guided form (ADRs #594, #595): the numbers a step reads and the OTDR trace.
 *
 * A number is the words that come before it on the equipment's screen, a name, a unit and the
 * limits it should keep; the case then shows it against them, and the step's test is "every number
 * is within limits". A trace is one step to whoever writes the routine and three to the appliance:
 * start the scan, ask until it is ready, bring the file. The limits are always the customer's: this
 * module suggests none.
 */

import { html } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";

export const number = (over = {}) => ({ name: "", find: "", label: "", unit: "", min: "", max: "", ...over });

/** Cisco NCS 1010's words; another vendor's go in their place. */
export const OTDR = { scan: "otdr-start controller ots {port} rx", show: "show controllers ots {port} otdr-info rx",
  ready: "Data Ready", file: "SOR file", km: "" };

const limit = (v) => (String(v).trim() === "" ? undefined : Number(v));
const kept = (one) => Object.fromEntries(Object.entries(one).filter(([, v]) => v !== undefined && v !== ""));

/** A value's name, from the label a person gave it: `Pre-FEC BER` is `pre_fec_ber`. */
function named(row, used) {
  const plain = row.label.toLowerCase().normalize("NFD").replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 32);
  let name = row.name || (/^[a-z]/.test(plain) ? plain : `n_${plain}`);
  for (let i = 2; used.has(name); i += 1) name = `${plain || "n"}_${i}`;
  used.add(name);
  return name;
}

/** The step's `save`, from its rows; undefined when it reads no number. */
export function compileNumbers(rows, action, used) {
  const out = rows.map((r) => [named(r, used), kept({ [action === "snmp_get" ? "oid" : "number_after"]: r.find.trim(),
    label: r.label.trim(), unit: r.unit.trim(), min: limit(r.min), max: limit(r.max) })]);
  return out.length ? Object.fromEntries(out) : undefined;
}

/** The rows back from a step's `save`, or null when it keeps something this form does not draw. */
export function rowsOf(save) {
  const rows = [];
  for (const [name, how] of Object.entries(save || {})) {
    const find = how.number_after || how.oid;
    const drawn = Object.keys(how).every((k) => ["number_after", "oid", "label", "unit", "min", "max"].includes(k));
    if (!find || !how.label || !drawn || [how.min, how.max].some((v) => typeof v === "string")) return null;
    rows.push(number({ name, find, label: how.label, unit: how.unit || "", min: how.min ?? "", max: how.max ?? "" }));
  }
  return rows;
}

/** The three steps of a trace; `at` is the step's name and `failed` where a scan that fails goes. */
export function compileTrace(o, at, failed) {
  return {
    [`${at}_scan`]: { do: { ssh: { command: o.scan.trim() } }, next: [{ if: { ok: false }, go: failed }, { go: `${at}_wait` }] },
    [`${at}_wait`]: { do: { ssh: { command: o.show.trim() } }, until: { if: { contains: o.ready.trim() }, every_s: 10, for_s: 240 },
      save: { [`${at}_file`]: { after: o.file.trim() } }, next: [{ if: { value: `${at}_file`, is_set: true }, go: at }, { go: failed }] },
    [at]: { do: { fetch: { path: `{${at}_file}` } }, save: {
      [`${at}_end`]: kept({ field: "end_km", label: "Fibre ends at", unit: "km", min: limit(o.km) }),
      [`${at}_loss`]: { field: "loss_db", label: "Fibre loss", unit: "dB" } } },
  };
}

/** The same document, whatever order its keys were stored in. */
const same = (a, b) => (a && b && typeof a === "object" && typeof b === "object"
  ? Object.keys(a).length === Object.keys(b).length && Object.keys(a).every((k) => same(a[k], b[k])) : a === b);

/** The trace a step brings, read back from its three; null when they are not this form's. */
export function traceOf(steps, at) {
  const [scan, wait, bring] = [steps[`${at}_scan`], steps[`${at}_wait`], steps[at]];
  try {
    const o = { scan: scan.do.ssh.command, show: wait.do.ssh.command, ready: wait.until.if.contains, file: wait.save[`${at}_file`].after,
      km: bring.save[`${at}_end`].min ?? "" };
    const written = compileTrace(o, at, scan.next[0].go);
    return same({ ...written, [at]: { ...written[at], next: bring.next } }, { [`${at}_scan`]: scan, [`${at}_wait`]: wait, [at]: bring }) ? o : null;
  } catch { return null; }
}

/** What each column asks of its field. A limit is a number, `1e-3` included, which `type="number"`
 * would take and show rounded. Given only where it applies: an empty `pattern` accepts nothing. */
const WORD = { required: true }, LIMIT = { inputmode: "decimal", pattern: "[+\\-]?[0-9]*[.]?[0-9]+([eE][+\\-]?[0-9]+)?", title: "A number, as 24 or 1e-3" };
const COLUMNS = [["find", "Read the number after", "OSNR", "rt-num-find", WORD], ["label", "Call it", "OSNR", "rt-num-find", WORD],
  ["unit", "Unit", "dB", "", {}], ["min", "At least", "24", "", LIMIT], ["max", "At most", "", "", LIMIT]];

/** A step's numbers as rows; none until somebody asks for one. */
export function Numbers({ rows, action, onChange }) {
  const set = (i, patch) => onChange(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  return html`<div class="rt-nums">
    ${rows.map((r, i) => html`<div key=${i} class="rt-num" role="group" aria-label=${`Number ${i + 1}`}>
      ${COLUMNS.map(([key, word, example, wide, asks]) => html`<label key=${key} class=${`pe-field ${wide}`}>
        <span>${key === "find" && action === "snmp_get" ? "OID" : word}</span>
        <input value=${r[key]} ...${asks} placeholder=${example} onInput=${(e) => set(i, { [key]: e.currentTarget.value })} /></label>`)}
      <button type="button" class="btn-ghost" aria-label=${`Remove number ${i + 1}`} onClick=${() => onChange(rows.filter((_, j) => j !== i))}>
        <${Icon} name="cross" /></button>
    </div>`)}
    <button type="button" class="linkish" onClick=${() => onChange([...rows, number()])}><${Icon} name="chart" /> Read a number</button>
  </div>`;
}

const TRACE = [["scan", "Start the scan"], ["show", "Ask how it is going"], ["ready", "It is ready when it says"],
  ["file", "The file is after"], ["km", "Fibre length, km (optional)"]];

/** The trace step's fields, filled with one vendor's words. */
export function TraceStep({ otdr, onChange }) {
  return html`<div class="rt-trace">${TRACE.map(([key, word]) => html`<label key=${key} class=${`pe-field rt-trace-${key}`}>
    <span>${word}</span><input class=${key === "km" ? "" : "mono"} ...${key === "km" ? LIMIT : WORD} value=${otdr[key]}
      placeholder=${key === "km" ? "80" : OTDR[key]} onInput=${(e) => onChange({ ...otdr, [key]: e.currentTarget.value })} /></label>`)}
    <p class="hint">A Cisco NCS 1010's commands; write your equipment's. The trace is brought by SFTP, with its SSH credential.</p></div>`;
}
