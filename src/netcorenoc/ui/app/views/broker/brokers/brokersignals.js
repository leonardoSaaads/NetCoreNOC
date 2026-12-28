/* How one broker hears its devices, in one panel of rows an admin reads and sets (ADR #605).
 *
 * A trap is what a device chooses to say; a device that is switched off says nothing. So each way
 * a broker hears is one row — its mark, its name, one fact, its switch — and what can be set opens
 * under it. The bar of who answers is a filter's link into the inventory, as the counts on Zabbix's
 * host list are.
 */

import { html, Component } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { Icon } from "../../../widgets/icons.js";
import { Toggle } from "../../../widgets/toggle.js";
import { count } from "../../../core/format.js";
import { partHref } from "../../../core/brokers.js";
import { TrapAddress } from "./brokerready.js";
import { LEVELS, RATES, SyslogLines } from "./brokersyslog.js";
import { GnmiSetup } from "./brokergnmi.js";
import { Wiring } from "./brokerwiring.js";

/** What each element can be, in the order the bar draws them. */
const STATES = [
  ["answering", "answering"],
  ["silent", "not answering"],
  ["never", "never answered"],
  ["off", "not asked"],
];

const EVERY = [[30, "30 seconds"], [60, "1 minute"], [120, "2 minutes"], [300, "5 minutes"], [900, "15 minutes"]];
const AFTER = [1, 2, 3, 5, 10];

export class BrokerSignals extends Component {
  constructor(props) {
    super(props);
    this.state = { data: null, busy: false, error: null, lines: false, gnmi: false };
  }

  componentDidMount() { this.read(); }

  async read() {
    try { this.setState({ data: await get(`/api/brokers/${this.props.broker.id}/signals`) }); }
    catch (error) { this.setState({ error }); }
  }

  async save(part, change) {
    this.setState({ busy: true, error: null });
    try {
      const body = { [part]: change };
      this.setState({ data: await post(`/api/brokers/${this.props.broker.id}/signals`, body), busy: false });
    } catch (error) {
      this.setState({ error, busy: false });
    }
  }

  render({ broker: b }, { data, busy, error, lines, gnmi }) {
    return html`<section class="panel-block sig-panel" aria-labelledby="sig-h">
      <h3 id="sig-h"><${Icon} name="signal" /> How it hears its devices</h3>
      <${Row} icon="router" name="SNMP traps" end=${html`<a class="btn-ghost" href=${partHref(b.id, "snmp")}>Set up</a>`}>
        ${b.intake === "proxy" ? html`<span class="muted">Its devices send them to its proxy, which passes them on.</span>`
          : html`<${TrapAddress} port=${b.udp_port} />`}<//>
      ${data ? html`<${Watched} broker=${b} watch=${data.watch} busy=${busy}
        onSave=${(change) => this.save("watch", change)} />
      <${Syslog} syslog=${data.syslog} busy=${busy} onSave=${(change) => this.save("syslog", change)}
        onOpen=${() => this.setState({ lines: true })} />` : null}
      ${lines ? html`<${SyslogLines} broker=${b} onChanged=${() => this.read()}
        onClose=${() => this.setState({ lines: false })} />` : null}
      ${data ? html`<${Row} icon="graph" name="gNMI" end=${html`<button type="button" onClick=${() =>
          this.setState({ gnmi: true })}>Set up</button>`}>
        <span class="muted">Streaming telemetry, collected by gNMIc and sent here as traps.</span><//>` : null}
      ${data ? html`<${Wiring} broker=${b} wiring=${data.wiring} busy=${busy} row=${Row}
        onSave=${(change) => this.save("wiring", change)} onLook=${() => this.read()} />` : null}
      ${gnmi ? html`<${GnmiSetup} broker=${b} onClose=${() => this.setState({ gnmi: false })} />` : null}
      ${error ? html`<p class="err" role="alert">${error.message || String(error)}</p>` : null}
    </section>`;
  }
}

/** One way of hearing: its mark and name, what it has to show, and its switch at the row's end. */
function Row({ icon, name, children, end }) {
  return html`<div class="sig-row">
    <span class="brk-tile-icon"><${Icon} name=${icon} /></span>
    <b class="sig-name">${name}</b>
    <div class="sig-body">${children}</div>
    ${end ? html`<div class="sig-end">${end}</div>` : null}
  </div>`;
}

/** What it takes of its devices' syslog, which comes to the port their traps come to. */
function Syslog({ syslog: s, busy, onSave, onOpen }) {
  const set = (change) => onSave({ on: s.on, level: s.level, per_s: s.per_s, ...change });
  const pick = (id, value, options, name) => html`<select id=${id} value=${String(value)} disabled=${busy}
      onChange=${(e) => set({ [name]: Number(e.currentTarget.value) })}>
    ${(options.some(([v]) => v === value) ? options : [[value, String(value)], ...options]).map(([v, label]) =>
      html`<option key=${v} value=${String(v)} selected=${v === value}>${label}</option>`)}
  </select>`;
  const c = s.counts;
  return html`<${Row} icon="doc" name="Syslog" end=${html`<${Toggle} on=${s.on} label=${s.on ? "On" : "Off"} disabled=${busy}
      hint="Read the syslog its devices send to the address of their traps" onToggle=${() => set({ on: !s.on })} />`}>
    ${s.on ? html`<button type="button" class="sig-lines" onClick=${onOpen}>
        <span><b>${count(c.taken)}</b>${" lines"}</span><span><b>${count(c.alarms)}</b>${" alarms"}</span>
        ${c.quota ? html`<span class="warn-text"><b>${count(c.quota)}</b>${" over the quota"}</span>` : null}
        <span class="sig-open">Open →</span></button>
      <div class="sig-set"><label for="sig-level">Take</label>${pick("sig-level", s.level, LEVELS, "level")}
        <label for="sig-rate">up to</label>${pick("sig-rate", s.per_s, RATES, "per_s")}</div>`
      : html`<span class="muted">Many faults are only ever written to a device's log.</span>`}
  <//>`;
}

function Watched({ broker: b, watch: w, busy, onSave }) {
  const { on, every_s: every, after } = w;
  const set = (change) => onSave({ on, every_s: every, after, ...change });
  const pick = (id, value, options, change) => html`<select id=${id} value=${String(value)} disabled=${busy}
      onChange=${(e) => set(change(Number(e.currentTarget.value)))}>
    ${options.map(([v, label]) => html`<option key=${v} value=${String(v)} selected=${v === value}>${label}</option>`)}
  </select>`;
  const total = STATES.reduce((n, [key]) => n + w[key], 0);
  return html`<${Row} icon="pulse" name="Who answers"
      end=${html`<${Toggle} on=${on} label=${on ? "On" : "Off"} disabled=${busy}
        hint="Ask its elements whether they are there; a device that stops answering raises an alarm"
        onToggle=${() => set({ on: !on })} />`}>
    ${on && total ? html`<a class="sig-answers" href=${partHref(b.id, "entities")}>
      <span class="sig-bar" aria-hidden="true">${STATES.filter(([key]) => w[key]).map(([key]) =>
        html`<i key=${key} class=${`sig-${key}`} style=${`flex-grow:${w[key]}`}></i>`)}</span>
      <span class="sig-legend">${STATES.filter(([key]) => w[key]).map(([key, label]) =>
        html`<span key=${key}><i class=${`sig-${key}`} aria-hidden="true"></i><b>${count(w[key])}</b>${" "}${label}</span>`)}</span>
    </a>` : null}
    ${on ? html`<div class="sig-set">
      <label for="sig-every">Every</label>${pick("sig-every", every, EVERY, (v) => ({ every_s: v }))}
      <label for="sig-after">Alarm after</label>${pick("sig-after", after,
        AFTER.map((n) => [n, n === 1 ? "1 lost answer" : `${n} lost answers`]), (v) => ({ after: v }))}
    </div>` : html`<span class="muted">A device that is switched off sends no trap: it goes unnoticed.</span>`}
  <//>`;
}
