/* What devices wrote to syslog, as a table an operator scans (ADR #606).
 *
 * Shown on an element, a situation and a case, each giving its own address to read from. It takes
 * no room where there is nothing to read: a broker that takes no syslog has no such panel. A line
 * written many times is one row with its count, and the level is a word beside its colour.
 */

import { html, Component, cx } from "../core/dom.js";
import { get } from "../core/api.js";
import { count, relative, timeTitle } from "../core/format.js";

const LEVELS = ["emergency", "alert", "critical", "error", "warning", "notice", "info", "debug"];
const FIRST = 8;

/** RFC 5424's level in a word; the colour says only error and worse, and warning. */
export function LogLevel({ level }) {
  return html`<span class=${cx("log-level", level <= 3 ? "log-bad" : level === 4 ? "log-warn" : null)}>${LEVELS[level]}</span>`;
}

export function LogTable({ lines, device, acts }) {
  return html`<div class="table-scroll"><table class="data compact-table log-table">
    <caption class="visually-hidden">Syslog lines</caption>
    <thead><tr><th scope="col">When</th><th scope="col">Level</th>${device ? html`<th scope="col">Device</th>` : null}
      <th scope="col">Message</th>${acts ? html`<th scope="col"><span class="visually-hidden">Actions</span></th>` : null}</tr></thead>
    <tbody>${lines.map((l) => html`<tr key=${l.id}>
      <td class="log-when" title=${timeTitle(l.last_at)}>${relative(l.last_at)}</td>
      <td><${LogLevel} level=${l.severity} /></td>
      ${device ? html`<td class=${cx("log-when", l.name ? null : "mono")} title=${l.device}>${l.name || l.device}</td>` : null}
      <td class="log-text">${l.program && !l.text.startsWith("%") ? html`<b>${l.program}</b>${" "}` : null}${l.text}${l.n > 1
        ? html`${" "}<span class="badge" title="Written this many times that day">${`× ${count(l.n)}`}</span>` : null}</td>
      ${acts ? html`<td>${acts(l)}</td>` : null}
    </tr>`)}</tbody></table></div>`;
}

export class DeviceLog extends Component {
  constructor(props) {
    super(props);
    this.state = { lines: [], all: false };
  }

  componentDidMount() { this.read(); }

  componentDidUpdate(previous) {
    if (previous.from !== this.props.from || previous.version !== this.props.version) this.read();
  }

  async read() {
    const { from } = this.props;
    try {
      const lines = await get(from);
      if (from === this.props.from) this.setState({ lines });
    } catch { /* the page it stands on says why nothing can be read */ }
  }

  render({ device, title }, { lines, all }) {
    if (!lines.length) return null;
    return html`<section class="log-panel" aria-label=${title}>
      <h4 class="chart-title">${title}${" "}<span class="muted">${`· ${count(lines.length)}`}</span></h4>
      <${LogTable} lines=${all ? lines : lines.slice(-FIRST)} device=${device} />
      ${lines.length > FIRST ? html`<button type="button" class="tap" onClick=${() => this.setState({ all: !all })}>
        ${all ? "Show fewer" : `Show all ${count(lines.length)}`}</button>` : null}
    </section>`;
  }
}
