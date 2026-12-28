/* An OTDR trace, drawn as an engineer knows it (ADR #595): decibels against kilometres.
 *
 * The curve falls with the fibre, steps down where something loses light and drops to the noise
 * where the fibre ends; that end is the one mark with a label, because it is what the trace was
 * taken for. The pointer reads any distance, and the events are a table under it, so nothing is
 * only on hover. Geometry is SVG, every word is HTML, as in every chart of this console.
 */

import { html, Component, cx } from "../core/dom.js";

/** A round step that cuts `span` into about `parts`. */
export function step(span, parts) {
  const raw = Math.max(span, 1e-9) / parts;
  const unit = 10 ** Math.floor(Math.log10(raw));
  return unit * ([1, 2, 5, 10].find((m) => m * unit >= raw) || 10);
}

/** Kilometres as a distance is said: two decimals, where a field team looks. */
export const km = (value) => `${value.toFixed(2)} km`;
const db = (value) => `${value.toFixed(2)} dB`;
export const KIND = { loss: "Loss", reflection: "Reflection", end: "End of fibre" };

/** The plot's bounds, whole steps past the data. */
export function bounds(points) {
  const width = points.length ? points[points.length - 1][0] : 1;
  const across = step(width, 6);
  const top = Math.max(...points.map((p) => p[1]), 1);
  const up = step(top, 4);
  return { width, across, top: Math.ceil(top / up) * up, up };
}

export class OtdrTrace extends Component {
  constructor(props) {
    super(props);
    this.state = { at: null };
  }

  /** The reading nearest to the pointer. */
  point(event) {
    const box = event.currentTarget.getBoundingClientRect();
    const { points } = this.props;
    const want = ((event.clientX - box.left) / (box.width || 1)) * points[points.length - 1][0];
    let low = 0;
    let high = points.length - 1;
    while (low < high) {
      const mid = (low + high) >> 1;
      if (points[mid][0] < want) low = mid + 1; else high = mid;
    }
    this.setState({ at: low });
  }

  render({ points, events, end_km: end, label }, { at }) {
    if (!points || points.length < 2) return html`<p class="muted">This trace has no curve.</p>`;
    const { width, across, top, up } = bounds(points);
    const x = (v) => `${((v / width) * 100).toFixed(2)}%`;
    const y = (v) => `${(100 - (v / top) * 100).toFixed(2)}%`;
    const line = points.map(([a, b]) => `${((a / width) * 1000).toFixed(1)},${(200 - (b / top) * 200).toFixed(1)}`);
    const marks = events.filter((e) => e.kind !== "end" && e.km <= (end ?? width));
    const here = at === null ? null : points[at];
    const near = here && events.find((e) => Math.abs(e.km - here[0]) < width / 120);
    const ticks = Array.from({ length: Math.floor(width / across) + 1 }, (_, i) => i * across);
    const levels = Array.from({ length: Math.round(top / up) + 1 }, (_, i) => i * up);
    return html`<figure class="otdr">
      <div class="otdr-plot" role="img" aria-label=${`${label || "OTDR trace"}: ${end == null ? "no end found" : `the fibre ends at ${km(end)}`}, ${marks.length} events before it`}
        onPointerMove=${(e) => this.point(e)} onPointerLeave=${() => this.setState({ at: null })}>
        ${levels.map((v) => html`<i key=${`l${v}`} class="otdr-level" style=${`top:${y(v)}`}><b>${v}</b></i>`)}
        <svg viewBox="0 0 1000 200" preserveAspectRatio="none" aria-hidden="true" focusable="false">
          <polyline points=${line.join(" ")} /></svg>
        ${marks.map((e, i) => html`<i key=${`e${i}`} class="otdr-event" style=${`left:${x(e.km)}`}></i>`)}
        ${end == null ? null : html`<i class=${cx("otdr-end", end > width * 0.7 && "otdr-end-left")} style=${`left:${x(end)}`}>
          <b>${km(end)}</b></i>`}
        ${here ? html`<i class="otdr-at" style=${`left:${x(here[0])}`}></i>
          <span class=${cx("otdr-tip", here[0] > width / 2 && "otdr-tip-left")} style=${`left:${x(here[0])}`}>
            <b>${km(here[0])}</b> ${db(here[1])}${near ? html`<br />${KIND[near.kind]}${near.loss_db ? ` ${db(near.loss_db)}` : ""}` : null}</span>` : null}
      </div>
      <div class="otdr-x" aria-hidden="true">${ticks.map((v) => html`<span key=${v} style=${`left:${x(v)}`}>${v}</span>`)}</div>
      <figcaption>dB against km</figcaption>
    </figure>`;
  }
}

/** The events as rows: what the trace says without a pointer. */
export function OtdrEvents({ events }) {
  return html`<div class="table-scroll"><table class="data compact-table">
    <thead><tr><th scope="col" class="num">km</th><th scope="col">What</th><th scope="col" class="num">Loss</th>
      <th scope="col" class="num">Reflectance</th></tr></thead>
    <tbody>${events.map((e, i) => html`<tr key=${i}><td class="num">${e.km.toFixed(3)}</td><td>${KIND[e.kind]}</td>
      <td class="num">${e.loss_db ? db(e.loss_db) : "—"}</td><td class="num">${e.reflectance_db == null ? "—" : db(e.reflectance_db)}</td></tr>`)}
    </tbody></table></div>`;
}
