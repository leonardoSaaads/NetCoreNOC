/* Quarantine — the traps the receiver refused, as an operator triages them (ADR #516).
 *
 * Grouped, as Zabbix shows its unsupported items: for the last hour, day or week, how many were
 * refused, from how many sources, and **why** — each reason in words, with what to do about it and
 * the screen that fixes it (an unknown community or SNMPv3 user is SNMP settings). Choosing a reason
 * narrows the table of sources to it. The newest datagrams themselves, by hash and length only,
 * are folded under the table. Reading any of it is recorded in the audit log, and the screen says
 * so first.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { Loading, Failed, Empty, DataTable, TimeCell, cell } from "../../../widgets/widgets.js";
import { Icon } from "../../../widgets/icons.js";
import { count, plural } from "../../../core/format.js";

const WINDOWS = [[1, "Last hour"], [24, "Last 24 hours"], [168, "Last 7 days"]];

class Latest extends Component {
  async componentDidMount() {
    try { this.setState({ rows: await get("/api/quarantine?limit=50") }); } catch (error) { this.setState({ error }); }
  }

  render(_props, { rows, error }) {
    if (error) return html`<p class="err">${error.message}</p>`;
    if (!rows) return html`<p class="muted">Reading…</p>`;
    return html`<${DataTable} columns=${[
      { key: "when", label: "received" }, { key: "source", label: "source" }, { key: "reason", label: "reason" },
      { key: "sha256", label: "sha-256" }, { key: "length", label: "bytes", numeric: true },
    ]} rows=${rows.map((q) => ({ key: q.sha256 + q.received_at, cells: {
      when: cell(html`<${TimeCell} ts=${q.received_at} />`), source: q.source, reason: q.reason,
      sha256: html`<code class="mono">${q.sha256.slice(0, 16)}…</code>`, length: count(q.length) } }))} />`;
  }
}

export class Quarantine extends Component {
  constructor(props) {
    super(props);
    this.state = { hours: 24, data: null, error: null, only: null };
  }

  componentDidMount() { this.load(24); }

  async load(hours) {
    this.setState({ hours, data: null, error: null, only: null });
    try {
      this.setState({ data: await get(`/api/quarantine/summary?hours=${hours}`) });
    } catch (error) {
      this.setState({ error });
    }
  }

  render(_props, { hours, data, error, only }) {
    const head = html`<div class="qt-bar">
      <p class="muted qt-lead"><${Icon} name="eye" /> Reading this screen is recorded in the audit log, attributed to you.
        Datagrams are kept by hash and length — never replayed, never alarms.</p>
      <div class="seg" role="radiogroup" aria-label="Period">${WINDOWS.map(([h, label]) => html`<button type="button" key=${h}
        role="radio" aria-checked=${hours === h} class=${cx("seg-btn", hours === h && "on")} onClick=${() => this.load(h)}>${label}</button>`)}</div>
    </div>`;
    if (error) return html`${head}<${Failed} error=${error} retry=${() => this.load(hours)} what="the quarantine" />`;
    if (!data) return html`${head}<${Loading} label="Reading refused traps" />`;
    if (!data.total) {
      return html`${head}<${Empty} title="Nothing was refused in this period."
        will="A trap lands here when the receiver refuses it — an unknown community or SNMPv3 user, a version switched off, a message that does not parse."
        meanwhile="Nothing refused and a quiet timeline together mean nothing is arriving: check the devices' trap destination and the broker's port." />`;
    }
    const groups = data.groups.filter((g) => !only || g.reason === only);
    return html`<div class="qt">
      ${head}
      <div class="qt-kpis">
        <div class="qt-kpi"><b>${count(data.total)}</b><span class="muted">refused</span></div>
        <div class="qt-kpi"><b>${count(data.sources)}</b><span class="muted">${data.sources === 1 ? "source" : "sources"}</span></div>
        <div class="qt-kpi"><b>${count(data.reasons.length)}</b><span class="muted">${data.reasons.length === 1 ? "reason" : "reasons"}</span></div>
      </div>
      <div class="qt-reasons">${data.reasons.map((r) => html`<button type="button" key=${r.reason}
          class=${cx("qt-reason", only === r.reason && "on")} aria-pressed=${only === r.reason}
          onClick=${() => this.setState({ only: only === r.reason ? null : r.reason })}>
        <span class="qt-reason-head"><b>${r.label}</b><span class="qt-count">${count(r.count)}</span></span>
        <span class="muted">${plural(r.sources, "source")}</span>
        ${r.advice ? html`<span class="qt-advice">${r.advice}</span>` : null}
        ${r.action ? html`<a href=${r.action.href} onClick=${(e) => e.stopPropagation()}><${Icon} name="settings" /> ${r.action.label}</a>` : null}
      </button>`)}</div>
      <h3 class="qt-h">Sources${only ? html` · <button type="button" class="linkish" onClick=${() => this.setState({ only: null })}>every reason</button>` : null}</h3>
      <${DataTable} columns=${[
        { key: "source", label: "source" }, { key: "reason", label: "reason" },
        { key: "count", label: "refused", numeric: true }, { key: "first", label: "first" }, { key: "last", label: "last" },
      ]} rows=${groups.map((g) => ({ key: `${g.source}-${g.reason}`, cells: {
        source: html`<code class="mono">${g.source}</code>`, reason: g.label, count: count(g.count),
        first: cell(html`<${TimeCell} ts=${g.first_at} />`), last: cell(html`<${TimeCell} ts=${g.last_at} />`) } }))} />
      <details class="qt-latest"><summary>The newest refused datagrams</summary><${Latest} /></details>
    </div>`;
  }
}
