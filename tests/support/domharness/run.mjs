/* The scenario driver: `node --experimental-vm-modules run.mjs <scenario> <params.json>`
 * -> one JSON object on stdout.
 *
 * Scenarios are written here, in JavaScript, rather than expressed as data the Python side
 * interprets. The gestures the invariants need — expand a card, tick two of five members, hold a
 * button reference across a server-sent event, click the button you were already holding,
 * navigate by fragment, walk the sidebar with the keyboard — are control flow, and encoding
 * control flow as JSON would add an interpreter with its own bugs between the test and the thing
 * under test.
 *
 * Every scenario returns `proof`, which is how the Python side knows the UI was really evaluated
 * rather than the harness having quietly done nothing. A run whose `proof.escaped` is not the
 * string the UI's own `esc()` produces is not counted as an execution.
 *
 * ## v0.13.0: the proof moved, and it got stronger
 *
 * v0.12.0 read `esc` off the sandbox's global object, because the UI was a classic script. An ES
 * module exports nothing to the global, so the proof now calls `esc` **on the evaluated module
 * namespace of `app/core/dom.js`** — the same module instance the running UI imported. That cannot be
 * produced without linking and evaluating the real graph, and it additionally proves the graph
 * linked at all. `proof.mounted` is the second half: the UI rendered something into `#root`.
 */

import fs from "node:fs";
import path from "node:path";
import { createEnvironment, evaluateModules, settle } from "./env.mjs";
import { runSelfTests } from "./selftest.mjs";
import { pluginScenarios } from "./plugins.mjs";
import { ssoScenarios } from "./sso.mjs";

// An `async function` that throws REJECTS; it does not throw at the call site. Collecting them
// here keeps an unhandled rejection from taking the process down, and is itself an observation.
const rejections = [];
process.on("unhandledRejection", (reason) => { rejections.push(reason); });

const UI = path.join(import.meta.dirname, "..", "..", "..", "src", "netcorenoc", "ui");
const DANGEROUS = new Set(["script", "img", "iframe", "object", "embed", "link", "style", "form"]);

async function boot(params) {
  const env = createEnvironment({
    indexHtml: fs.readFileSync(path.join(UI, "index.html"), "utf8"),
    routes: params.routes ?? {},
    dialogs: params.dialogs ?? {},
    cookies: params.cookies ?? {},
    hash: params.hash ?? "",
  });
  await evaluateModules(env, { uiDir: UI, entry: "app.js" });
  // `app.js` exports `booted`, the promise of its own boot sequence. Awaiting it rather than
  // racing it is what makes two runs identical: the alternative is to `settle()` enough times and
  // hope, which is exactly the kind of "probably finished" the determinism test would catch late.
  await env.entry.namespace.booted;
  await settle(env);
  return env;
}

/** Proof that the UI's own code ran in this context. */
function proofOf(env) {
  const domModule = [...env.modules.entries()].find(([file]) => file.endsWith("app/core/dom.js"));
  const namespace = domModule ? domModule[1].namespace : null;
  return {
    modulesEvaluated: env.modules.size,
    // `esc()` is the UI's own escaper. Running it is a fact about the UI, not about the harness.
    escaped: namespace && typeof namespace.esc === "function" ? namespace.esc('<a href="x">') : null,
    mounted: (env.document.getElementById("root")?.childNodes.length ?? 0) > 0,
  };
}

/** The structural facts every render scenario reports, so a test never re-derives them. */
const view = (env) => ({
  navItems: env.document.querySelectorAll("#nav a").map((a) => a.textContent.trim()),
  navHrefs: env.document.querySelectorAll("#nav a").map((a) => a.getAttribute("href")),
  navGroups: env.document.querySelectorAll("#nav h2").map((h) => h.textContent),
  activeView: env.document.querySelector(".view")?.dataset.view ?? null,
  refused: env.document.querySelectorAll(".state-refused").length > 0,
  unknown: env.document.querySelectorAll(".state-empty h3")
    .some((h) => h.textContent === "No such screen"),
  appVisible: env.document.querySelectorAll("#app").length > 0,
  loginVisible: env.document.querySelectorAll("#login").length > 0,
  theme: env.document.documentElement?.getAttribute("data-theme") ?? null,
  density: env.document.documentElement?.getAttribute("data-density") ?? null,
});

const requests = (env) =>
  env.network.requests.map((r) => ({ method: r.method, path: r.path, body: r.body }));

/** An indented structural dump of a subtree. The gate documents quote this. */
function dumpTree(node, depth = 0, out = []) {
  for (const child of node?.childNodes ?? []) {
    if (child.nodeType === 3) {
      const text = child.data.trim();
      if (text) out.push(`${"  ".repeat(depth)}"${text.slice(0, 78)}"`);
      continue;
    }
    if (child.nodeType !== 1) continue;
    const id = child.getAttribute("id");
    const cls = child.getAttribute("class");
    const role = child.getAttribute("role");
    const label = child.getAttribute("aria-label");
    let line = `${"  ".repeat(depth)}<${child.tagName}`;
    if (id) line += ` #${id}`;
    if (cls) line += ` .${cls.split(/\s+/).join(".")}`;
    if (role) line += ` role=${role}`;
    if (label) line += ` aria-label="${label.slice(0, 40)}"`;
    out.push(`${line}>`);
    dumpTree(child, depth + 1, out);
  }
  return out;
}

/** The card for a situation id, and its detail node. */
function cardFor(env, sid) {
  const card = env.document.querySelectorAll(".sit").find((c) => c.dataset.sid === String(sid));
  if (!card) throw new Error(`no card rendered for situation ${sid}`);
  return { card, toggle: card.querySelector(".sit-toggle"), detail: card.querySelector(".detail") };
}

// `trim()` since v0.15.3, and it is a correction rather than a loosening. A button whose label is
// preceded by an icon renders `" Confirm grouping"` — the leading space is markup whitespace no
// operator can see, and matching on it made the selector sensitive to how the template happened to
// wrap. What a scenario means by "the Confirm button" is the label, so that is what is compared.
/* The split verdict, by CLASS rather than by label.
 *
 * It read `Split (wrong grouping)` until v0.20.0 and now reads `Grouping is wrong`, because
 * `split` is the name of the route and the operator is being asked whether the grouping is
 * right. Four scenarios located it by the word `Split`, so a rewording broke four scenarios —
 * which is a harness pinning wording it was never asserting. `verdict-split` is the identity;
 * the label is free to say whatever the operator needs it to. */
function verdictButton(node, which) {
  const found = node.querySelector(`button.verdict-${which}`);
  if (!found) {
    throw new Error(
      `no button starting ${JSON.stringify(which)}: the card offers no ${which} verdict ` +
      `(saw: ${node.querySelectorAll("button").map((b) => JSON.stringify(b.textContent)).join(", ")})`,
    );
  }
  return found;
}

function buttonIn(node, prefix) {
  const found = node.querySelectorAll("button").find((b) => b.textContent.trim().startsWith(prefix));
  if (!found) {
    throw new Error(
      `no button starting ${JSON.stringify(prefix)} in the rendered card ` +
      `(saw: ${node.querySelectorAll("button").map((b) => JSON.stringify(b.textContent)).join(", ")})`,
    );
  }
  return found;
}

/** Pick a row of the merge window and press its button; what the window said it would do first. */
async function pickAndGo(env, detail, which) {
  const row = detail.querySelectorAll(".pick").find(which);
  if (!row) throw new Error("the window offers no such situation");
  row.querySelector("input").dispatchEvent(new env.DomEvent("change"));
  await settle(env);
  const said = detail.querySelector(".result").textContent.replace(/\s+/g, " ").trim();
  const act = detail.querySelector(".modal .primary").textContent.trim();
  detail.querySelector(".modal-form").dispatchEvent(new env.DomEvent("submit"));
  await settle(env);
  return { said, act };
}

/* ---------- scenarios ---------- */

const scenarios = {
  ...ssoScenarios({ boot, proofOf }),
  ...pluginScenarios({ boot, proofOf }),

  /** Boot and report what the role can see. Invariant 1 reads this. */
  async boot(params) {
    const env = await boot(params);
    return { ...view(env), requests: requests(env), proof: proofOf(env) };
  },

  /**
   * Boot, then push two `/api/stats` payloads through the live store and read the health tiles.
   *
   * v0.15.2 puts `queue_depth` and the five receiver counters on the Overview and derives a trap
   * rate **in the client** between two updates (DECISIONS #222). A rate derived from one sample is
   * a rate that is always zero, and a tile that always reads `0.00 /s` is indistinguishable from a
   * broken derivation — so this drives two, with a known gap, and reports what the screen says.
   */
  async health(params) {
    const env = await boot(params);
    const entry = [...env.modules.entries()].find(([file]) => file.endsWith("app/core/store.js"));
    const store = entry[1].namespace;
    const read = () => {
      const tiles = [...env.document.querySelectorAll(".stat")];
      const out = {};
      for (const tile of tiles) {
        const label = tile.querySelector(".stat-label");
        const value = tile.querySelector(".stat-value");
        const note = tile.querySelector(".stat-note");
        if (label && value) {
          out[label.textContent.trim()] = {
            value: value.textContent.trim(),
            note: note ? note.textContent.trim() : null,
          };
        }
      }
      return out;
    };
    // **v0.16.6: the counters moved from seven tiles to one line and did not leave.** Each one
    // carries `data-metric`, so this reads a number by its NAME rather than out of a sentence —
    // the same pairing `.stat-label`/`.stat-value` gives a tile. Reading both shapes here is what
    // let the two v0.15.2 tests keep asserting the same facts across the change.
    const readLine = () => {
      const out = {};
      for (const node of env.document.querySelectorAll(".health-sub .metric")) {
        const name = node.dataset.metric;
        out[name] = {
          // The name as an operator READS it, beside the name the API uses. They differ for one
          // counter — `denied` renders as "refused" — and a test that could only see one of them
          // could not tell a rename from a relabelling.
          name: node.querySelector(".metric-name")?.textContent.trim() ?? null,
          value: node.querySelector("b")?.textContent.trim() ?? null,
          note: node.querySelector(".metric-note")?.textContent.trim() ?? null,
        };
      }
      return out;
    };
    // Every chart's own printed latest reading, beside its title. The number a chart prints comes
    // from the same array the chart was drawn from (`charts.js`), so a test can compare the two
    // without the harness having to measure a polyline against a caption.
    const readCharts = () => {
      const out = {};
      for (const block of env.document.querySelectorAll(".chart-block")) {
        const title = block.querySelector(".chart-title")?.textContent.trim();
        if (title) out[title] = block.querySelector(".chart-latest")?.textContent.trim() ?? null;
      }
      return out;
    };
    // ADRs #450, #451: the trap pipeline's tiles by `data-metric`, its delay buckets by label, and
    // its verdict line — the same name/value reading the secondary line gets.
    const readPipeline = () => {
      const panel = env.document.querySelector('[data-panel="pipeline"]');
      if (!panel) return null;
      const tiles = {};
      for (const node of panel.querySelectorAll(".pipe-tile")) {
        tiles[node.dataset.metric] = {
          name: node.querySelector(".pipe-name")?.textContent.trim() ?? null,
          value: node.querySelector(".pipe-value")?.textContent.trim() ?? null,
          note: node.querySelector(".pipe-note")?.textContent.trim() ?? null,
          tone: (node.getAttribute("class") || "").split(/\s+/).find((c) => c && c !== "pipe-tile") ?? null,
        };
      }
      const delays = {};
      for (const row of panel.querySelectorAll("[data-delay]")) {
        delays[row.dataset.delay] = {
          count: row.querySelector(".chart-bar-value")?.textContent.trim() ?? null,
          tone: row.querySelector(".chart-bar-fill")?.getAttribute("class") ?? null,
        };
      }
      return { tiles, delays, verdict: panel.querySelector(".verdict")?.textContent.trim() ?? null };
    };
    env.navigate("#/overview");
    await settle(env);
    const samples = [];
    for (const stats of params.samples ?? []) {
      if (samples.length) env.advanceClock(params.advanceMs ?? 2500);
      store.applyUpdate({ stats });
      await settle(env);
      samples.push({
        tiles: read(),
        line: readLine(),
        chartLatest: readCharts(),
        pipeline: readPipeline(),
        rate: store.get().trapRate,
      });
    }
    return { samples, proof: proofOf(env) };
  },

  /**
   * **Read every hand-written chart in the document, as geometry** (v0.16.6).
   *
   * The one thing this harness can do for a chart and cannot do for a d3 one: the marks are real
   * DOM, so their `points`, `x`/`width` and `d` attributes are readable and a test can check that
   * a gap SPLIT the line rather than being drawn through it. `charts.js` exists so that this
   * scenario covers every chart in the console rather than one screen's worth.
   *
   * `resources` is pushed through the live store so the health control's meters and the
   * Overview's host series are driven from one payload — the same `/api/stats` shape the sampler
   * produces, which `test_the_resources_fixture_matches_what_the_sampler_actually_produces`
   * already pins against `resources.py` itself.
   */
  async charts(params) {
    const env = await boot(params);
    const entry = [...env.modules.entries()].find(([file]) => file.endsWith("app/core/store.js"));
    const store = entry[1].namespace;
    if (params.navigate) { env.navigate(params.navigate); await settle(env); }
    for (const update of params.updates ?? []) { store.applyUpdate(update); await settle(env); }
    // The health control is a disclosure and its children render only when it is open, so a
    // scenario that wants the meters has to press the opener exactly as an operator does.
    if (params.openHealth) {
      const opener = env.document.querySelector('[aria-controls="healthPanel"]');
      if (!opener) throw new Error("no health disclosure opener in the top bar");
      opener.dispatchEvent(new env.DomEvent("click"));
      await settle(env);
    }
    for (const selector of params.click ?? []) {
      const node = env.document.querySelector(selector);
      if (!node) throw new Error(`nothing matched ${JSON.stringify(selector)}`);
      node.dispatchEvent(new env.DomEvent("click"));
      await settle(env);
    }
    return {
      charts: readCharts(env.document),
      sparks: readSparks(env.document),
      unmeasured: env.document.querySelectorAll(".chart-unmeasured").map((n) => n.textContent.trim()),
      captions: env.document.querySelectorAll(".chart-caption").map((n) => n.textContent.trim()),
      // v0.27.0: each chart block's caption WITH the chart it captions (or null when the block is an
      // empty state — a site comparison with no labels yet names its dataset and draws nothing).
      // Pairing by block, not by position: the two flat lists above stop being parallel the moment
      // one block has a caption and no chart.
      blocks: env.document.querySelectorAll(".chart-block").map((b) => ({
        caption: b.querySelector(".chart-caption")?.textContent.trim() ?? null,
        chart: b.querySelector(".chart")?.getAttribute("aria-label") ?? null,
      })),
      // v0.22.0: the health meters — the percentage printed beside each and its fill's width.
      meters: env.document.querySelectorAll(".meter").map((m) => ({
        name: m.querySelector(".meter-name")?.textContent.trim() ?? null,
        printed: m.querySelector(".meter-pct")?.textContent.trim() ?? null,
        // Preact sets a string style through CSSOM (the CSP forbids inline style attributes).
        fill: m.querySelector(".meter-fill")?.style.cssText ?? null,
      })),
      // v0.22.0: every info tip's full text — in the DOM always, clipped until opened.
      tips: env.document.querySelectorAll(".info-text").map((n) => n.textContent.replace(/\s+/g, " ").trim()),
      // v0.22.0: the severity chips' shapes, in document order, for the legibility guard.
      shapes: env.document.querySelectorAll(".chart-bar-label .sev-glyph")
        .map((n) => n.getAttribute("data-level")),
      requestPaths: env.network.requests.map((r) => `${r.method} ${r.path}`),
      dump: dumpTree(env.document.getElementById("root")).join("\n"),
      proof: proofOf(env),
    };
  },

  /**
   * **Drive `app/charts/chartdata.js` directly** — no DOM, no fixture, no render (v0.16.6).
   *
   * The honesty rules of this release are arithmetic: where a line breaks, what the axis reads,
   * what span the data covers. Arithmetic can be asserted on its own, which is why it is a module
   * of its own, and this scenario is the reason that is worth anything: a test can hand it a series
   * with a hole in it and read back the runs, instead of inferring them from a rendered chart.
   *
   * The functions come off **the same module instance the running console imported**, which is what
   * makes this a fact about the shipped UI rather than about a copy of it.
   */
  /**
   * **Drive `views/broker/overview/correlation.js`'s verdict rule directly** (v0.18.0).
   *
   * The collapsed line is a *derived grade*, and the one thing that must hold of it is that it
   * states the number it judged. Asserting that through a render would test the payload the
   * fixture happens to carry; this hands the rule its own inputs, from the module instance the
   * running console imported.
   */
  async correlationverdict(params) {
    const env = await boot(params);
    const found = [...env.modules.entries()].find(([file]) =>
      file.endsWith("views/broker/overview/correlation.js"),
    );
    if (!found) throw new Error("views/broker/overview/correlation.js was not in the module graph");
    const summarise = found[1].namespace.summarise;
    if (typeof summarise !== "function") {
      throw new Error("views/broker/overview/correlation.js exports no summarise()");
    }
    const out = {};
    for (const [name, data] of Object.entries(params.cases ?? {})) {
      const verdict = summarise(data);
      // Collapse the template literal's own newlines: what matters is the words and the number.
      out[name] = { tone: verdict.tone, text: verdict.text.replace(/\s+/g, " ").trim() };
    }
    return { out, proof: proofOf(env) };
  },

  async chartmath(params) {
    const env = await boot(params);
    const found = [...env.modules.entries()].find(([file]) => file.endsWith("app/charts/chartdata.js"));
    if (!found) throw new Error("app/charts/chartdata.js was not in the evaluated module graph");
    const m = found[1].namespace;
    const out = {};
    for (const [name, call] of Object.entries(params.calls ?? {})) {
      const fn = m[call.fn];
      if (typeof fn !== "function") {
        throw new Error(`chartdata.js exports no function ${JSON.stringify(call.fn)}`);
      }
      const value = fn(...(call.args ?? []));
      // `buckets` hands back a closure, which JSON cannot carry. Everything a test asks of it is
      // reported instead: the labels, the span, the bucket count, and the bucket each probe falls
      // into — so the closure is exercised here rather than described.
      out[name] = call.fn === "buckets"
        ? {
            n: value.n,
            spanS: value.spanS,
            labels: value.labels,
            edges: value.edges,
            index: (call.probe ?? []).map((t) => value.index(t)),
            tally: call.tally ? m.tally(value, call.tally) : null,
          }
        : value;
    }
    return { out, proof: proofOf(env) };
  },

  /** Call the pure functions one module exports (ADR #477): `{module, calls: {name: {fn, args}}}`,
   * the module found in the graph the console really evaluated. A `Set` comes back sorted. */
  async moduleCalls(params) {
    const env = await boot(params);
    const found = [...env.modules.entries()].find(([file]) => file.endsWith(params.module));
    if (!found) throw new Error(`${params.module} was not in the evaluated module graph`);
    const m = found[1].namespace;
    const out = {};
    for (const [name, call] of Object.entries(params.calls ?? {})) {
      if (typeof m[call.fn] !== "function") {
        throw new Error(`${params.module} exports no function ${JSON.stringify(call.fn)}`);
      }
      const value = m[call.fn](...(call.args ?? []));
      // The module runs in the harness's own realm, where `instanceof Set` is false.
      const isSet = Object.prototype.toString.call(value) === "[object Set]";
      out[name] = isSet ? [...value].sort((a, b) => a - b) : value;
    }
    return { out, proof: proofOf(env) };
  },

  /** ADR #505: the email editor's content, built as Chromium builds it, read by `readDoc`.
   * `tree` is nested arrays — `[tag, ...children]`, a string a text node. */
  async editorDoc(params) {
    const env = await boot(params);
    const found = [...env.modules.entries()].find(([file]) => file.endsWith("caseemail.js"));
    if (!found) throw new Error("caseemail.js was not in the evaluated module graph");
    const doc = env.document;
    const build = (spec) => {
      if (typeof spec === "string") return doc.createTextNode(spec);
      const [tag, ...kids] = spec;
      const el = doc.createElement(tag);
      for (const kid of kids) el.append(build(kid));
      return el;
    };
    return { doc: found[1].namespace.readDoc(build(params.tree)), proof: proofOf(env) };
  },

  /** Boot, optionally navigate, and dump the DOM. The gate documents quote `dump`. */
  async render(params) {
    const env = await boot(params);
    if (params.navigate) { env.navigate(params.navigate); await settle(env); }
    // v0.26.0: live updates pushed through the store, as the stream would push them — the top
    // bar's autonomy mark reads `stats.autonomy` from there and nowhere else.
    if (params.updates) {
      const entry = [...env.modules.entries()].find(([file]) => file.endsWith("app/core/store.js"));
      for (const update of params.updates) { entry[1].namespace.applyUpdate(update); await settle(env); }
    }
    return {
      ...view(env),
      dump: dumpTree(env.document.getElementById("root")).join("\n"),
      requests: requests(env),
      requestPaths: env.network.requests.map((r) => `${r.method} ${r.path}`),
      // Where the screen sent the browser: an old address redirects by assigning the fragment,
      // which the harness records but does not follow (a browser would, through `hashchange`).
      hash: env.location.hash,
      proof: proofOf(env),
    };
  },

  /**
   * **The Judge dashboard, block by block** (v0.26.0, ADR #414). For each `.judge-block`: the
   * dataset its chip names, and every chart inside it with its title, its caption and whether a
   * plot was drawn — so a test can assert that every chart names its dataset and its n, and that
   * no block holds another dataset's chart. The block is the unit because "generated data and site
   * data never on one unlabelled axis" is a statement about which block a chart sits in.
   */
  /**
   * **Signing in, in two steps** (ADR #482). Types the username and password and submits; reports
   * what the second step drew (the panel, the QR code's path, the recovery codes, whether the
   * password card locked); ticks "I saved my recovery codes" when asked; then — with `/api/me`
   * now answering as the session the code opens — types the code, and reports the requests made
   * and whether the console left the sign-in screen.
   */
  async twoStep(params) {
    const env = await boot(params);
    const q = (selector) => env.document.querySelector(selector);
    const type = async (selector, value) => {
      const node = q(selector);
      if (!node) throw new Error(`nothing matched ${selector}`);
      node.value = value;
      node.dispatchEvent(new env.DomEvent("input"));
      await settle(env);
    };
    await type("#lu", params.username);
    await type("#lp", params.password);
    q("form.login-card").dispatchEvent(new env.DomEvent("submit"));
    await settle(env);
    // One card, one thing at a time (ADR #561): the screen as it stood at each step.
    const screen = () => dumpTree(env.document.getElementById("root")).join("\n");
    const press = async (selector) => {
      q(selector).dispatchEvent(new env.DomEvent("click"));
      await settle(env);
      return screen();
    };
    const next = async () => { q("form.tf-card").dispatchEvent(new env.DomEvent("submit")); await settle(env); };
    const locked = () => q("#tfBtn").getAttribute("disabled") != null;
    const out = {
      cards: env.document.querySelectorAll(".login-card").length,
      enrol: Boolean(q(".tf-card.is-enrol")),
      passwordGone: !q("#lp"),
      stages: env.document.querySelectorAll(".tf-stage").map((s) => s.textContent.trim()),
      qrPaths: env.document.querySelectorAll(".qr-code path").length,
      scan: screen(),
    };
    await next();
    out.keep = screen();
    out.listed = env.document.querySelectorAll(".recovery-codes li").length;
    out.lockedUntilKept = locked();
    await next(); // not kept yet: the card stays where it is
    out.held = Boolean(q(".recovery-box"));
    // The recovery codes are hidden until asked for, twice: "Show", then "I'm ready".
    out.masked = await press(".recovery-show");
    out.shown = await press(".recovery-ready");
    out.lockedOnceShown = locked();
    await next();
    env.network.routes["GET /api/me"] = params.me;
    if (params.wrong) {
      await type("#tfCode", params.wrong);
      out.refused = q("#tfErr")?.textContent.trim() ?? null;
      env.network.routes["POST /api/login/code"] = params.accepted;
    }
    await type("#tfCode", params.code);
    await settle(env);
    return {
      ...out,
      posts: env.network.requests.filter((r) => r.method === "POST").map((r) => ({ path: r.path, body: r.body })),
      signedIn: !q("#login"),
      proof: proofOf(env),
    };
  },

  /** The forced first change: what the card asks for once the password was accepted (ADR #561). */
  async forcedChange(params) {
    const env = await boot(params);
    const q = (selector) => env.document.querySelector(selector);
    const type = async (selector, value) => {
      const node = q(selector);
      node.value = value;
      node.dispatchEvent(new env.DomEvent("input"));
      await settle(env);
    };
    const submit = async () => { q("form.login-card").dispatchEvent(new env.DomEvent("submit")); await settle(env); };
    await type("#lu", params.username);
    await type("#lp", params.password);
    await submit();
    const out = {
      asksAgain: Boolean(q("#lu") || q("#lp")),
      who: q(".login-who")?.textContent.replace(/\s+/g, " ").trim() ?? null,
      fields: ["#lp2", "#lp3", "#le"].map((id) => Boolean(q(id))),
    };
    await type("#lp2", params.next);
    await type("#lp3", params.next);
    await type("#le", params.email);
    await submit();
    return {
      ...out,
      posts: env.network.requests.filter((r) => r.method === "POST").map((r) => r.body),
      proof: proofOf(env),
    };
  },

  /**
   * Add a proxy broker through the wizard, then read what its screen gives to copy (ADR #562): the
   * command under each tab, and the same after another address is typed into it.
   */
  async proxyBroker(params) {
    const env = await boot(params);
    const q = (selector) => env.document.querySelector(selector);
    const all = (selector) => env.document.querySelectorAll(selector);
    const type = async (selector, value) => {
      const node = q(selector);
      node.value = value;
      node.dispatchEvent(new env.DomEvent("input"));
      await settle(env);
    };
    const press = async (node) => { node.dispatchEvent(new env.DomEvent("click")); await settle(env); };
    env.navigate("#/brokers");
    await settle(env);
    await press(buttonIn(env.document.getElementById("root"), "Add a broker"));
    await press(all(".brk-mode")[1]);
    await type(".brk-form input", params.name);
    await press(q(".brk-nav .primary"));
    const commands = {};
    for (const tab of all(".px-install .access-tab")) {
      await press(tab);
      commands[tab.textContent.trim()] = q(".px-cmd")?.textContent ?? null;
    }
    await press(all(".px-install .access-tab")[0]);
    const typed = {};
    for (const address of params.addresses ?? []) {
      await type(".px-server input", address);
      typed[address] = { command: q(".px-cmd")?.textContent ?? null,
        said: q(".px-install .err")?.textContent.trim() ?? q(".px-install .px-warn")?.textContent.trim() ?? null };
    }
    return { commands, typed, path: q(".px-path")?.textContent.replace(/\s+/g, " ").trim() ?? null, proof: proofOf(env) };
  },

  async judge(params) {
    const env = await boot(params);
    env.navigate(params.navigate ?? "#/promotion");
    await settle(env);
    const blocks = env.document.querySelectorAll(".judge-block").map((block) => ({
      dataset: block.querySelector(".dataset-chip")?.textContent.trim() ?? null,
      heading: block.querySelector("h3")?.textContent.trim() ?? null,
      charts: block.querySelectorAll(".chart-block").map((c) => ({
        title: c.querySelector(".chart-title")?.textContent.trim() ?? null,
        caption: c.querySelector(".chart-caption")?.textContent.trim() ?? null,
        drawn: c.querySelectorAll(".chart").length > 0,
      })),
      tiles: block.querySelectorAll(".versus").map((t) => t.textContent.trim()),
      notes: block.querySelectorAll(".judge-caption").map((n) => n.textContent.trim()),
    }));
    return {
      blocks,
      dump: dumpTree(env.document.getElementById("root")).join("\n"),
      proof: proofOf(env),
    };
  },

  /**
   * Navigate to each fragment in turn and report what happened — including whether a request was
   * issued. **This is the F53 scenario**: it is what a deep link or a bookmark does, and it is the
   * thing v0.12.0's UI had no defence against except a `TypeError`.
   */
  async navigateTo(params) {
    const env = await boot(params);
    const outcomes = {};
    for (const fragment of params.fragments ?? []) {
      const before = env.network.requests.length;
      let error = null;
      const seen = rejections.length;
      try { env.navigate(fragment); await settle(env); }
      catch (raised) { error = `${raised.constructor.name}: ${raised.message}`; }
      const raised = rejections.slice(seen);
      outcomes[fragment] = {
        activeView: env.document.querySelector(".view")?.dataset.view ?? null,
        refused: env.document.querySelectorAll(".state-refused").length > 0,
        unknown: env.document.querySelectorAll(".state-empty h3")
          .some((h) => h.textContent === "No such screen"),
        // The whole point: what did resolving this address ASK THE SERVER FOR?
        paths: env.network.requests.slice(before).map((r) => `${r.method} ${r.path}`),
        // v0.12.0's mechanism was an exception. If one appears here, the repair has regressed.
        threw: error ?? (raised.length ? `${raised[0].constructor.name}: ${raised[0].message}` : null),
        heading: env.document.querySelector(".work-heading h1")?.textContent ?? null,
      };
    }
    return { outcomes, requestPaths: env.network.requests.map((r) => `${r.method} ${r.path}`), proof: proofOf(env) };
  },

  /**
   * Expand a card and read "Why these were grouped" — before and after opening the detail.
   *
   * v0.15.3 (V.6, #245): the section used to render `links.slice(0, 30)` unconditionally. It now
   * renders a summary computed from EVERY link, with the per-link decomposition behind one
   * interaction and **complete** when opened. Both halves are measured here, because principle 2
   * — the per-term contributions are reachable — is what this screen exists for and truncation is
   * the way it silently stops being true.
   *
   * v0.20.0: the section itself is the disclosure, and the closed state carries the **verdict**
   * — the band, in a sentence, on the toggle. So `closedVerdict` and `band` are read before the
   * press and everything else after it, which is the same two halves at a different seam.
   */
  async whyGrouped(params) {
    const env = await boot(params);
    env.navigate("#/situations");
    await settle(env);
    cardFor(env, params.sid).toggle.dispatchEvent(new env.DomEvent("click"));
    await settle(env);

    const why = () => cardFor(env, params.sid).detail.querySelector(".why");
    const rows = () => why().querySelectorAll(".linkrow");
    const read = () => ({
      rowCount: rows().length,
      // Scoped to `.linkrow`: the summary's per-term MEANS carry `.term-num` too (deliberately —
      // same rule, a bar is never alone), and counting both would conflate the two claims.
      termNumbers: why().querySelectorAll(".linkrow .term-num").map((n) => n.textContent.trim()),
      summaryText: (why().querySelector(".soundness")?.textContent ?? "")
        .replace(/\s+/g, " ").trim(),
      // `className`, not `classList`: this DOM's classList is not iterable, and reaching for one
      // that is would be testing the harness rather than the console.
      //
      // Read off the TOGGLE, which carries the band whether the section is open or shut. The
      // band is the one fact an operator needs before deciding, so it may not be behind the
      // press; the `.soundness` div carries the same class and is only there once opened.
      band: String(why().querySelector(".why-toggle")?.className ?? "")
        .split(/\s+/).find((c) => c.startsWith("soundness-")) ?? null,
      verdict: why().querySelector(".why-verdict")?.textContent.trim() ?? null,
      means: why().querySelectorAll(".term-mean-label").map((n) => n.textContent.trim()),
    });

    const closed = read();
    const toggle = why().querySelector(".why-toggle");
    if (!toggle) throw new Error("the grouping section has no disclosure");
    toggle.dispatchEvent(new env.DomEvent("click"));
    await settle(env);
    const opened = read();

    return {
      closed,
      opened,
      toggleLabel: toggle.textContent.replace(/\s+/g, " ").trim(),
      expandedAttr: why().querySelector(".why-toggle").getAttribute("aria-expanded"),
      proof: proofOf(env),
    };
  },

  /**
   * Expand a card, tick the members named by `mark` (indices into the alarm list), click Split.
   * Invariant 2 reads `feedbackBody`.
   */
  async partialSplit(params) {
    const env = await boot(params);
    env.navigate("#/situations");
    await settle(env);
    cardFor(env, params.sid).toggle.dispatchEvent(new env.DomEvent("click"));
    await settle(env);

    const detail = cardFor(env, params.sid).detail;
    // v0.16.0: `input` alone no longer means "a member checkbox". The card also carries the
    // confidence range, two situation-id number fields and the name text field, so the selector
    // says which inputs it means rather than relying on the card having only one kind.
    //
    // v0.16.4: **and it says which part of the table it means.** The mark column's header now
    // carries a select-all, so `input[type="checkbox"]` inside the card includes one control that
    // is not a member — and taking it as index 0 shifted every mark by one row, which is exactly
    // the shape invariant 2 exists to refuse. `tbody` is the rows.
    const boxes = detail.querySelectorAll('tbody input[type="checkbox"]');
    for (const index of params.mark ?? []) {
      const box = boxes[index];
      if (!box) throw new Error(`no member checkbox at index ${index} (${boxes.length} rendered)`);
      box.checked = true;
      box.dispatchEvent(new env.DomEvent("change"));
      await settle(env);
    }
    // ADR #489: the split verdict is gone from the card. The marked members' own gesture is
    // *Move N selected -> A new situation* (ADR #588), which sends exactly the marked ids.
    let moveOffered = null;
    if (params.button) {
      buttonIn(cardFor(env, params.sid).detail, params.button).dispatchEvent(new env.DomEvent("click"));
    } else {
      const actions = cardFor(env, params.sid).detail.querySelectorAll(".restructure button");
      if (!actions.length) throw new Error('no button starting "Move": the card offers no restructuring');
      const mover = actions.find((b) => b.textContent.trim().startsWith("Move"));
      moveOffered = Boolean(mover);
      if (mover) {
        mover.dispatchEvent(new env.DomEvent("click"));
        await settle(env);
        await pickAndGo(env, cardFor(env, params.sid).detail, (row) => row.getAttribute("data-kind") === "split");
      }
    }
    await settle(env);

    const post = env.network.requests.find((r) => r.method === "POST" && r.path.includes("/feedback"));
    const split = env.network.requests.find((r) => r.method === "POST" && r.path.endsWith("/split"));
    return {
      checkboxCount: boxes.length,
      moveOffered,
      feedbackPath: post?.path ?? null,
      feedbackBody: post?.body ?? null,
      splitPath: split?.path ?? null,
      splitBody: split?.body ?? null,
      requests: requests(env),
      proof: proofOf(env),
    };
  },

  /**
   * Expand a card and read back every severity pill the members table rendered.
   *
   * v0.16.2. The accessibility rule `format.js` has documented since v0.13.0 is that a severity
   * carries a colour AND a glyph AND its text; this is what makes it checkable at the DOM rather
   * than in prose. The caller doctors the captured payload so every band is on screen at once —
   * a real corpus resolves no severity at all, which is a fact about the corpus and not a reason
   * to leave four of the five bands unrendered by any test.
   */
  async severityBands(params) {
    const env = await boot(params);
    env.navigate("#/situations");
    await settle(env);
    cardFor(env, params.sid).toggle.dispatchEvent(new env.DomEvent("click"));
    await settle(env);
    const cells = [...cardFor(env, params.sid).detail.querySelectorAll("td.sev")];
    return {
      cells: cells.map((td) => {
        const pill = td.querySelector(".sev-pill");
        return {
          classes: pill ? (pill.getAttribute("class") ?? "") : "",
          glyph: pill ? (pill.querySelector(".sev-glyph")?.getAttribute("data-level") ?? "") : "",
          text: pill ? (pill.querySelector(".sev-text")?.textContent ?? "") : "",
          // The whole cell's text, so a pill that dropped its word but kept a `title=` is not
          // mistaken for one that renders it: a tooltip is not a rendering.
          cellText: td.textContent.replace(/\s+/g, " ").trim(),
        };
      }),
      proof: proofOf(env),
    };
  },

  /**
   * Follow a sequence of situation permalinks and report which card is open after each (F108).
   *
   * v0.16.4. A hash change **inside** the Situations screen is a same-document navigation, so the
   * component is not remounted and `componentDidMount`'s deep link is never read again. Measured
   * in a browser: the address bar said `#/situations/41` while the card for 38 was the one still
   * open. This drives the address the way the router does rather than the way a page load does,
   * which is the only difference between the case that worked and the case that did not.
   */
  async permalink(params) {
    const env = await boot(params);
    const steps = [];
    for (const fragment of params.fragments ?? []) {
      env.navigate(fragment);
      await settle(env);
      steps.push({
        fragment,
        hash: env.location?.hash ?? null,
        expanded: env.document.querySelectorAll(".sit.expanded").map((c) => c.dataset.sid),
        cards: env.document.querySelectorAll(".sit").map((c) => c.dataset.sid),
      });
    }
    return { steps, proof: proofOf(env) };
  },

  /**
   * The bell's lines put away: one ×, then *Clear all* (ADR #589). `notices` is what the server
   * answers after each, so the panel redraws from it as it does live.
   */
  async bell(params) {
    const env = await boot(params);
    const all = (sel) => env.document.querySelectorAll(sel);
    const press = async (node) => { node.dispatchEvent(new env.DomEvent("click")); await settle(env); };
    const read = () => ({
      label: all('button[aria-controls="noticePanel"]')[0].getAttribute("aria-label"),
      lines: all("#noticePanel .notes .note-text b").map((n) => n.textContent.trim()),
      hidden: all("#noticePanel .notes-hidden").map((n) => n.textContent.trim()),
    });
    await press(all('button[aria-controls="noticePanel"]')[0]);
    const out = { open: read() };
    const from = env.network.requests.length;
    env.network.routes["/api/notices"] = params.notices[0];
    env.network.routes["/api/me/mentions"] = { status: 200, json: { mentions: [], unread: 0 } };
    await press(all("#noticePanel .note-x")[0]);
    out.one = read();
    env.network.routes["/api/notices"] = params.notices[1];
    await press(all("#noticePanel .notice-all")[0]);
    out.none = read();
    return { ...out, proof: proofOf(env),
      sent: env.network.requests.slice(from).filter((r) => r.method === "POST").map((r) => ({ path: r.path, body: r.body })) };
  },

  /**
   * The top bar's two disclosures, and the sidebar's two states (v0.16.4, #288-#290).
   *
   * Opens each panel, reads what it holds, closes it with Escape, and toggles the sidebar — all
   * through the events a browser raises, because every one of these is a control whose *state* is
   * the thing under test and none of them is visible in the markup at rest.
   */
  async shellControls(params) {
    const env = await boot(params);
    const q = (sel) => env.document.querySelector(sel);
    const read = (id) => {
      const panel = env.document.getElementById(id);
      return {
        open: panel ? !panel.hasAttribute("hidden") : null,
        label: panel?.getAttribute("aria-label") ?? null,
        text: panel?.textContent.replace(/\s+/g, " ").trim() ?? null,
        links: (panel?.querySelectorAll("a") ?? []).map((a) => a.getAttribute("href")),
        items: (panel?.querySelectorAll(".note-text b") ?? [])
          .map((n) => n.textContent.replace(/\s+/g, " ").trim()),
        dismiss: (panel?.querySelectorAll(".note-x") ?? []).map((b) => b.getAttribute("aria-label")),
        // The health panel's row LABELS: what it claims to measure, as distinct from the prose
        // beside them saying what it cannot. v0.16.5 turned the `<dl>` into `.meter` blocks, so
        // the label moved from a `<dt>` to `.meter-name`; both are read, because the correlation
        // counters kept their old shape in the secondary line.
        figures: [
          ...(panel?.querySelectorAll("dt") ?? []),
          ...(panel?.querySelectorAll(".meter-name") ?? []),
        ].map((d) => d.textContent.trim()),
        // What each meter actually renders: the percentage as shown and the detail beside it. A
        // metric the host will not give up must read `—` here and never `0%` (DECISIONS #289).
        meters: (panel?.querySelectorAll(".meter") ?? []).map((m) => ({
          name: m.querySelector(".meter-name")?.textContent.trim() ?? null,
          pct: m.querySelector(".meter-pct")?.textContent.trim() ?? null,
          detail: m.querySelector(".meter-detail")?.textContent.trim() ?? null,
          bar: m.querySelector(".meter-fill")?.getAttribute("style") ?? null,
          aria: m.querySelector(".meter-bar")?.getAttribute("aria-label") ?? null,
          // One polyline per unbroken run of readings: a gap must SPLIT the line rather than be
          // drawn through, so the count is the assertion and not just the presence of an svg.
          runs: m.querySelectorAll("polyline").length,
        })),
        // The dismiss v0.16.5 added. Escape, a second press and a click outside all worked before
        // and none of them was visible.
        closers: (panel?.querySelectorAll(".disclosure-close") ?? [])
          .map((b) => b.getAttribute("aria-label")),
      };
    };
    const press = async (sel) => {
      const node = q(sel);
      if (!node) throw new Error(`no control matching ${sel}`);
      node.dispatchEvent(new env.DomEvent("click"));
      await settle(env);
    };

    const out = { chips: env.document.querySelectorAll(".chip").length };
    out.bellClosed = read("noticePanel");
    await press('button[aria-controls="noticePanel"]');
    out.bellOpen = read("noticePanel");
    // A second press closes it. Escape does too — `notices.js` registers a document `keydown`
    // listener for it — and that path is driven in the browser rather than here, because this
    // harness's document has no key-event dispatch and a test that pretended otherwise would be
    // measuring the harness.
    await press('button[aria-controls="noticePanel"]');
    out.bellReclosed = read("noticePanel");

    await press('button[aria-controls="healthPanel"]');
    out.healthOpen = read("healthPanel");
    // Opening the health control is a click OUTSIDE the bell, so the bell must have closed with
    // it: two panels stacked on one another is a state neither of them can be dismissed from.
    out.bellAfterHealth = read("noticePanel");

    // Following a warning's link closes the panel. Found in the live pass: the click is *inside*
    // the disclosure, so the outside-click rule kept it open and it hung over the screen it had
    // just navigated to.
    await press('button[aria-controls="noticePanel"]');
    const link = env.document.querySelector("#noticePanel a[href]");
    if (link) {
      link.dispatchEvent(new env.DomEvent("click"));
      await settle(env);
      out.bellAfterLink = read("noticePanel");
      out.linkHref = link.getAttribute("href");
    }

    const navItems = () => env.document.querySelectorAll(".nav-item").map((a) => {
      const label = a.querySelector(".nav-label");
      return {
        label: a.getAttribute("aria-label"),
        text: label?.textContent ?? null,
        // HOW the label is hidden, which is the whole difference between a screen-reader operator
        // being able to use a collapsed rail and not. `.visually-hidden` clips; `display: none`
        // removes it from the tree, and no test here has a layout engine to tell them apart —
        // so the technique is a class in the DOM rather than a rule in a stylesheet.
        clipped: (label?.getAttribute("class") ?? "").split(/\s+/).includes("visually-hidden"),
      };
    });
    out.navExpanded = { items: navItems(), shell: q("#app")?.getAttribute("class") };
    await press("button.nav-toggle");
    out.navCollapsed = {
      items: navItems(),
      shell: q("#app")?.getAttribute("class"),
      cookie: String(env.document.cookie ?? ""),
      expandedAttr: q("button.nav-toggle")?.getAttribute("aria-expanded"),
    };
    await press("button.nav-toggle");
    out.navReexpanded = { shell: q("#app")?.getAttribute("class") };
    return { ...out, proof: proofOf(env) };
  },

  /**
   * Expand a card and report **what an operator can do on it** (v0.16.4, DECISIONS #291).
   *
   * Not what it displays: which controls are on the page, whether the judged disclosure is closed
   * over them, and — when `params.adjust` — the same list again after it is opened. The caller
   * doctors `events` to put the situation in each of the states the decision names, because a
   * corpus replay makes no gestures and would leave three of the four unreachable.
   */
  async actionSurface(params) {
    // Reached by its PERMALINK rather than by the list plus a click: this screen opens on the New
    // tab (DECISIONS #254), so a situation in any other state is not in the list to click on, and
    // the permalink pins it there (F97's repair, doing exactly the job it was built for).
    const env = await boot({ ...params, hash: `#/situations/${params.sid}` });
    await settle(env);
    const read = () => {
      const detail = cardFor(env, params.sid).detail;
      return {
        judged: detail.querySelector(".judged-note")?.textContent.replace(/\s+/g, " ").trim() ?? null,
        adjust: Boolean(detail.querySelector(".judged button")),
        grouping: detail.querySelectorAll(".fb button").map((b) => b.textContent.trim()),
        // The promote is in the same decision bar as `.fb` since v0.20.0 and is NOT in `.fb`,
        // which is deliberate: `.fb` is the controls the judged disclosure folds, and a promote
        // asserts nothing about the grouping. Reported separately for the same reason.
        promote: Boolean(detail.querySelector(".decide .promote")),
        restructure: Boolean(detail.querySelector(".restructure")),
        nameField: Boolean(detail.querySelector("#lcName")),
        marks: detail.querySelectorAll('tbody input[type="checkbox"]').length,
        selectAll: Boolean(detail.querySelector('thead input[type="checkbox"]')),
        clears: detail.querySelectorAll("button.row-clear").length,
        // Three per member row, wherever the row puts them. v0.16.4 collapsed them into one
        // actions cell and this counted `.row-actions .declare-open`; v0.20.0 put each opener
        // around the value it declares, so the cell is no longer where they live. What the
        // assertion is about — that every member offers all three — did not change.
        declares: detail.querySelectorAll("tbody .declare-open").length,
      };
    };
    const before = read();
    let after = null;
    if (params.adjust && before.adjust) {
      cardFor(env, params.sid).detail.querySelector(".judged button")
        .dispatchEvent(new env.DomEvent("click"));
      await settle(env);
      after = read();
    }
    return { before, after, proof: proofOf(env) };
  },

  /**
   * Tick members, open the window, pick the first situation in it, and report what was
   * sent (ADRs #436, #588). `params.count` members are ticked from the top; `"all"` ticks the
   * header. The caller routes the POST it expects, so the card sees the server's answer.
   */
  async restructure(params) {
    const env = await boot({ ...params, hash: `#/situations/${params.sid}` });
    await settle(env);
    const detail = () => cardFor(env, params.sid).detail;
    if (params.count === "all") {
      const header = detail().querySelector('thead input[type="checkbox"]');
      header.checked = true;
      header.dispatchEvent(new env.DomEvent("change"));
    } else {
      // One tick at a time, settled between, as a person ticks them: the card's mark set is
      // component state, and two changes in one tick would both start from the same set.
      for (let i = 0; i < params.count; i += 1) {
        const box = detail().querySelectorAll('tbody input[type="checkbox"]')[i];
        box.checked = true;
        box.dispatchEvent(new env.DomEvent("change"));
        await settle(env);
      }
    }
    await settle(env);
    const opener = detail().querySelector(".restructure button");
    const label = opener?.textContent.replace(/\s+/g, " ").trim() ?? null;
    opener.dispatchEvent(new env.DomEvent("click"));
    await settle(env);
    const offered = detail().querySelectorAll(".pick")
      .map((row) => row.textContent.replace(/\s+/g, " ").trim());
    const before = detail().querySelector(".modal .primary").hasAttribute("disabled");
    const result = await pickAndGo(env, detail(), (row) => row.getAttribute("data-kind") !== "split");
    return {
      label,
      offered,
      waits: before,
      result,
      sent: env.network.requests.filter((r) => r.method === "POST")
        .map((r) => ({ path: r.path, body: r.body })),
      hash: env.location.hash,
      proof: proofOf(env),
    };
  },

  /**
   * Tick the mark column's header and report what the split then sends (v0.16.4).
   *
   * One corpus situation holds 1 051 members; a partial split over it is not a gesture anybody
   * completes one checkbox at a time. The assertion that matters is not that boxes appear ticked
   * — it is that the ids in the request are **exactly** the membership, which is invariant 2's
   * contract reached through a new control.
   */
  async markAll(params) {
    const env = await boot(params);
    env.navigate("#/situations");
    await settle(env);
    cardFor(env, params.sid).toggle.dispatchEvent(new env.DomEvent("click"));
    await settle(env);
    const header = cardFor(env, params.sid).detail.querySelector('thead input[type="checkbox"]');
    if (!header) throw new Error("the mark column's header carries no select-all");
    header.checked = true;
    header.dispatchEvent(new env.DomEvent("change"));
    await settle(env);
    const ticked = cardFor(env, params.sid).detail
      .querySelectorAll('tbody input[type="checkbox"]').filter((b) => b.checked).length;

    // ADR #489: every member ticked offers the merge of this situation into another.
    const opener = cardFor(env, params.sid).detail.querySelector(".restructure button");
    const offered = opener?.textContent.replace(/\s+/g, " ").trim() ?? null;

    // …and untick, because a control that only goes one way is half a control.
    const header2 = cardFor(env, params.sid).detail.querySelector('thead input[type="checkbox"]');
    header2.checked = false;
    header2.dispatchEvent(new env.DomEvent("change"));
    await settle(env);
    const afterUntick = cardFor(env, params.sid).detail
      .querySelectorAll('tbody input[type="checkbox"]').filter((b) => b.checked).length;
    const afterOffered = cardFor(env, params.sid).detail.querySelectorAll(".restructure button")
      .map((b) => b.textContent.replace(/\s+/g, " ").trim());
    // ADR #588: a long membership is drawn some rows at a time, and asked for.
    const drawn = [];
    for (;;) {
      drawn.push(cardFor(env, params.sid).detail.querySelectorAll('tbody input[type="checkbox"]').length);
      const more = cardFor(env, params.sid).detail.querySelectorAll(".more-rows button");
      if (!more.length) break;
      more[drawn.length === 1 ? 0 : 1].dispatchEvent(new env.DomEvent("click"));
      await settle(env);
    }

    return {
      ticked,
      afterUntick,
      offered,
      afterOffered,
      drawn,
      proof: proofOf(env),
    };
  },

  /**
   * Expand a card and read the gesture history **as text** (v0.16.4, Bug 2).
   *
   * The maintainer reported that `admin2` became `admin3`. Nobody renamed anything: the row
   * rendered `by admin` and the age with nothing between them, so `admin` + `2m` read as a name
   * with a counter after it. The layout half of the repair is a flex context this harness has no
   * way to see — it has no layout engine — and the **text** half is exactly what it can see, which
   * is why the repair has two halves and this scenario asserts one of them.
   *
   * The caller doctors the captured detail payload to carry events, for the reason
   * `severityBands` doctors severities: a fresh corpus replay makes no gestures, so a history
   * panel is unreachable on real data and would be untested by anything.
   */
  async history(params) {
    const env = await boot(params);
    env.navigate("#/situations");
    await settle(env);
    cardFor(env, params.sid).toggle.dispatchEvent(new env.DomEvent("click"));
    await settle(env);
    const list = cardFor(env, params.sid).detail.querySelector(".history-list");
    return {
      present: Boolean(list),
      // Raw, NOT whitespace-collapsed: whether the runs are separated at all is the whole
      // question, and `replace(/\s+/g, " ")` would erase the difference being measured.
      lines: (list?.querySelectorAll("li") ?? []).map((li) => li.textContent),
      ages: (list?.querySelectorAll(".age") ?? []).map((s) => s.textContent),
      proof: proofOf(env),
    };
  },

  /**
   * Make one declaration from a member row, and report what the click actually sent.
   *
   * v0.16.3. `params.control` is `"ne"`, `"class"` or `"severity"`; `params.row` is the member
   * index; `params.value` is what the operator types or selects. The scenario opens the editor,
   * sets the value, presses Save — and, when the disagreement warning appears, either presses the
   * button again (`params.anyway`) or presses Cancel.
   *
   * **Why the warning is driven here and not asserted in prose**: it is an element on the page
   * precisely so this is possible. A `globalThis.confirm()` would be invisible to this harness,
   * which is how eight consecutive releases shipped a console defect no test could see.
   */
  async declare(params) {
    const env = await boot(params);
    env.navigate("#/situations");
    await settle(env);
    cardFor(env, params.sid).toggle.dispatchEvent(new env.DomEvent("click"));
    await settle(env);

    const column = { ne: 0, class: 1, severity: 2 };
    const rowNode = cardFor(env, params.sid).detail.querySelectorAll("tbody tr")[params.row ?? 0];
    if (!rowNode) throw new Error(`no member row at index ${params.row ?? 0}`);
    const openers = rowNode.querySelectorAll("button.declare-open");
    const opener = openers[column[params.control]];
    if (!opener) {
      throw new Error(
        `no declaration control for ${params.control} (saw ${openers.length} on the row)`,
      );
    }
    const openerLabel = opener.textContent.trim();
    // **All three, and the headers above them** (v0.20.0). Each opener is now the value it
    // declares, in the column whose header names it, so "can an operator tell these three apart"
    // is answered by the labels being distinct and the headers naming the three things — not by
    // a noun inside the button, which is what v0.16.4's three-in-one-cell shape needed.
    const openerLabels = openers.map((b) => b.textContent.replace(/\s+/g, " ").trim());
    const headers = cardFor(env, params.sid).detail
      .querySelectorAll("thead th").map((th) => th.textContent.trim());
    opener.dispatchEvent(new env.DomEvent("click"));
    await settle(env);

    const form = rowNode.querySelector("form.declare");
    if (!form) throw new Error("the declaration editor did not open");
    // `Clear` appears only when a declaration is in force. Reported rather than asserted, because
    // the two arms of that rule are two different fixtures and the test owns the comparison.
    const clearOffered = form.querySelectorAll("button")
      .some((b) => b.textContent.trim().startsWith("Clear"));
    // The harness DOM takes one simple selector at a time — deliberately, so an unrecognised
    // one cannot match nothing quietly. Two queries rather than a comma group.
    const field = form.querySelector("input") ?? form.querySelector("select");
    field.value = params.value;
    field.dispatchEvent(new env.DomEvent("input"));
    field.dispatchEvent(new env.DomEvent("change"));
    await settle(env);

    // The editor is a `<form onSubmit=…>` and its Save is `type="submit"`, so the gesture is a
    // submit rather than a click: this DOM does not synthesise one from the other, deliberately —
    // an implicit submit is browser behaviour and pretending to have it would be a fiction the
    // harness told the test. The button's label is still read, because it is what the operator
    // sees change when the confirmation appears.
    const saveLabel = buttonIn(form, "Save").textContent.trim();
    form.dispatchEvent(new env.DomEvent("submit"));
    await settle(env);

    // The warning, if it appeared. `warned` is what the interruption rule is measured by.
    const warnNode = rowNode.querySelector(".declare-warn");
    const warned = Boolean(warnNode);
    let confirmLabel = null;
    if (warned) {
      const live = rowNode.querySelector("form.declare");
      confirmLabel = buttonIn(live, "Declare anyway").textContent.trim();
      if (params.anyway) {
        live.dispatchEvent(new env.DomEvent("submit"));
      } else {
        buttonIn(live, "Cancel").dispatchEvent(new env.DomEvent("click"));
      }
      await settle(env);
    }

    const posts = env.network.requests.filter(
      (r) => r.method === "POST" && r.path === "/api/labels",
    );
    const deletes = env.network.requests.filter(
      (r) => r.method === "DELETE" && r.path.startsWith("/api/labels/"),
    );
    return {
      openerLabel,
      openerLabels,
      headers,
      clearOffered,
      saveLabel,
      confirmLabel,
      warned,
      warnText: warnNode ? warnNode.textContent.replace(/\s+/g, " ").trim() : null,
      posts: posts.map((r) => r.body),
      deletePaths: deletes.map((r) => r.path),
      requests: requests(env),
      proof: proofOf(env),
    };
  },

  /**
   * Withdraw a declaration that is already in force: open the editor and press `Clear`.
   *
   * **A declaration that cannot be undone is a declaration nobody will make**, so the revert is
   * driven rather than described.
   */
  async withdraw(params) {
    const env = await boot(params);
    env.navigate("#/situations");
    await settle(env);
    cardFor(env, params.sid).toggle.dispatchEvent(new env.DomEvent("click"));
    await settle(env);
    const column = { ne: 0, class: 1, severity: 2 };
    const rowNode = cardFor(env, params.sid).detail.querySelectorAll("tbody tr")[params.row ?? 0];
    const openers = rowNode.querySelectorAll("button.declare-open");
    const opener = openers[column[params.control]];
    if (!opener) {
      throw new Error(
        `no declaration control for ${params.control} (saw ${openers.length} on the row)`,
      );
    }
    const openerLabel = opener.textContent.replace(/\s+/g, " ").trim();
    opener.dispatchEvent(new env.DomEvent("click"));
    await settle(env);
    const form = rowNode.querySelector("form.declare");
    buttonIn(form, "Clear").dispatchEvent(new env.DomEvent("click"));
    await settle(env);
    return {
      openerLabel,
      deletePaths: env.network.requests
        .filter((r) => r.method === "DELETE")
        .map((r) => r.path),
      posts: env.network.requests.filter((r) => r.method === "POST").map((r) => r.path),
      requests: requests(env),
      proof: proofOf(env),
    };
  },

  /**
   * The v0.7.5 defect, re-created as an observation: hold the Split button the operator is
   * aiming at, let a server-sent update arrive, and only then click it.
   */
  async sseDuringGesture(params) {
    const env = await boot(params);
    env.navigate("#/situations");
    await settle(env);
    cardFor(env, params.sid).toggle.dispatchEvent(new env.DomEvent("click"));
    await settle(env);

    const detailBefore = cardFor(env, params.sid).detail;
    // ADR #489: the button held is Confirm grouping — the split verdict is gone from the card.
    const splitBefore = verdictButton(detailBefore, "confirm");
    // v0.16.4: `tbody`, and the same correction as `partialSplit` above — the mark column's
    // header now carries a select-all, so a card-wide `input` scan takes a control that is not a
    // member as index 0 and every mark lands one row late.
    const boxes = detailBefore.querySelectorAll('tbody input[type="checkbox"]');
    for (const index of params.mark ?? []) {
      boxes[index].checked = true;
      boxes[index].dispatchEvent(new env.DomEvent("change"));
      await settle(env);
    }

    // The update lands mid-gesture: the operator has ticked boxes but not yet clicked.
    const source = env.eventSources[0];
    if (!source) throw new Error("the UI opened no EventSource; the SSE path is not under test");
    source.emit("update", params.update);
    await settle(env);

    const detailAfter = cardFor(env, params.sid).detail;
    const stillConnected = splitBefore.isConnected;
    // The marker is read while the card is held: the Confirm below re-reads the card (ADR #506),
    // which ends the hold — the operator asked for what they changed.
    const heldWhileGesturing = cardFor(env, params.sid).card.textContent.includes("held while open");
    const readsBefore = env.network.requests.filter((r) => r.method === "GET" &&
      r.path === `/api/situations/${params.sid}`).length;
    splitBefore.dispatchEvent(new env.DomEvent("click"));
    await settle(env);

    const post = env.network.requests.find((r) => r.method === "POST" && r.path.includes("/feedback"));
    return {
      sameDetailNode: detailBefore === detailAfter,
      buttonStillConnected: stillConnected,
      detailStillConnected: detailAfter.isConnected,
      heldMarkerPresent: heldWhileGesturing,
      heldAfterConfirm: cardFor(env, params.sid).card.textContent.includes("held while open"),
      rereadAfterConfirm: env.network.requests.filter((r) => r.method === "GET" &&
        r.path === `/api/situations/${params.sid}`).length > readsBefore,
      feedbackPath: post?.path ?? null,
      feedbackBody: post?.body ?? null,
      requests: requests(env),
      proof: proofOf(env),
    };
  },

  /** Drive hostile strings through every render path a card reaches. Invariant 4 reads this. */
  async hostilePayload(params) {
    const hostile = params.hostile;
    if (!hostile) throw new Error("hostilePayload needs the `hostile` string the fixture labelled with");
    const steps = [
      (env) => env.navigate("#/situations"),
      (env) => cardFor(env, params.sid).toggle.dispatchEvent(new env.DomEvent("click")),
      (env) => env.navigate("#/entities"),
      (env) => env.navigate("#/classes"),
    ];

    /* **The control is the same walk over benign text** (v0.22.0). Until this release the census
     * was compared with the Overview at boot, which carried every element any later screen drew —
     * until the Trap catalogue gained a real `<form>` (search, go-to-OID) and that comparison
     * reported a form "introduced" by a payload that had built nothing. Each step is now compared
     * with the SAME step over the unlabelled capture, so a screen's own structure cancels and only
     * what the payload built remains. Without `benign` it falls back to the boot census. */
    const benignTags = [];
    if (params.benign) {
      const control = await boot({ ...params, routes: params.benign });
      for (const step of steps) {
        step(control);
        await settle(control);
        benignTags.push(census(control.document).tags);
      }
    }

    const env = await boot(params);
    const baseline = census(env.document);

    /* Census after EVERY step and accumulate.
     *
     * v0.12.0's panels were shown and hidden, so a payload rendered on one stayed in the document
     * while the next was opened and a single census at the end saw everything. v0.13.0 UNMOUNTS
     * the screen it leaves, so the same census reported zero — not because the payload was safe
     * but because it was gone. That zero would have satisfied every "no dangerous element"
     * assertion in the file while the control that catches exactly this ("did the payload reach
     * the DOM at all?") was the only thing that failed. It did fail, which is why this is a sum.
     */
    let textHits = 0;
    let attrHits = 0;
    const introduced = {};
    const tagsSeen = new Set();
    const record = (index) => {
      const now = census(env.document);
      const against = benignTags[index] ?? baseline.tags;
      textHits += now.texts.filter((t) => t.includes(hostile)).length;
      attrHits += now.attrs.filter((a) => a.includes(hostile)).length;
      for (const [tag, count] of Object.entries(now.tags)) {
        tagsSeen.add(tag);
        const delta = count - Math.max(against[tag] ?? 0, baseline.tags[tag] ?? 0);
        if (delta > 0 && DANGEROUS.has(tag)) {
          introduced[tag] = Math.max(introduced[tag] ?? 0, delta);
        }
      }
    };

    for (const [index, step] of steps.entries()) {
      step(env);
      await settle(env);
      record(index);
    }

    return {
      hostile,
      dangerousElementsIntroduced: introduced,
      payloadInTextNodes: textHits,
      payloadInAttributeValues: attrHits,
      elementTagsAfter: [...tagsSeen].sort(),
      requests: requests(env),
      proof: proofOf(env),
    };
  },

  /**
   * Boot at a capability set, visit every view the UI offers, and report every request.
   * Invariant 5 reads this; its control is the same scenario at admin.
   */
  async capabilityRequests(params) {
    const env = await boot(params);
    const bootRequests = env.network.requests.map((r) => `${r.method} ${r.path}`);
    const offered = env.document.querySelectorAll("#nav a").map((a) => a.getAttribute("href"));
    const perView = {};
    for (const viewId of params.visit ?? []) {
      const before = env.network.requests.length;
      env.navigate(`#/${viewId}`);
      await settle(env);
      perView[viewId] = {
        // "the view was not offered in navigation" is the finding, not an error.
        offered: offered.includes(`#/${viewId}`),
        refused: env.document.querySelectorAll(".state-refused").length > 0,
        activeView: env.document.querySelector(".view")?.dataset.view ?? null,
        paths: env.network.requests.slice(before).map((r) => `${r.method} ${r.path}`),
      };
    }
    return {
      ...view(env),
      viewsOffered: offered,
      bootRequests,
      perView,
      requestPaths: env.network.requests.map((r) => `${r.method} ${r.path}`),
      requests: requests(env),
      proof: proofOf(env),
    };
  },

  /** Walk the sidebar with the keyboard alone, and report where focus went. */
  async keyboard(params) {
    const env = await boot(params);
    const nav = env.document.getElementById("nav");
    const items = () => env.document.querySelectorAll("#nav a");
    const tabIndexes = () => items().map((a) => a.getAttribute("tabindex"));

    const trace = [{ step: "initial", tabindex: tabIndexes() }];
    for (const key of params.keys ?? []) {
      const focused = items().find((a) => a.getAttribute("tabindex") === "0") ?? items()[0];
      focused.dispatchEvent(new env.DomEvent("keydown", { key, bubbles: true }));
      await settle(env);
      trace.push({
        step: key,
        tabindex: tabIndexes(),
        at: items().findIndex((a) => a.getAttribute("tabindex") === "0"),
        activeView: env.document.querySelector(".view")?.dataset.view ?? null,
      });
    }
    return {
      // Exactly one tab stop in the whole navigation: roving tabindex, not fourteen stops.
      tabStops: tabIndexes().filter((t) => t === "0").length,
      itemCount: items().length,
      navLabel: nav.getAttribute("aria-label"),
      headingFocusable: env.document.querySelector(".work-heading h1")?.getAttribute("tabindex") ?? null,
      trace,
      proof: proofOf(env),
    };
  },

  /** Drive a form and report exactly what the client sent — or that it sent nothing. */
  async submitForm(params) {
    const env = await boot(params);
    env.navigate(params.navigate);
    await settle(env);
    const before = env.network.requests.length;

    for (const [selector, value] of Object.entries(params.fields ?? {})) {
      const field = env.document.querySelector(selector);
      if (!field) throw new Error(`no field matched ${JSON.stringify(selector)}`);
      field.value = String(value);
      field.dispatchEvent(new env.DomEvent("input", { bubbles: true, target: field }));
      await settle(env);
    }
    for (const label of params.click ?? []) {
      const button = env.document.querySelectorAll("button")
        .find((b) => b.textContent.trim().startsWith(label));
      if (!button) {
        throw new Error(
          `no button starting ${JSON.stringify(label)}; saw ` +
          env.document.querySelectorAll("button").map((b) => JSON.stringify(b.textContent.trim())).join(", "),
        );
      }
      button.dispatchEvent(new env.DomEvent("click"));
      await settle(env);
    }

    return {
      sent: env.network.requests.slice(before).map((r) => ({ method: r.method, path: r.path, body: r.body })),
      refusalShown: env.document.querySelectorAll(".refusal").length > 0,
      refusalText: env.document.querySelector(".refusal")?.textContent ?? null,
      consequenceShown: env.document.querySelectorAll(".consequence").length > 0,
      dump: dumpTree(env.document.querySelector(".view")).join("\n"),
      dialogs: env.dialogCalls,
      proof: proofOf(env),
    };
  },

  /** Boot with a cookie, toggle the theme, and report what was written back.
   *
   * `trail` records the state AND the control's own label after every click, not just at the end
   * (F87). Reporting only the final state is what let two defects hide here: a click that changed
   * nothing on screen, and a label frozen at whatever it said on first render. Neither is visible
   * unless something looks between the clicks. */
  async theme(params) {
    const env = await boot(params);
    const label = (b) => (b && b.getAttribute("aria-label")) ?? null;
    const control = () => env.document.querySelectorAll("button")
      .find((b) => (b.getAttribute("aria-label") ?? "").startsWith("Theme:")) ?? null;
    const snapshot = () => ({
      theme: env.document.documentElement.getAttribute("data-theme"),
      density: env.document.documentElement.getAttribute("data-density"),
      cookie: env.cookies.value,
      control: label(control()),
    });

    const before = snapshot();
    const trail = [before];
    for (const wanted of params.click ?? []) {
      const button = env.document.querySelectorAll("button")
        .find((b) => (b.getAttribute("aria-label") ?? "").startsWith(wanted));
      if (!button) throw new Error(`no control whose aria-label starts ${JSON.stringify(wanted)}`);
      button.dispatchEvent(new env.DomEvent("click"));
      await settle(env);
      trail.push(snapshot());
    }
    return {
      before,
      after: snapshot(),
      trail,
      cookiePairs: Object.fromEntries(env.cookies.raw),
      proof: proofOf(env),
    };
  },

  /**
   * The Maintenance screen: the D7 list, and the four-card form (v0.21.0).
   *
   * Two things this reads that nothing else can: **a viewer sees a redacted row rather than no
   * row** — prime directive 4, and the one property of this feature that a screenshot would show
   * and a unit test would not — and **the form opens one card at a time**, which is D8 and is a
   * claim about what is in the DOM rather than about what a component intends.
   *
   * The timeline bar's geometry is read too, because it is hand-written SVG precisely so that it
   * can be: the harness has no layout engine, and every band carries a `data-band` so its width
   * is a number this can assert rather than a picture somebody looks at.
   */
  async maintenance(params) {
    const env = await boot(params);
    env.navigate("#/maintenance");
    await settle(env);
    const rows = [...env.document.querySelectorAll("li.mw-row")].map((li) => ({
      status: li.getAttribute("data-status") ?? "",
      redacted: li.querySelector('[data-role="redacted"]') !== null,
      countdown: (li.querySelector('[data-role="countdown"]')?.textContent ?? "").trim(),
      text: li.textContent.replace(/\s+/g, " ").trim(),
      confirm: li.querySelector('[data-role="confirm"]') !== null,
      endNow: li.querySelector('[data-role="end-now"]') !== null,
    }));
    // v0.29.0: press Confirm on the first row that offers it and read what the row then says —
    // the field report was a Confirm the server refused and the screen said nothing about.
    let rowError = null;
    if (params.clickConfirm) {
      const button = env.document.querySelector('[data-role="confirm"]');
      if (button) {
        button.dispatchEvent(new env.DomEvent("click"));
        await settle(env);
        await settle(env);
        rowError = (env.document.querySelector('[data-role="row-error"]')?.textContent ?? "").trim();
      }
    }
    const open = env.document.querySelector('[data-role="new-window"]');
    let cards = [];
    let bands = [];
    if (open && params.openForm) {
      open.dispatchEvent(new env.DomEvent("click"));
      await settle(env);
      // Open a specific card by tapping its shut summary, which is how an operator moves
      // backwards through the stepper. `Next` is the forward path and is disabled until the card
      // it is on is complete, so it cannot be used to reach card 2 from an empty form.
      if (params.card !== undefined && params.card !== null) {
        const shut = env.document
          .querySelectorAll("[data-card]")
          .find((el) => Number(el.getAttribute("data-card")) === params.card);
        if (shut && shut.getAttribute("data-open") !== "true") {
          shut.dispatchEvent(new env.DomEvent("click"));
          await settle(env);
        }
      }
      cards = [...env.document.querySelectorAll("[data-card]")].map((el) => ({
        index: Number(el.getAttribute("data-card")),
        open: el.getAttribute("data-open") === "true",
        heading: (el.querySelector(".mw-card-t")?.textContent
          ?? el.querySelector("h3")?.textContent ?? "").trim(),
      }));
      bands = [...env.document.querySelectorAll("svg.mw-timeline [data-band]")].map((el) => ({
        band: el.getAttribute("data-band"),
        width: Number(el.getAttribute("width") ?? 0),
      }));
    }
    const reads = env.network.requests.filter(
      (r) => r.method === "GET" && r.path.startsWith("/api/maintenance-windows?")).length;
    return { rows, cards, bands, rowError, reads, canCreate: open !== null, proof: proofOf(env) };
  },

  /** The instrument's own conformance suite. Nothing about the UI. */
  async selfTest() {
    return runSelfTests();
  },

  /** Report the runtime the harness detected, for the gate evidence. */
  async environment() {
    return { node: process.version, platform: process.platform, tz: process.env.TZ ?? null };
  },

  /**
   * **NOC → Secrets: a reveal is a step-up, and the step-up is the request** (ADR #456).
   *
   * Opens `params.sid`, presses Reveal…, types the username and password, submits, and reports
   * what was sent — the step-up must ride in the reveal's own body and nowhere else — whether the
   * authenticator field was offered, and what the screen shows afterwards (secret fields masked).
   */
  async reveal(params) {
    const env = await boot(params);
    env.navigate(`#/secrets/${params.sid}`);
    await settle(env);
    const detail = env.document.querySelector(".secret-detail");
    if (!detail) throw new Error("no credential was opened");
    const before = env.network.requests.length;
    buttonIn(detail, "Reveal").dispatchEvent(new env.DomEvent("click"));
    await settle(env);
    const form = env.document.querySelector(".stepup");
    if (!form) throw new Error("the step-up did not open");
    const requestsBeforeSubmit = env.network.requests.length - before;
    const inputs = form.querySelectorAll("input");
    // ADR #482: the third field is the authenticator code, typed when the scenario gives one.
    const typed = [[0, params.username], [1, params.password]];
    if (params.otp) typed.push([2, params.otp]);
    for (const [index, value] of typed) {
      inputs[index].value = value;
      inputs[index].dispatchEvent(new env.DomEvent("input"));
      await settle(env);
    }
    // Preact sets `disabled` as an attribute here (the harness element has no such property).
    const otpOffered = !(inputs[2].disabled === true || inputs[2].getAttribute("disabled") != null);
    form.dispatchEvent(new env.DomEvent("submit"));
    await settle(env);
    const revealed = env.document.querySelector(".revealed");
    return {
      requestsBeforeSubmit,
      otpOffered,
      posts: env.network.requests.filter((r) => r.method === "POST")
        .map((r) => ({ path: r.path, body: r.body })),
      revealedText: revealed ? revealed.textContent : null,
      dump: dumpTree(env.document.getElementById("root")).join("\n"),
      proof: proofOf(env),
    };
  },
};

/**
 * Every `.chart` in the document, as the geometry it drew (v0.16.6).
 *
 * `polylines` is a LIST of lists: one entry per run of consecutive readable points, which is how
 * a gap is visible from outside. A chart that interpolated across a `null` would report one run
 * where an honest one reports two, and that difference is what `tests/ui/test_ui_invariants.py`
 * asserts rather than describes.
 */
function readCharts(document) {
  // v0.22.0: the graph and the timeline's lanes are charts that are not `.chart` boxes; each
  // carries `data-chart`, so both are read. The harness DOM has no selector lists, hence two reads.
  const extra = [
    ...document.querySelectorAll('[data-chart="graph"]'),
    ...document.querySelectorAll('[data-chart="lanes"]'),
  ];
  // (The stacked chart, `data-chart="stack"`, is a `.chart` box and is read by the first query.)
  return [...document.querySelectorAll(".chart"), ...extra].map((chart) => ({
    kind: chart.dataset.chart ?? null,
    label: chart.getAttribute("aria-label"),
    role: chart.getAttribute("role"),
    polylines: chart.querySelectorAll("polyline").map((p) => p.getAttribute("points")),
    // v0.23.0: the Overview's active-alarm chart is a stacked area, drawn as one polygon per band.
    polygons: chart.querySelectorAll("polygon").map((p) => p.getAttribute("points")),
    rects: chart.querySelectorAll("rect").map((r) => ({
      x: r.getAttribute("x"), y: r.getAttribute("y"),
      w: r.getAttribute("width"), h: r.getAttribute("height"),
      cls: r.getAttribute("class"),
      title: r.querySelector("title")?.textContent ?? null,
    })),
    ticks: chart.querySelectorAll("text").map((t) => t.textContent),
    titles: chart.querySelectorAll("title").map((t) => t.textContent),
    // `Bars` and `Map` are HTML, so their marks are boxes with widths and their tooltips are
    // `title` ATTRIBUTES rather than `<title>` elements — which is what the two lines below read.
    // A reader of this scenario that looked only at `titles` above would find a map empty.
    // `text` is the WHOLE mark's textContent beside its parts, and it is there because of F112:
    // a label and a value can be laid out on separate grid rows and still concatenate in the
    // accessible text. A harness that only read the parts could never see that.
    bars: chart.querySelectorAll(".chart-bar-row").map((row) => ({
      label: row.querySelector(".chart-bar-label")?.textContent.trim() ?? null,
      value: row.querySelector(".chart-bar-value")?.textContent.trim() ?? null,
      width: row.querySelector(".chart-bar-fill")?.getAttribute("style") ?? null,
      text: row.textContent.trim(),
    })),
    // v0.22.0: a graph's marks are buttons positioned by style, named by `aria-label`.
    nodes: chart.querySelectorAll(".gnode").map((node) => ({
      label: node.getAttribute("aria-label"),
      style: node.getAttribute("style"),
      cls: node.getAttribute("class"),
    })),
    cells: chart.querySelectorAll(".map-cell").map((cell) => ({
      cls: cell.getAttribute("class"),
      tip: cell.getAttribute("title"),
      name: cell.querySelector(".map-name")?.textContent.trim() ?? null,
      value: cell.querySelector(".map-value")?.textContent.trim() ?? null,
      text: cell.textContent.trim(),
    })),
  }));
}

/** The health control's sparklines, which have been assertable since v0.16.5. The control. */
function readSparks(document) {
  return document.querySelectorAll(".spark").map((spark) => ({
    cls: spark.getAttribute("class"),
    polylines: spark.querySelectorAll("polyline").map((p) => p.getAttribute("points")),
  }));
}

function census(document) {
  const tags = {};
  const texts = [];
  const attrs = [];
  const walk = (node) => {
    for (const child of node.childNodes) {
      if (child.nodeType === 1) {
        tags[child.tagName] = (tags[child.tagName] ?? 0) + 1;
        for (const { value } of child.attributes) attrs.push(value);
        walk(child);
      } else if (child.nodeType === 3) {
        texts.push(child.data);
      }
    }
  };
  walk(document);
  return { tags, texts, attrs };
}

/* ---------- entry point ---------- */

const [, , name, paramsPath] = process.argv;
if (!Object.hasOwn(scenarios, name)) {
  process.stdout.write(JSON.stringify({ error: `unknown scenario ${name}`, known: Object.keys(scenarios) }));
  process.exit(2);
}
const params = paramsPath ? JSON.parse(fs.readFileSync(paramsPath, "utf8")) : {};
try {
  process.stdout.write(JSON.stringify(await scenarios[name](params)));
} catch (error) {
  process.stdout.write(JSON.stringify({ error: String(error && error.stack ? error.stack : error) }));
  process.exit(1);
}
