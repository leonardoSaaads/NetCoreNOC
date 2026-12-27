/* The time zone somebody else is in, chosen by city (v0.21.0; a widget since ADR #587).
 *
 * A maintenance window happens where the site is, and a customer's month begins where the customer
 * is: neither is where the browser is. Both screens choose the zone here.
 *
 * ## The zone picker: a combobox over cities, storing zones
 *
 * Three of the cities an operator names have **no IANA zone of their own**, so this stores
 * `America/Sao_Paulo` when they type *"Brasília"*. It is a `<datalist>`-free hand-written listbox
 * for one reason: `<datalist>` cannot carry a value distinct from its label, which is the whole
 * requirement.
 */

import { html, Component } from "../core/dom.js";
import { get } from "../core/api.js";
import { TIMEZONE } from "../core/format.js";

/* `America/Sao_Paulo` -> `Sao Paulo`. For display only; the stored value is always the zone. */
export function cityOf(zone) {
  if (!zone) return "";
  const tail = zone.split("/").pop() || zone;
  return tail.replace(/_/g, " ");
}

/* A searchable list of cities that stores canonical zones.
 *
 * Every keystroke asks the server, because the server is the only thing that knows what THIS host
 * can resolve — a list compiled into the console would be the build-machine trap one layer up.
 * The request is debounced to one in flight; an operator types faster than a round trip and a
 * queue of stale answers would make the list flicker backwards.
 */
export class ZonePicker extends Component {
  constructor(props) {
    super(props);
    this.state = { q: "", zones: [], open: false, busy: false };
    this._seq = 0;
  }

  componentDidMount() { this.search(""); }

  async search(q) {
    const seq = ++this._seq;
    this.setState({ q, busy: true });
    try {
      const body = await get(`/api/timezones?q=${encodeURIComponent(q)}`);
      if (seq !== this._seq) return;  // a later keystroke already won
      this.setState({ zones: body.zones || [], busy: false });
    } catch {
      if (seq === this._seq) this.setState({ zones: [], busy: false });
    }
  }

  choose(zone) {
    this.setState({ open: false, q: "" });
    this.props.onPick(zone.zone);
  }

  /* v0.29.0: the chosen zone is a VALUE on the control — city, zone and offset — rather than the
   * greyed placeholder of an empty search box, which read as "nothing chosen". Typing searches;
   * the list floats over the card instead of pushing the start and end down the page; Escape or
   * leaving the field closes it; and "use mine" is one press when the site is elsewhere. */
  view() {
    const { zones, open, q } = this.state;
    const { value, offset, label = "Site time zone" } = this.props;
    return html`<div class="mw-zone">
      <label for="mw-zone-input">${label}</label>
      <div class="mw-zone-row">
        <span class="mw-zone-value" data-role="zone-value"><strong>${cityOf(value)}</strong>
          <span class="muted mono">${" "}${[cityOf(value) === value ? "" : value, offset]
            .filter(Boolean).join(" · ")}</span></span>
        <div class="mw-zone-search">
          <input id="mw-zone-input" type="search" role="combobox" autocomplete="off"
            aria-expanded=${open ? "true" : "false"} aria-controls="mw-zone-list"
            placeholder="Change: type a city" value=${q}
            onFocus=${() => this.setState({ open: true })}
            onBlur=${() => this.setState({ open: false })}
            onKeyDown=${(e) => { if (e.key === "Escape") this.setState({ open: false, q: "" }); }}
            onInput=${(e) => { this.setState({ open: true }); this.search(e.target.value); }} />
          ${open
            ? html`<ul id="mw-zone-list" class="mw-zone-list" role="listbox"
                onMouseDown=${(e) => e.preventDefault()}>
                ${zones.slice(0, 12).map(
                  (zone) => html`<li role="option" key=${zone.zone + zone.label}>
                    <button type="button" class="mw-zone-city" onClick=${() => this.choose(zone)}>
                      <span>${zone.label}</span>
                      <span class="muted mono">${zone.zone} · ${zone.offset}</span>
                    </button>
                  </li>`,
                )}
                ${zones.length === 0 ? html`<li class="muted">No zone here matches that.</li>` : null}
              </ul>`
            : null}
        </div>
        ${value !== TIMEZONE
          ? html`<button type="button" class="link" data-role="zone-mine"
              onClick=${() => this.props.onPick(TIMEZONE)}>Use mine (${cityOf(TIMEZONE)})</button>`
          : null}
      </div>
    </div>`;
  }

  render() { return this.view(); }
}
