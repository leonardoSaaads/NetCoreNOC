/* A routine as the guided form holds it, and back: the form's model, apart from its markup (ADRs
 * #492, #533).
 *
 * `fromRoutine` reads a stored routine into the form's tasks — or answers null for a tree the form
 * cannot draw (inputs, values kept as text, other routines, reports: ADR #533), which is then
 * edited as JSON; `compile` writes the tasks back as the routine tree the server validates
 * (`engine/noc/playbook.py`). Split from `routineform.js` when the form gained *Check* and
 * *Edit as JSON*. The numbers a step reads and the OTDR trace are `routinemeasure.js`'s,
 * the file it keeps `routinekeep.js`'s.
 */

import { KEEPING, compileKeep, keep, keepOf } from "./routinekeep.js";
import { OTDR, compileNumbers, compileTrace, number, rowsOf, traceOf } from "./routinemeasure.js";

export const SEVERITIES = ["critical", "major", "minor", "warning"];
export const ACTIONS = [["ssh", "Run a command (SSH)"], ["snmp_get", "Read SNMP values"], ["ping", "Ping (no credential)"],
  ["trace", "Trace the path (no credential)"], ["reach", "Reach the management port"], ["fetch", "Bring a file (SFTP)"], ["otdr", "OTDR trace into the case"],
  ["plugin", "Use a plugin"]];
export const BARE = new Set(["reach", "ping", "trace"]);
/** What a number is read from: a command's answer or an SNMP value. */
export const MEASURES = new Set(["ssh", "snmp_get"]);
export const TESTS = [["ok", "it worked"], ["contains", "the answer contains"], ["lacks", "the answer lacks"],
  ["within", "every number is within limits"]];
/** Whether a step has a limit to test: a number it reads, or the length its fibre should have. */
export const limited = (t) => (t.action === "otdr" ? t.otdr.km !== "" : t.numbers.some((n) => n.min !== "" || n.max !== ""));
export const TIER_WORD = { 1: "Any agent may run it", 2: "Tier 2 agents and above", 3: "Tier 3 agents and above", 4: "Tier 4 agents only" };

/** `arg` is the command, the OIDs, a file's path or, for a plugin, `handle action`; `inputs` is what
 * that takes; `numbers` is what a command or an SNMP read keeps, `otdr` how a trace is taken and
 * `keep` the file its answer becomes. */
export const task = (over = {}) => ({ action: "ssh", arg: "", inputs: {}, numbers: [], otdr: OTDR, keep: null, test: "ok", text: "", then: "next", else: "noc", ...over });

/** Ready-made starting points: the commands a first line runs most, in a working order. */
export const TEMPLATES = [
  { key: "port", title: "Port down", icon: "signal",
    fill: { name: "Port down — check the alarm on the device", severities: ["critical", "major"], tasks: [
      task({ action: "reach", then: "next", else: "wait" }),
      task({ action: "ssh", arg: "show alarm active", test: "contains", text: "LOS", then: "noc", else: "resolve" })] } },
  { key: "reach", title: "Device unreachable", icon: "cpu",
    fill: { name: "Device unreachable — confirm before calling anyone", severities: ["critical"], tasks: [
      task({ action: "reach", then: "noc", else: "wait" })] } },
  { key: "optics", title: "Optical channel", icon: "chart",
    fill: { name: "Optical channel — power, OSNR and error rate", interfaces: "Optics", severities: ["critical", "major", "minor"], tasks: [
      task({ arg: "show controllers optics {port}", test: "ok", then: "next", else: "noc", numbers: [
        number({ find: "RX Power =", label: "Receive power", unit: "dBm", min: "-22" }),
        number({ find: "Optical Signal to Noise Ratio", label: "OSNR", unit: "dB", min: "24" })] }),
      task({ arg: "show controllers coherentDSP {port}", test: "within", then: "resolve", else: "noc", numbers: [
        number({ find: "PREFEC BER", label: "Pre-FEC BER", max: "0.01" }),
        number({ find: "POSTFEC BER", label: "Post-FEC BER", max: "0" })] })] } },
  { key: "otdr", title: "OTDR trace", icon: "pulse",
    fill: { name: "Fibre cut — the OTDR trace into the case", interfaces: "Ots", severities: ["critical"], timeout: 600, tasks: [
      task({ action: "otdr", then: "noc", else: "noc" })] } },
  { key: "files", title: "Log and configuration", icon: "doc",
    fill: { name: "Log and configuration into the case", severities: ["critical", "major"], tasks: [
      task({ arg: "show logging", keep: keep({ as: "{ip}.log", mark: "{interface}, error" }), then: "next", else: "noc" }),
      task({ arg: "show running-config", keep: keep({ as: "{ip}.conf" }), then: "noc", else: "noc" })] } },
];

/** The checks a tree reaches, each before those it leads to: the order the form lists them in. */
function inOrder(doc) {
  const seen = new Set(), last = [];
  const visit = (name) => {
    const step = doc.steps[name];
    if (!step || step.end || seen.has(name)) return;
    seen.add(name);
    for (const branch of [...(step.next || [])].reverse()) visit(branch.go);
    last.push(name);
  };
  visit(doc.start);
  return last.reverse();
}

/** A trace's three steps as the one the form draws; every other step as it is. */
function folded(all) {
  const steps = { ...all }, traces = {};
  for (const at of Object.keys(all)) {
    const otdr = traceOf(all, at);
    if (!otdr) continue;
    delete steps[`${at}_scan`];
    delete steps[`${at}_wait`];
    steps[at] = { do: { otdr: {} }, next: all[at].next };
    traces[at] = otdr;
  }
  for (const [name, s] of Object.entries(steps)) {
    if (s.next) steps[name] = { ...s, next: s.next.map((b) => (traces[b.go.replace(/_scan$/, "")] ? { ...b, go: b.go.replace(/_scan$/, "") } : b)) };
  }
  return { steps, traces };
}

/** The form's state from a stored routine, or null when its tree is not the form's shape. */
export function fromRoutine(r) {
  const doc = r.document;
  // ADR #533: inputs, values kept as text, other routines and reports are the JSON editor's.
  if (doc.inputs && Object.keys(doc.inputs).length) return null;
  const { steps, traces } = folded(doc.steps);
  if (Object.values(steps).some((s) => s.until || s.end === "report" || (s.do && (s.do.routine
    || Object.values(s.do)[0].host)))) return null;
  const m = doc.match || {};
  const order = inOrder({ start: doc.start.replace(/_scan$/, ""), steps });
  if (order.some((name) => ![1, 2].includes((steps[name].next || []).length))) return null;
  const where = (go) => {
    const s = steps[go];
    if (!s) return null;
    if (s.end === "resolve") return "resolve";
    if (s.end === "pending") return "wait";
    if (s.end === "queue") return "noc";
    const i = order.indexOf(go);
    return i < 0 ? null : `t${i}`;
  };
  const tasks = [];
  for (const [i, name] of order.entries()) {
    const s = steps[name];
    const [action, args] = s.do ? Object.entries(s.do)[0] : ["reach", {}];
    if (!ACTIONS.some(([k]) => k === action)) return null;
    const [first, last] = [s.next[0], s.next[s.next.length - 1]];
    const cond = s.next.length === 2 ? first.if : { ok: true };
    if (Object.keys(cond).some((k) => !["ok", "contains", "not_contains", "within"].includes(k)) || cond.within === false) return null;
    const numbers = action === "otdr" ? [] : rowsOf(s.save), keeps = keepOf(s.keep);
    if (!numbers || keeps === undefined) return null;
    const test = cond.within ? "within" : "contains" in cond ? "contains" : "not_contains" in cond ? "lacks" : "ok";
    const then = s.next.length === 2 ? where(first.go) : where(last.go);
    const otherwise = where(last.go);
    if (!then || !otherwise || ("ok" in cond && cond.ok !== true)) return null;
    const plain = Object.values(args.inputs || {}).every((v) => typeof v === "string");
    if (action === "plugin" && !plain) return null;
    const norm = (w) => (w === `t${i + 1}` ? "next" : w);
    tasks.push(task({ action, inputs: args.inputs || {}, numbers, keep: keeps, otdr: traces[name] || OTDR,
      arg: action === "ssh" ? args.command : action === "fetch" ? args.path : action === "snmp_get" ? args.oids.join(", ") : action === "plugin" ? `${args.use} ${args.action}` : "",
      test, text: cond.contains || cond.not_contains || "", then: norm(then), else: norm(otherwise) }));
  }
  const end = (kind) => Object.values(doc.steps).find((s) => s.end === kind) || {};
  return { name: doc.name, description: doc.description || "", customer: r.customer_id == null ? "" : String(r.customer_id),
    tier: r.tier, asked: Boolean(doc.on_demand || !doc.match), vendors: (m.vendors || []).join(", "), interfaces: (m.interfaces || []).join(", "), oids: (m.trap_oids || []).join(", "),
    severities: m.severities || [], timeout: doc.timeout_s || 300, tasks,
    cause: end("resolve").cause || "cleared_before_isolation", solution: end("resolve").solution || "",
    clear: Boolean(end("resolve").clear_alarms), status: end("pending").status || "pending_connectivity",
    told: (end("pending").update || {}).description || "" };
}

/** What a plugin step asks: an input left empty is not given. */
function pluginArgs(t) {
  const [use, action] = t.arg.split(" ");
  const inputs = Object.fromEntries(Object.entries(t.inputs).filter(([, v]) => v !== ""));
  return { use, action, ...(Object.keys(inputs).length ? { inputs } : {}) };
}

/** The form's state compiled to the routine tree the server validates. A step is `step_1` as the
 * form numbers it: its name is what the case's feed says of each check. */
export function compile(st) {
  const steps = {}, used = new Set();
  const called = (i) => `step_${i + 1}`;
  const first = (w) => {
    if (!/^t\d+$/.test(w)) return w;
    const i = Number(w.slice(1));
    return st.tasks[i].action === "otdr" ? `${called(i)}_scan` : called(i);
  };
  const target = (w, i) => first(w === "next" ? (i + 1 < st.tasks.length ? `t${i + 1}` : "noc") : w);
  st.tasks.forEach((t, i) => {
    const args = t.action === "ssh" ? { command: t.arg.trim() } : t.action === "fetch" ? { path: t.arg.trim() }
      : t.action === "snmp_get" ? { oids: t.arg.split(/[\s,]+/).filter(Boolean) }
        : t.action === "plugin" ? pluginArgs(t) : {};
    const cond = t.test === "contains" ? { contains: t.text.trim() } : t.test === "lacks" ? { not_contains: t.text.trim() }
      : t.test === "within" ? { within: true } : { ok: true };
    const next = [{ if: cond, go: target(t.then, i) }, { go: target(t.else, i) }];
    if (t.action === "otdr") {
      Object.assign(steps, compileTrace(t.otdr, called(i), target(t.else, i)));
      steps[called(i)].next = next;
      return;
    }
    const save = MEASURES.has(t.action) ? compileNumbers(t.numbers, t.action, used) : undefined;
    const kept = KEEPING.has(t.action) ? compileKeep(t.keep) : undefined;
    steps[called(i)] = { do: { [t.action]: args }, ...(save ? { save } : {}), ...(kept ? { keep: kept } : {}), next };
  });
  // Only the ends some step leads to: the server refuses a step nothing reaches.
  const led = new Set(Object.values(steps).flatMap((s) => s.next.map((b) => b.go)));
  const told = st.told.trim() || "The device does not answer; we are checking the path to it.";
  if (led.has("resolve")) {
    steps.resolve = { end: "resolve", cause: st.cause, solution: st.solution.trim() || "Checked on the device: no fault remains.",
      clear_alarms: st.clear };
  }
  if (led.has("wait")) {
    steps.wait = { end: "pending", status: st.status, next_update_in_s: 1800, update: {
      description: told, executive_summary: told.slice(0, 200), current_analysis: told,
      noc_next_step: "Check again as soon as the device answers.", customer_next_step: "Nothing for now." } };
  }
  if (led.has("noc")) steps.noc = { end: "queue", note: "A person takes it from here." };
  const list = (s) => s.split(/[\s,]+/).map((v) => v.trim()).filter(Boolean);
  const match = {};
  if (list(st.vendors).length) match.vendors = list(st.vendors);
  if (list(st.interfaces).length) match.interfaces = list(st.interfaces);
  if (list(st.oids).length) match.trap_oids = list(st.oids);
  if (st.severities.length) match.severities = st.severities;
  // What it is for stays when it waits to be asked: it is also where it works (ADR #616).
  return { name: st.name.trim(), description: st.description.trim(), ...(Object.keys(match).length ? { match } : {}),
    ...(st.asked || !Object.keys(match).length ? { on_demand: true } : {}),
    timeout_s: Number(st.timeout) || 300, start: first("t0"), steps };
}

export const BLANK = { name: "", description: "", customer: "", tier: 1, asked: false, vendors: "", interfaces: "", oids: "", severities: ["critical"], timeout: 300,
  tasks: [task({ action: "reach", then: "next", else: "wait" })], cause: "cleared_before_isolation", solution: "", clear: false,
  status: "pending_connectivity", told: "" };
