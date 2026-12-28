/* The case's measurements (ADR #594): the newest of each number the routines read, and how it moved.
 *
 * One line for each: what it is, what it reads now, and — when it is outside its limits — which one
 * it broke. The small curve is its history on this case with the limit drawn across it, so that
 * "18.2 dB" also says *falling* or *back*. Read again when the feed gains a post, and no more.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get } from "../../../core/api.js";
import { relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { spelled, verdict } from "./caseevidence.js";

const W = 100, H = 28, PAD = 3;

/** The history as a line in a 100x28 box, with where its limits fall; a rate on a log scale. */
export function curve(r) {
  const read = r.history.map((h) => h[1]);
  const known = read.filter((v) => v !== null);
  const limits = [r.low, r.high].filter((v) => v !== null);
  const all = [...known, ...limits];
  const log = all.length > 0 && all.every((v) => v > 0) && Math.max(...all) / Math.min(...all) > 100;
  const at = (v) => (log ? Math.log10(v) : v);
  const [low, high] = [Math.min(...all.map(at)), Math.max(...all.map(at))];
  const y = (v) => (high === low ? H / 2 : H - PAD - ((at(v) - low) / (high - low)) * (H - 2 * PAD));
  const x = (i) => (read.length < 2 ? W : (i / (read.length - 1)) * W);
  const lines = [[]];
  read.forEach((v, i) => (v === null ? lines.push([]) : lines[lines.length - 1].push(`${x(i).toFixed(1)},${y(v).toFixed(1)}`)));
  return { lines: lines.filter((one) => one.length > 1).map((one) => one.join(" ")), limits: limits.map(y) };
}

function Moved({ r }) {
  if (r.history.filter((h) => h[1] !== null).length < 2) return null;
  const { lines, limits } = curve(r);
  return html`<svg class="cn-curve" viewBox=${`0 0 ${W} ${H}`} preserveAspectRatio="none" aria-hidden="true" focusable="false">
    ${limits.map((y, i) => html`<line key=${i} x1="0" x2=${W} y1=${y} y2=${y} />`)}
    ${lines.map((points, i) => html`<polyline key=${`p${i}`} points=${points} />`)}</svg>`;
}

export class Measurements extends Component {
  constructor(props) {
    super(props);
    this.state = { readings: [] };
  }

  componentDidMount() { this.read(); }

  componentDidUpdate(previous) {
    if (previous.newest !== this.props.newest || previous.asked !== this.props.asked) this.read();
  }

  async read() {
    try {
      this.setState({ readings: (await get(`/api/noc/cases/${this.props.sid}/readings`)).readings });
    } catch { /* the feed, read beside it, says why */ }
  }

  render(_props, { readings }) {
    if (!readings.length) return null;
    const hosts = [...new Set(readings.map((r) => r.host))];
    const named = (host) => readings.find((r) => r.host === host).element;
    return html`<section class="panel-block" aria-label="Measurements"><h3>Measurements</h3>
      ${hosts.map((host) => html`<div key=${host}>
        <p class=${cx("cn-host", named(host) ? null : "mono")} title=${host}>${named(host) || host}</p>
        <dl class="cn-list">${readings.filter((r) => r.host === host).map((r) => {
          const wrong = verdict(r);
          return html`<div key=${r.name} class=${cx("cn-row", `ev-${r.state}`)} title=${timeTitle(r.taken_at)}>
            <dt>${r.label}</dt><dd><b>${spelled(r.value)}</b>${r.unit && r.value !== null ? html` <span class="muted">${r.unit}</span>` : null}</dd>
            <${Moved} r=${r} />
            ${wrong ? html`<span class="ev-wrong"><${Icon} name="warn" /> ${wrong}</span>`
              : html`<span class="muted cn-when">${relative(r.taken_at)}</span>`}
          </div>`;
        })}</dl></div>`)}
    </section>`;
  }
}
