/* A routine as the guided form holds it, and back: the form's model, apart from its markup (ADRs
 * #492, #533).
 *
 * `fromRoutine` reads a stored routine into the form's tasks — or answers null for a tree the form
 * cannot draw (inputs, saved values, value tests, other routines, reports: ADR #533), which is then
 * edited as JSON; `compile` writes the tasks back as the routine tree the server validates
 * (`engine/noc/playbook.py`). Split from `routineform.js` when the form gained *Check* and
 * *Edit as JSON*.
 */

export const SEVERITIES = ["critical", "major", "minor", "warning"];
export const ACTIONS = [["ssh", "Run a command (SSH)"], ["snmp_get", "Read SNMP values"], ["ping", "Ping (no credential)"],
  ["trace", "Trace the path (no credential)"], ["reach", "Reach the management port"], ["plugin", "Use a plugin"]];
export const BARE = new Set(["reach", "ping", "trace"]);
export const TESTS = [["ok", "it worked"], ["contains", "the answer contains"], ["lacks", "the answer lacks"]];
export const TIER_WORD = { 1: "Any agent may run it", 2: "Tier 2 agents and above", 3: "Tier 3 agents and above", 4: "Tier 4 agents only" };

/** `arg` is the command, the OIDs or, for a plugin, `handle action`; `inputs` is what that takes. */
export const task = (over = {}) => ({ action: "ssh", arg: "", inputs: {}, test: "ok", text: "", then: "next", else: "noc", ...over });

/** Ready-made starting points: the commands a first line runs most, in a working order. */
export const TEMPLATES = [
  { key: "port", title: "Port down", icon: "signal",
    fill: { name: "Port down — check the alarm on the device", severities: ["critical", "major"], tasks: [
      task({ action: "reach", then: "next", else: "wait" }),
      task({ action: "ssh", arg: "show alarm active", test: "contains", text: "LOS", then: "noc", else: "resolve" })] } },
  { key: "reach", title: "Device unreachable", icon: "cpu",
    fill: { name: "Device unreachable — confirm before calling anyone", severities: ["critical"], tasks: [
      task({ action: "reach", then: "noc", else: "wait" })] } },
  { key: "optics", title: "Optical power", icon: "chart",
    fill: { name: "Optical power — read the transceiver", severities: ["major", "minor"], tasks: [
      task({ action: "ssh", arg: "show interfaces transceiver", test: "contains", text: "alarm", then: "noc", else: "resolve" })] } },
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

/** The form's state from a stored routine, or null when its tree is not the form's shape. */
export function fromRoutine(r) {
  const doc = r.document;
  // ADR #533: inputs, saved values, value tests, other routines and reports are the JSON editor's.
  if (doc.inputs && Object.keys(doc.inputs).length) return null;
  if (Object.values(doc.steps).some((s) => s.save || s.end === "report" || (s.do && (s.do.routine
    || Object.values(s.do)[0].host)))) return null;
  const m = doc.match || {};
  const order = inOrder(doc);
  if (order.some((name) => ![1, 2].includes((doc.steps[name].next || []).length))) return null;
  const where = (go) => {
    const s = doc.steps[go];
    if (!s) return null;
    if (s.end === "resolve") return "resolve";
    if (s.end === "pending") return "wait";
    if (s.end === "queue") return "noc";
    const i = order.indexOf(go);
    return i < 0 ? null : `t${i}`;
  };
  const tasks = [];
  for (const [i, name] of order.entries()) {
    const s = doc.steps[name];
    const [action, args] = s.do ? Object.entries(s.do)[0] : ["reach", {}];
    if (!ACTIONS.some(([k]) => k === action)) return null;
    const [first, last] = [s.next[0], s.next[s.next.length - 1]];
    const cond = s.next.length === 2 ? first.if : { ok: true };
    if (Object.keys(cond).some((k) => !["ok", "contains", "not_contains"].includes(k))) return null;
    const test = "contains" in cond ? "contains" : "not_contains" in cond ? "lacks" : "ok";
    const then = s.next.length === 2 ? where(first.go) : where(last.go);
    const otherwise = where(last.go);
    if (!then || !otherwise || ("ok" in cond && cond.ok !== true)) return null;
    const plain = Object.values(args.inputs || {}).every((v) => typeof v === "string");
    if (action === "plugin" && !plain) return null;
    const norm = (w) => (w === `t${i + 1}` ? "next" : w);
    tasks.push(task({ action, inputs: args.inputs || {},
      arg: action === "ssh" ? args.command : action === "snmp_get" ? args.oids.join(", ") : action === "plugin" ? `${args.use} ${args.action}` : "",
      test, text: cond.contains || cond.not_contains || "", then: norm(then), else: norm(otherwise) }));
  }
  const end = (kind) => Object.values(doc.steps).find((s) => s.end === kind) || {};
  return { name: doc.name, description: doc.description || "", customer: r.customer_id == null ? "" : String(r.customer_id),
    tier: r.tier, vendors: (m.vendors || []).join(", "), oids: (m.trap_oids || []).join(", "),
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

/** The form's state compiled to the routine tree the server validates. */
export function compile(st) {
  const steps = {};
  const target = (w, i) => (w === "next" ? (i + 1 < st.tasks.length ? `t${i + 1}` : "noc") : w);
  st.tasks.forEach((t, i) => {
    const args = t.action === "ssh" ? { command: t.arg.trim() }
      : t.action === "snmp_get" ? { oids: t.arg.split(/[\s,]+/).filter(Boolean) }
        : t.action === "plugin" ? pluginArgs(t) : {};
    const cond = t.test === "contains" ? { contains: t.text.trim() } : t.test === "lacks" ? { not_contains: t.text.trim() } : { ok: true };
    steps[`t${i}`] = { do: { [t.action]: args }, next: [{ if: cond, go: target(t.then, i) }, { go: target(t.else, i) }] };
  });
  // Only the ends some step leads to: the server refuses a step nothing reaches.
  const used = new Set(Object.values(steps).flatMap((s) => s.next.map((b) => b.go)));
  const told = st.told.trim() || "The device does not answer; we are checking the path to it.";
  if (used.has("resolve")) {
    steps.resolve = { end: "resolve", cause: st.cause, solution: st.solution.trim() || "Checked on the device: no fault remains.",
      clear_alarms: st.clear };
  }
  if (used.has("wait")) {
    steps.wait = { end: "pending", status: st.status, next_update_in_s: 1800, update: { title: st.name.trim().slice(0, 120),
      description: told, executive_summary: told.slice(0, 200), current_analysis: told,
      noc_next_step: "Check again as soon as the device answers.", customer_next_step: "Nothing for now." } };
  }
  if (used.has("noc")) steps.noc = { end: "queue", note: "The routine did not conclude; a person takes it from here." };
  const list = (s) => s.split(/[\s,]+/).map((v) => v.trim()).filter(Boolean);
  const match = {};
  if (list(st.vendors).length) match.vendors = list(st.vendors);
  if (list(st.oids).length) match.trap_oids = list(st.oids);
  if (st.severities.length) match.severities = st.severities;
  // ADR #533: no vendor, trap or severity — a tool, run on demand only.
  return { name: st.name.trim(), description: st.description.trim(), ...(Object.keys(match).length ? { match } : {}),
    timeout_s: Number(st.timeout) || 300, start: "t0", steps };
}

export const BLANK = { name: "", description: "", customer: "", tier: 1, vendors: "", oids: "", severities: ["critical"], timeout: 300,
  tasks: [task({ action: "reach", then: "next", else: "wait" })], cause: "cleared_before_isolation", solution: "", clear: false,
  status: "pending_connectivity", told: "" };
