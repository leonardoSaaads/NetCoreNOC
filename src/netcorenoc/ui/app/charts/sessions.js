/* A concentrator's sessions along the time (ADR #621): how many were online, why the ones that
 * ended did, and who was let in — one under the other on the same clock, because the question is
 * what happened when the line fell.
 *
 * Three charts and never two scales on one. What is counted in a step of time is a column, so a
 * moment with nothing is a gap and not a slope. The pointer reads the same moment on all of them,
 * and the numbers are a table too. Geometry is SVG, every word is HTML, as in every chart here.
 */

import { html, Component } from "../core/dom.js";
import { count, TIMEZONE } from "../core/format.js";
import { step } from "./otdr.js";

const H = 160;
const ROWS = 120;

/** What each chart counts: its title, and its parts in stacking order with their ink. */
export const ENDED = [["line", "The line", 1], ["nas", "The concentrator", 0], ["asked", "Asked for", 2]];
export const SIGNED = [["unanswered", "No answer", 1], ["refused", "Refused", 0], ["accepted", "Let in", 2]];

const two = (n) => String(n).padStart(2, "0");

/** A moment by the reader's own clock, or, when the file says no zone, by the clock of who wrote it. */
export function moment(at, { zoned, step: each = 1 }, day = false) {
  const d = new Date(at * 1000);
  const [month, date, hour, minute, second] = zoned
    ? [d.getMonth(), d.getDate(), d.getHours(), d.getMinutes(), d.getSeconds()]
    : [d.getUTCMonth(), d.getUTCDate(), d.getUTCHours(), d.getUTCMinutes(), d.getUTCSeconds()];
  return `${day ? `${two(date)}/${two(month + 1)} ` : ""}${two(hour)}:${two(minute)}${each < 60 ? `:${two(second)}` : ""}`;
}

/** `10 of 10 sessions fell on pon3`: the worst moment, for the card and for the picture. */
export function worst({ worst: w, zoned }) {
  if (!w) return null;
  const where = w.place ? ` on ${w.place}` : w.places > 1 ? ` on ${count(w.places)} ports` : "";
  return { when: moment(w.at, { zoned }), what: `${count(w.lost)} of ${count(w.of)} fell${where}`,
    why: w.cause || "No cause given", back: w.back >= w.lost ? "all came back" : w.back ? `${count(w.back)} came back` : "none came back" };
}

/** The charts there is something to draw of, each `{ title, parts: [[name, ink, values]], line }`. */
export function drawable({ online, ended, signed }) {
  const parts = (of, from) => of.map(([key, name, ink]) => [name, ink, from[key]]).filter(([, , values]) => values.some(Boolean));
  return [
    online && { title: "Online", line: true, parts: [["Online", 0, online]] },
    ended && { title: "Ended by", parts: parts(ENDED, ended) },
    signed && { title: "Sign-ins", parts: parts(SIGNED, signed) },
  ].filter((chart) => chart && chart.parts.length);
}

/** The top of a chart, a round step past its highest column; whole, because people are counted. */
export function scale(parts) {
  const totals = parts[0][2].map((_, i) => parts.reduce((sum, [, , values]) => sum + values[i], 0));
  const up = Math.max(1, step(Math.max(...totals, 1), 3));
  return { up, high: Math.ceil(Math.max(...totals, 1) / up) * up };
}

/** One part's columns as a path: each from the top of the part under it, with a gap between them. */
export function columns(parts, which, high) {
  const values = parts[which][2];
  const wide = 1000 / values.length;
  return values.map((v, i) => {
    if (!v) return "";
    const under = parts.slice(0, which).reduce((sum, [, , its]) => sum + its[i], 0);
    const y = (n) => (H - (n / high) * H).toFixed(1);
    return `M${(i * wide + wide * 0.1).toFixed(1)} ${y(under)}V${y(under + v)}H${((i + 1) * wide - wide * 0.1).toFixed(1)}V${y(under)}Z`;
  }).join("");
}

/** The line of what is online: level through each step, and the ground under it. */
export function steps(values, high) {
  const wide = 1000 / values.length;
  const y = (n) => (H - (n / high) * H).toFixed(1);
  return values.map((v, i) => `${i ? "L" : "M"}${(i * wide).toFixed(1)} ${y(v)}H${((i + 1) * wide).toFixed(1)}`).join("");
}

export class SessionCharts extends Component {
  constructor(props) {
    super(props);
    this.state = { here: null };
  }

  render({ seen, label }, { here }) {
    const many = seen.at.length;
    const days = seen.at[many - 1] - seen.at[0] > 86400;
    const point = (e) => {
      const box = e.currentTarget.getBoundingClientRect();
      this.setState({ here: Math.min(many - 1, Math.max(0, Math.floor(((e.clientX - box.left) / (box.width || 1)) * many))) });
    };
    const ticks = [0, 1, 2, 3].map((i) => seen.at[Math.round((i * (many - 1)) / 3)]);
    return html`<div class="pc"><div class="pc-charts rs-charts" onPointerLeave=${() => this.setState({ here: null })}>
      ${drawable(seen).map(({ title, parts, line }) => {
        const { up, high } = scale(parts);
        const levels = Array.from({ length: Math.round(high / up) + 1 }, (_, i) => i * up);
        const said = (values) => count(here === null ? (line ? values[many - 1] : values.reduce((a, b) => a + b, 0)) : values[here]);
        return html`<figure class="pc-chart" key=${title}>
          <figcaption><b>${title}</b>${parts.map(([name, ink, values]) => html`<span class="pc-key" key=${name}>
            ${line ? null : html`<i class=${`pc-ink-${ink}`} aria-hidden="true"></i>${name} `}<b>${said(values)}</b></span>`)}</figcaption>
          <div class="pc-plot" role="img" aria-label=${`${title}, ${label}: ${parts.map(([name, , values]) => `${name} ${line ? `at most ${count(Math.max(...values))}` : said(values)}`).join(", ")}`}
              onPointerMove=${point}>
            ${levels.map((v) => html`<i key=${v} class="otdr-level" style=${`top:${(100 - (v / high) * 100).toFixed(2)}%`}><b>${count(v)}</b></i>`)}
            <svg viewBox=${`0 0 1000 ${H}`} preserveAspectRatio="none" aria-hidden="true" focusable="false">
              ${line ? html`<path class="rs-ground" d=${`${steps(parts[0][2], high)}V${H}H0Z`} /><path class="rs-line" d=${steps(parts[0][2], high)} />`
                : parts.map(([name, ink], i) => html`<path key=${name} class=${`rs-ink-${ink}`} d=${columns(parts, i, high)} />`)}</svg>
            ${here === null ? null : html`<i class="rs-at" style=${`left:${((here / many) * 100).toFixed(2)}%;width:${(100 / many).toFixed(2)}%`}></i>`}
          </div>
          <div class="pc-x" aria-hidden="true">${ticks.map((t, i) => html`<span key=${i}>${moment(t, seen, days)}</span>`)}</div>
        </figure>`;
      })}</div>
      ${here === null ? null : html`<p class="pc-when muted" aria-live="off">${moment(seen.at[here], seen, true)}</p>`}
      <p class="rs-zone muted">${seen.zoned ? TIMEZONE : "The clock of who wrote the file: it names no time zone"}</p>
    </div>`;
  }
}

/** The same as rows: only the steps in which something happened. */
export function SessionTable({ seen }) {
  const charts = drawable(seen);
  const rows = seen.at.map((_, i) => i).filter((i) => !i || charts.some(({ line, parts }) =>
    parts.some(([, , values]) => (line ? values[i] !== values[i - 1] : values[i]))));
  const columns = charts.flatMap(({ line, parts }) => parts.map(([name, , values]) => [line || name === "Let in" || name === "Refused" || name === "No answer" ? name : `Ended: ${name.toLowerCase()}`, values]));
  return html`<div class="table-scroll"><table class="data compact-table">
    <caption class="visually-hidden">What changed, moment by moment</caption>
    <thead><tr><th scope="col">When</th>${columns.map(([name]) => html`<th scope="col" class="num" key=${name}>${name}</th>`)}</tr></thead>
    <tbody>${rows.slice(0, ROWS).map((i) => html`<tr key=${i}><td>${moment(seen.at[i], seen, true)}</td>
      ${columns.map(([name, values]) => html`<td class="num" key=${name}>${count(values[i])}</td>`)}</tr>`)}</tbody></table></div>`;
}
