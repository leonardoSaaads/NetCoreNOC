/* One circuit as it is now (ADR #614): its state, its path with the state of every port on it, and
 * what passed the port that is chosen.
 *
 * "Is my circuit up?" is answered here in one word and the fact behind it. A port that is not read
 * says why, and where nothing is read the page says how to change that, rather than calling a
 * circuit up that nobody measured.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { count, plural, relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { PortCharts, bits, errors, light } from "../../../charts/portchart.js";

const EVERY_MS = 30000;
const SPANS = [[6, "6 h"], [24, "24 h"], [168, "7 days"]];

/** Each state: its words, its mark, its tone, and what it means. Worst first, as the server sends. */
export const STATES = {
  affected: ["Affected", "warn", "bad", "A port of its path is down, a device of it does not answer, or no way is left between its ends"],
  at_risk: ["At risk", "shield", "warn", "It still works, on what protects it"],
  unknown: ["Not located", "info", "off", "Its path names no device of this customer's brokers"],
  quiet: ["No alarms", "bell", "off", "No alarm reaches it, and nobody reads its ports: it is not measured"],
  up: ["Up", "check", "ok", "The ports of its path that are read are up, and no alarm reaches it"],
};

export function StateMark({ state }) {
  const [words, icon, tone, meaning] = STATES[state] || STATES.unknown;
  return html`<span class=${`ckt-now now-${tone}`} title=${meaning}><${Icon} name=${icon} /> ${words}</span>`;
}

/** The list's filter: how many are in each state, as a person asks — the worst first. */
export function StateFilter({ states, picked, onPick }) {
  const shown = Object.keys(STATES).filter((s) => states[s] || s === picked);
  const all = Object.values(states).reduce((n, v) => n + v, 0);
  if (!all) return null;
  const chip = (key, words, n, tone) => html`<button type="button" key=${key} aria-pressed=${picked === key ? "true" : "false"}
    class=${cx("ckt-chip", tone && `now-${tone}`, picked === key && "on")} onClick=${() => onPick(key)}><b>${count(n)}</b> ${words}</button>`;
  return html`<div class="ckt-chips" role="group" aria-label="How they are now">
    ${chip("", "all", all)}${shown.map((s) => chip(s, STATES[s][0].toLowerCase(), states[s] || 0, STATES[s][2]))}</div>`;
}

/** On the customer's head: how many of its circuits are affected now, and the way to them. */
export class AffectedCircuits extends Component {
  constructor(props) {
    super(props);
    this.state = { now: null };
  }

  componentDidMount() {
    this.load();
    this.timer = setInterval(() => { if (!globalThis.document?.hidden) this.load(); }, EVERY_MS);
  }

  componentWillUnmount() { clearInterval(this.timer); }

  async load() {
    try { this.setState({ now: (await get("/api/noc/circuits/state")).customers[this.props.c.id] || null }); } catch { /* not shown */ }
  }

  render({ c }, { now }) {
    if (!now || !now.affected) return null;
    return html`<a class="cust-cases" href=${`#/customers/${c.id}/circuits?state=affected`}><b>${count(now.affected)}</b>${" "}
      ${now.affected === 1 ? "circuit" : "circuits"} affected</a>`;
  }
}

/** The hops grouped by site, in the order the signal meets them, each knowing its place. */
export function bySite(path) {
  const out = [];
  (path || []).forEach((hop, index) => {
    const last = out[out.length - 1];
    const one = { ...hop, index };
    if (last && last.site === hop.site) last.hops.push(one);
    else out.push({ site: hop.site, hops: [one] });
  });
  return out;
}

const TONE = { up: "ok", down: "bad", off: "bad" };
const WORD = { up: "up", down: "down", off: "switched off" };

/** One port of the path: its state and what passes now, opening its charts. */
function Port({ port: p, on, onPick }) {
  const named = p.name || p.port;
  if (!p.state) return html`<span class="ckt-port is-unread"><i aria-hidden="true"></i><b>${named}</b> <span class="muted">${p.said || "not read yet"}</span></span>`;
  const up = p.state === "up"; // what passed a port that is down is of before it went
  const facts = [up && p.in_bps != null && ["↓", bits(p.in_bps), "in"], up && p.out_bps != null && ["↑", bits(p.out_bps), "out"],
    p.errors_s ? ["!", errors(p.errors_s), "errors"] : null, p.rx_dbm != null && ["Rx", light(p.rx_dbm), "light received"]].filter(Boolean);
  return html`<button type="button" class=${cx("ckt-port", `now-${TONE[p.state] || "off"}`, on && "on")} aria-pressed=${on ? "true" : "false"}
      title=${[p.alias, `${WORD[p.state] || p.state} since ${p.since ? timeTitle(p.since) : "unknown"}`].filter(Boolean).join(" · ")} onClick=${onPick}>
    <i aria-hidden="true"></i><b>${named}</b><span class="visually-hidden"> ${WORD[p.state]}</span>
    ${up ? null : html`<span>${WORD[p.state]}${p.since ? ` ${relative(p.since)}` : ""}</span>`}
    ${facts.map(([mark, value, name]) => html`<span key=${name} class="ckt-port-fact" title=${name}><i>${mark}</i> ${value}</span>`)}
  </button>`;
}

export class CircuitLive extends Component {
  constructor(props) {
    super(props);
    this.state = { live: null, port: null };
  }

  componentDidMount() {
    this.load();
    this.timer = setInterval(() => { if (!globalThis.document?.hidden) this.load(); }, EVERY_MS);
  }

  componentWillUnmount() { clearInterval(this.timer); }

  componentDidUpdate(previous) { if (previous.circuit !== this.props.circuit) this.load(); }

  /** The path is drawn without it: what is live is added when it comes. */
  async load() {
    const { c, circuit } = this.props;
    try { this.setState({ live: await get(`/api/noc/customers/${c.id}/circuits/${circuit.id}/live`) }); } catch { /* the path stays */ }
  }

  /** The port whose charts show: the one chosen, else the one that is down, else the first read. */
  chosen(live) {
    const read = live ? live.hops.flatMap((h) => h.ports.map((p) => ({ ...p, element: h.element }))).filter((p) => p.state) : [];
    return read.find((p) => p.id === this.state.port) || read.find((p) => p.state !== "up") || read[0] || null;
  }

  render({ c, circuit }, { live }) {
    const sites = bySite(circuit.path);
    const port = this.chosen(live);
    const [, , tone] = STATES[live ? live.state : "unknown"] || STATES.unknown;
    return html`<section class="panel-block ckt-live" aria-label="How it is now">
        <div class="ckt-live-head"><h3 class="book-sub">Now</h3>
          ${live ? html`<${StateMark} state=${live.state} />
            <span class=${`ckt-why now-${tone}`}>${live.why || (live.state === "up" ? "Every port of its path that is read is up"
              : STATES[live.state][3])}${live.since ? html`<span class="muted" title=${timeTitle(live.since)}> · ${relative(live.since)}</span>` : null}</span>
            ${live.state === "quiet" ? html`<a class="part-act" href=${`#/customers/${c.id}/access`}>Read its ports →</a>` : null}`
            : html`<span class="muted">Reading its ports…</span>`}
          <span class="muted ckt-hops">${plural(circuit.path.length, "hop")}</span></div>
        ${sites.length ? html`<ol class="ckt-path" aria-label="The circuit's path, from the A end to the Z end">
          <li class="ckt-end"><span class="ckt-end-mark">A</span><b>${circuit.a_end || "A end"}</b></li>
          ${sites.map((s, i) => html`<li class="ckt-site" key=${`${s.site}-${i}`}>
            <h4><${Icon} name="building" /> ${s.site || "Site"}</h4>
            <ul>${s.hops.map((h) => {
              const now = live && live.hops[h.index];
              const worst = now && now.ports.some((p) => p.state && p.state !== "up");
              return html`<li key=${h.index} class=${cx("ckt-hop", worst ? "is-bad" : now && now.ports.some((p) => p.state === "up") && "is-ok")}>
                <span class="ckt-seg">${h.segment || "—"}</span>
                <span class="ckt-coord">${Object.entries(h.fields).map(([k, v]) => html`<span key=${k}><i>${k}</i> <b>${v}</b></span>`)}</span>
                ${now ? now.ports.map((p) => html`<${Port} key=${p.id} port=${p} on=${port && port.id === p.id}
                  onPick=${() => this.setState({ port: p.id })} />`) : null}
              </li>`;
            })}</ul></li>`)}
          <li class="ckt-end"><span class="ckt-end-mark">Z</span><b>${circuit.z_end || "Z end"}</b></li>
        </ol>` : html`<p class="book-empty">No path recorded for this circuit.</p>`}
        ${port ? html`<${PortPast} key=${port.id} base=${`/api/noc/customers/${c.id}/circuits/${circuit.id}/ports/${port.id}`} port=${port} />` : null}
      </section>`;
  }
}

/** What is kept, every five minutes, and what was just read after it. */
const KEPT = ["in_bps", "out_bps", "errors_s", "rx_dbm", "tx_dbm"];
export function upToNow(samples, port) {
  if (!port.read_at || port.read_at <= (samples.at[samples.at.length - 1] || 0)) return samples;
  return { at: [...samples.at, port.read_at], ...Object.fromEntries(KEPT.map((k) => [k, [...samples[k], port[k] ?? null]])) };
}

/** What passed the chosen port, over the time a person picks. */
class PortPast extends Component {
  constructor(props) {
    super(props);
    this.state = { hours: 24, samples: null, error: null };
  }

  componentDidMount() { this.load(); }

  componentDidUpdate(previous) { if (previous.port.read_at !== this.props.port.read_at) this.load(); }

  async load(hours = this.state.hours) {
    this.setState({ hours });
    try { this.setState({ samples: await get(`${this.props.base}?hours=${hours}`), error: null }); }
    catch (error) { this.setState({ error }); }
  }

  render({ port: p }, { hours, samples, error }) {
    return html`<div class="ckt-past">
      <div class="ckt-past-head"><h4><span class="mono">${p.name || p.port}</span>${p.element ? ` on ${p.element}` : ""}</h4>
        ${p.alias ? html`<span class="muted">${p.alias}</span>` : null}${p.speed_bps ? html`<span class="muted">${bits(p.speed_bps)}</span>` : null}
        <div class="seg" role="group" aria-label="How far back">${SPANS.map(([h, words]) => html`<button type="button" key=${h}
          class=${cx("seg-btn", hours === h && "on")} aria-pressed=${hours === h ? "true" : "false"} onClick=${() => this.load(h)}>${words}</button>`)}</div></div>
      ${error ? html`<p class="err" role="alert">${error.message}</p>`
        : samples ? html`<${PortCharts} samples=${upToNow(samples, p)} hours=${hours} />` : html`<p class="muted">Reading what passed it…</p>`}
    </div>`;
  }
}
