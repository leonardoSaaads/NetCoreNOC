/* What passed one port, as a transport engineer reads it (ADR #614): traffic, errors and light, one
 * under the other on the same clock, because the question is whether they moved together.
 *
 * Three charts and never two scales on one: bits, errors and decibels-milliwatt share nothing but
 * the time. The line breaks where nothing was read. The pointer reads the same instant on all
 * three, and the readings are a table too, so nothing is only on hover. Geometry is SVG, every word
 * is HTML, as in every chart of this console.
 */

import { html, Component, cx } from "../core/dom.js";
import { step } from "./otdr.js";

const H = 160;
/** Further apart than this, two readings are not joined: one was missed. */
const GAP_S = 750;
/** What a receiver says when it sees nothing at all. */
const DARK_DBM = -40;
const ROWS = 48;

/** `1.2 Gb/s`: a rate of bits, as a port's is said. */
export function bits(value) {
  if (value == null) return "—";
  const at = value < 1000 ? 0 : Math.min(4, Math.floor(Math.log10(value) / 3));
  const n = value / 1000 ** at;
  return `${n >= 100 || at === 0 ? Math.round(n) : n.toFixed(n >= 10 ? 1 : 2)} ${["", "k", "M", "G", "T"][at]}b/s`;
}
export const light = (value) => (value == null ? "—" : value <= DARK_DBM ? "no light" : `${value.toFixed(1)} dBm`);
export const errors = (value) => (value == null ? "—" : `${value === 0 ? 0 : value < 0.1 ? value.toFixed(3) : value < 10 ? value.toFixed(1) : Math.round(value)}/s`);

const CHARTS = [
  ["Traffic", [["in_bps", "In"], ["out_bps", "Out"]], bits],
  ["Errors", [["errors_s", "Errors"]], errors],
  ["Optical power", [["rx_dbm", "Received"], ["tx_dbm", "Sent"]], light],
];

/** The scale: from zero for what is counted, around the readings for light, on round steps. */
export function scale(values, dbm) {
  const top = Math.max(...values);
  if (!dbm) {
    const up = step(top || 1, 3);
    return { low: 0, high: Math.max(up, Math.ceil(top / up) * up), up };
  }
  const low = Math.max(DARK_DBM, Math.min(...values));
  const up = Math.max(1, step(Math.max(top - low, 2), 3));
  return { low: Math.floor((low - 0.5) / up) * up, high: Math.ceil((top + 0.5) / up) * up, up };
}

/** The line's pieces: broken where a reading is missing, or the next came too late. A reading alone is a dot. */
export function pieces(at, values, { from, to, low, high }) {
  const out = [];
  let last = null;
  at.forEach((t, i) => {
    const v = values[i];
    if (v == null || t < from) { last = null; return; }
    if (last === null || t - last > GAP_S) out.push([]);
    last = t;
    const y = H - ((Math.max(low, v) - low) / (high - low)) * H;
    out[out.length - 1].push(`${(((t - from) / (to - from)) * 1000).toFixed(1)},${y.toFixed(1)}`);
  });
  return out;
}

const two = (n) => String(n).padStart(2, "0");
function said(t, days) {
  const d = new Date(t * 1000);
  return `${days ? `${two(d.getDate())}/${two(d.getMonth() + 1)} ` : ""}${two(d.getHours())}:${two(d.getMinutes())}`;
}

export class PortCharts extends Component {
  constructor(props) {
    super(props);
    this.state = { here: null };
  }

  /** The reading nearest to the pointer, the same on every chart. */
  point(event, from, to) {
    const box = event.currentTarget.getBoundingClientRect();
    const want = from + ((event.clientX - box.left) / (box.width || 1)) * (to - from);
    const { at } = this.props.samples;
    let best = 0;
    at.forEach((t, i) => { if (Math.abs(t - want) < Math.abs(at[best] - want)) best = i; });
    this.setState({ here: at.length ? best : null });
  }

  render({ samples, hours, now = Date.now() / 1000 }, { here }) {
    const span = { from: now - hours * 3600, to: now };
    const drawn = CHARTS.filter(([, series]) => series.some(([key]) => samples[key].some((v) => v != null)));
    if (!drawn.length) return html`<p class="book-empty">Nothing read in this time yet: it is read every minute and kept every five.</p>`;
    const ticks = Array.from({ length: 5 }, (_, i) => span.from + ((span.to - span.from) * i) / 4);
    return html`<div class="pc"><div class="pc-charts" onPointerLeave=${() => this.setState({ here: null })}>
      ${drawn.map(([title, series, text]) => {
        const there = series.filter(([key]) => samples[key].some((v) => v != null));
        const fit = { ...span, ...scale(there.flatMap(([key]) => samples[key].filter((v) => v != null)), text === light) };
        const levels = Array.from({ length: Math.round((fit.high - fit.low) / fit.up) + 1 }, (_, i) => fit.low + i * fit.up);
        const read = here ?? samples.at.length - 1;
        return html`<figure class="pc-chart" key=${title}>
          <figcaption><b>${title}</b>${there.map(([key, name], i) => html`<span class="pc-key" key=${key}>
            ${there.length > 1 ? html`<i class=${`pc-ink-${i}`} aria-hidden="true"></i>${name} ` : null}<b>${text(samples[key][read])}</b></span>`)}</figcaption>
          <div class="pc-plot" role="img" aria-label=${`${title}, last ${hours} h: ${there.map(([key, name]) => `${name} ${text(samples[key][samples.at.length - 1])} now`).join(", ")}`}
              onPointerMove=${(e) => this.point(e, span.from, span.to)}>
            ${levels.map((v) => html`<i key=${v} class="otdr-level" style=${`top:${(100 - ((v - fit.low) / (fit.high - fit.low)) * 100).toFixed(2)}%`}>
              <b>${text === light ? v : text(v).replace("/s", "").replace(/b$/, "")}</b></i>`)}
            <svg viewBox=${`0 0 1000 ${H}`} preserveAspectRatio="none" aria-hidden="true" focusable="false">
              ${there.map(([key], i) => pieces(samples.at, samples[key], fit).map((run, j) =>
                html`<polyline key=${`${key}${j}`} class=${cx(`pc-line-${i}`, run.length === 1 && "is-dot")}
                  points=${(run.length > 1 ? run : [run[0], run[0]]).join(" ")} />`))}</svg>
            ${here === null || samples.at[here] < span.from ? null : html`<i class="otdr-at" style=${`left:${(((samples.at[here] - span.from) / (span.to - span.from)) * 100).toFixed(2)}%`}></i>`}
          </div>
          <div class="pc-x" aria-hidden="true">${ticks.map((t, i) => html`<span key=${i}>${said(t, hours > 24)}</span>`)}</div>
        </figure>`;
      })}</div>
      ${here === null ? null : html`<p class="pc-when muted" aria-live="off">${said(samples.at[here], true)}</p>`}
      <${Readings} samples=${samples} drawn=${drawn} />
    </div>`;
  }
}

/** The same as rows, the newest first. */
function Readings({ samples, drawn }) {
  const columns = drawn.flatMap(([title, series, text]) => series.map(([key, name]) => [key, title === "Errors" ? name : `${title}: ${name.toLowerCase()}`, text]))
    .filter(([key]) => samples[key].some((v) => v != null));
  const rows = samples.at.map((_, i) => i).reverse().slice(0, ROWS);
  return html`<details class="pc-table"><summary>As a table</summary><div class="table-scroll"><table class="data compact-table">
    <caption class="visually-hidden">The newest ${rows.length} readings</caption>
    <thead><tr><th scope="col">When</th>${columns.map(([key, name]) => html`<th scope="col" class="num" key=${key}>${name}</th>`)}</tr></thead>
    <tbody>${rows.map((i) => html`<tr key=${i} class=${cx(i === samples.at.length - 1 && "pc-now")}><td>${said(samples.at[i], true)}</td>
      ${columns.map(([key, , text]) => html`<td class="num" key=${key}>${text(samples[key][i])}</td>`)}</tr>`)}</tbody></table></div></details>`;
}
