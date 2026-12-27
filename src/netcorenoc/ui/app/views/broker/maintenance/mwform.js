/* **Four cards, one at a time** (D8, IV.1). Never 200 fields at once.
 *
 * Most maintenance windows are created by people under time pressure, often from a different time
 * zone than the site. The maintainer's bar: *no wall of fields; the operator opens one card at a
 * time and fills it; almost no explanatory text; the form is understood by UI/UX principles
 * alone.* The four are: what and where · when · what still gets through · review.
 *
 * A completed card **collapses to a one-line summary**, so the operator always sees where they
 * are and never sees everything at once. The summary is not decoration: it is the only thing
 * standing between this and a wall of fields, and tapping it reopens the card.
 *
 * **The defaults do the explaining**: start = next quarter hour, end = start + 2 h, site = the
 * operator's own zone until changed, visibility = editors, patch band = 1 min (v0.29.0; it was
 * 10, which hid real faults either side of a short window). Change nothing and you get a sane
 * two-hour window, which is the commonest thing anyone wants.
 *
 * **The way forward is on the right and the way back on the left** (v0.29.0): every open card ends
 * in one row — Back, then Next (or the submit) pushed right, where a stepper's eye goes.
 *
 * **The one sentence of explanatory text on the whole form** is card 3's *"Nothing from these
 * hosts is collected unless a rule below says otherwise"*, and it is there because D4's default
 * is the one thing a control cannot say by existing.
 *
 * The arithmetic — instants, offsets, the request body — is `mwdraft.js`; the per-target rule
 * chips are `mwrules.js`; the timeline bar and the zone picker are `mwtime.js`; card 2 is
 * `mwwhen.js`.
 */

import { html, Component } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { brokerList, withBroker } from "../../../core/brokers.js";
import { ApiError } from "../../../core/api.js";
import { TIMEZONE, plural } from "../../../core/format.js";
import { can } from "../../../core/session.js";
import { ReviewCard } from "./mwreview.js";
import { RulesCard } from "./mwrules.js";
import { cityOf } from "../../../widgets/zones.js";
import { WhenCard } from "./mwwhen.js";
import { draftFrom, nextQuarter, normaliseHosts, plusHours, windowBody } from "./mwdraft.js";

const CARDS = ["What and where", "When", "What still gets through", "Review"];

export class WindowForm extends Component {
  constructor(props) {
    super(props);
    const start = nextQuarter();
    this.state = {
      card: 0,
      name: "",
      showDescription: false,
      description: "",
      organizationId: null,
      organizations: [],
      hosts: [],
      targets: [],
      hostQuery: "",
      tz: TIMEZONE,
      siteOffset: "",
      localStart: start,
      localEnd: plusHours(start, 2),
      allDay: false,
      patchMinutes: 1,
      confirmNow: true, // v0.29.0: a person who may confirm does it as they schedule
      ledgerEnabled: false, // v0.24.0 (#397): a window discards what it suppresses
      visibility: "editors",
      rules: [],
      preview: null,
      busy: false,
      error: null,
      // ADR #496: the broker the window is for — fixed inside a broker, chosen here otherwise.
      brokerId: props.brokerId ?? (props.initial ? props.initial.broker_id : null) ?? null,
      // v0.22.0 (item 19): an edit opens on what was scheduled.
      ...(props.initial ? draftFrom(props.initial) : {}),
    };
  }

  async componentDidMount() {
    try {
      const [orgs, entities] = await Promise.all([
        get("/api/organizations"),
        get(withBroker("/api/entities", this.state.brokerId)),
      ]);
      this.setState({
        organizations: orgs.organizations || [],
        organizationId: this.props.initial
          ? this.props.initial.organization_id
          : orgs.default_organization_id,
        // **Normalised here, once** (F149). `/api/entities` serves a network element as `id`; this
        // form spent its whole life reading `host.ne_id`, which is `undefined` on every row — so
        // `targets` serialised to `[null]`, every preview and every create came back 422, and the
        // operator saw a form that did nothing. Adapting the shape at the one place it enters the
        // component means a caller below cannot read a field the server never sent.
        hosts: normaliseHosts(entities),
      });
    } catch (e) {
      this.setState({ error: e.message });
    }
    this.refreshOffset(this.state.tz);
  }

  /* The site's UTC offset **at the window's start**, from the server. Never computed here: a
   * window across a DST transition has two offsets and the browser knows only its own zone. */
  async refreshOffset(zone) {
    try {
      const body = await get(`/api/timezones?q=${encodeURIComponent(zone)}`);
      const hit = (body.zones || []).find((z) => z.zone === zone) || (body.zones || [])[0];
      if (hit) this.setState({ siteOffset: hit.offset }, () => this.preview());
    } catch { /* the offset stays what it was; the server still refuses a bad zone */ }
  }

  body() { return windowBody(this.state); }

  /* **The live preview, and it is the API's own dry run** (Part III). The number an operator
   * reads here and the number an agent reads from `/preview` are the same number because they
   * are the same call. */
  async preview() {
    if (this.state.targets.length === 0) { this.setState({ preview: null }); return; }
    try {
      const preview = await post("/api/maintenance-windows/preview", this.body());
      this.setState({ preview, error: null });
    } catch (e) {
      this.setState({ preview: null, error: e instanceof ApiError ? e.message : String(e) });
    }
  }

  set(patch, then) { this.setState(patch, then || (() => this.preview())); }

  toggleHost(host) {
    const on = this.state.targets.some((t) => t.ne_id === host.ne_id);
    const targets = on
      ? this.state.targets.filter((t) => t.ne_id !== host.ne_id)
      : [...this.state.targets, host];
    // A rule on a host that is no longer a target can never fire, and the API refuses it. Drop it
    // here so the operator never has to be told about a rule they cannot see.
    const rules = this.state.rules.filter((r) => targets.some((t) => t.ne_id === r.ne_id));
    this.set({ targets, rules });
  }

  /* The one gesture that changes the estate reports its own outcome beside the button (F150). */
  async save() {
    this.setState({ busy: true, error: null });
    try {
      const wid = this.props.initial && this.props.initial.id;
      const created = wid
        ? await post(`/api/maintenance-windows/${wid}`, this.body())
        : await post("/api/maintenance-windows", {
          ...this.body(), confirm: Boolean(this.state.confirmNow && can("mw.confirm")),
          ...(this.state.brokerId ? { broker_id: Number(this.state.brokerId) } : {}),
        });
      this.props.onSaved(created);
    } catch (e) {
      this.setState({ busy: false, error: e instanceof ApiError ? e.message : String(e) });
    }
  }

  complete(index) {
    const s = this.state;
    if (index === 0) return s.name.trim().length > 0 && s.targets.length > 0;
    if (index === 1) return Boolean(s.localStart && s.localEnd && s.tz);
    if (index === 2) return true;  // "collect nothing" is a complete answer
    return false;
  }

  summary(index) {
    const s = this.state;
    if (index === 0) {
      return `${s.name || "unnamed"} · ${plural(s.targets.length, "host", "hosts")}`;
    }
    if (index === 1) {
      return `${s.localStart.slice(11, 16)}–${s.localEnd.slice(11, 16)} ${cityOf(s.tz)}`;
    }
    const withRules = new Set(s.rules.map((r) => r.ne_id)).size;
    return withRules === 0
      ? "nothing gets through"
      : `${plural(withRules, "host", "hosts")} with rules`;
  }

  render() {
    const s = this.state;
    return html`<form
      class="mw-form"
      data-role="window-form"
      onSubmit=${(e) => { e.preventDefault(); if (s.card === 3) this.save(); }}
    >
      ${CARDS.map((title, i) => this.card(i, title))}
      ${/* A refusal is rendered inside the card that can act on it (review()), not here: a message
            under four collapsed cards is a message below the fold on a phone. */ null}
      ${s.error && s.card !== 3
        ? html`<p class="error" role="alert" data-role="form-error">${s.error}</p>`
        : null}
    </form>`;
  }

  card(index, title) {
    const s = this.state;
    const open = s.card === index;
    const done = this.complete(index);
    if (!open) {
      return html`<button
        type="button"
        class="mw-card mw-card-shut"
        key=${index}
        data-card=${index}
        data-open="false"
        onClick=${() => this.setState({ card: index })}
      >
        <span class="mw-card-n">${index + 1}</span>
        <span class="mw-card-t">${title}</span>
        <span class="mw-card-s">${done ? this.summary(index) : ""}</span>
      </button>`;
    }
    return html`<section class="mw-card" key=${index} data-card=${index} data-open="true">
      <h3><span class="mw-card-n">${index + 1}</span> ${title}</h3>
      ${[this.whatAndWhere, this.when, this.through, this.review][index].call(this)}
      ${index < 3
        ? html`<div class="mw-nav">
            ${index > 0
              ? html`<button type="button" data-role="back"
                  onClick=${() => this.setState({ card: index - 1 })}>Back</button>`
              : null}
            <button type="button" class="primary" disabled=${!done} data-role="next"
              onClick=${() => this.setState({ card: index + 1 }, () => this.preview())}>Next</button>
          </div>`
        : null}
    </section>`;
  }

  /** ADR #496: a window for one broker covers that network's hosts only. Chosen when scheduling
   *  from the general list; fixed inside a broker, and once the window exists. */
  async pickBroker(value) {
    const brokerId = value ? Number(value) : null;
    this.setState({ brokerId, targets: [], rules: [], preview: null });
    try {
      this.setState({ hosts: normaliseHosts(await get(withBroker("/api/entities", brokerId))) });
    } catch (e) {
      this.setState({ error: e.message });
    }
  }

  brokerField() {
    const brokers = brokerList() || [];
    if (this.props.brokerId || this.props.initial || brokers.length < 2) return null;
    return html`<label>Broker
      <select data-role="mw-broker" onChange=${(e) => this.pickBroker(e.target.value)}>
        <option value="" selected=${!this.state.brokerId}>Not tied to one broker</option>
        ${brokers.map((b) => html`<option key=${b.id} value=${b.id}
          selected=${String(b.id) === String(this.state.brokerId)}>${b.name}</option>`)}
      </select>
      <span class="hint">A window for a broker lists and covers that network's hosts only.</span>
    </label>`;
  }

  whatAndWhere() {
    const s = this.state;
    const q = s.hostQuery.trim().toLowerCase();
    const shown = q
      ? s.hosts.filter(
          (h) => (h.label || "").toLowerCase().includes(q) || (h.ip || "").includes(q),
        )
      : s.hosts;
    return html`<div>
      <div class="mw-first">
      <label
        >Name
        <input
          type="text"
          value=${s.name}
          maxlength="120"
          required
          onInput=${(e) => this.set({ name: e.target.value })}
      /></label>
      ${s.organizations.length > 1
        ? html`<label
            >Organization
            <select onChange=${(e) => this.set({ organizationId: Number(e.target.value) })}>
              ${s.organizations.map(
                (o) => html`<option key=${o.id} value=${o.id} selected=${o.id === s.organizationId}>
                  ${o.name}
                </option>`,
              )}
            </select>
          </label>`
        : null}
      ${this.brokerField()}
      </div>
      <label
        >Hosts
        <input
          type="search"
          placeholder="Search by name or address"
          value=${s.hostQuery}
          onInput=${(e) => this.setState({ hostQuery: e.target.value })}
      /></label>
      <ul class="mw-hosts" data-role="hosts">
        ${shown.slice(0, 50).map((host) => {
          const on = s.targets.some((t) => t.ne_id === host.ne_id);
          return html`<li key=${host.ne_id}>
            <button
              type="button"
              class=${on ? "on" : ""}
              aria-pressed=${on ? "true" : "false"}
              onClick=${() => this.toggleHost(host)}
            >
              ${host.label || host.ip} ${host.label ? html`<span class="muted mono">${host.ip}</span>` : null}
            </button>
          </li>`;
        })}
      </ul>
      ${s.showDescription
        ? html`<label
            >Description
            <textarea
              rows="3"
              maxlength="2000"
              onInput=${(e) => this.setState({ description: e.target.value })}
            ></textarea>
          </label>`
        : html`<button type="button" class="link" onClick=${() => this.setState({ showDescription: true })}>
            Add a description
          </button>`}
    </div>`;
  }

  when() {
    return html`<${WhenCard} s=${this.state} canConfirm=${can("mw.confirm")}
      onChange=${(patch) => this.set(patch)}
      onZone=${(zone) => this.set({ tz: zone }, () => this.refreshOffset(zone))} />`;
  }

  through() {
    const s = this.state;
    return html`<div>
      <p class="hint">Nothing from these hosts is collected unless a rule here says otherwise.</p>
      <${RulesCard}
        targets=${s.targets}
        rules=${s.rules}
        onChange=${(rules) => this.set({ rules })}
      />
      <label class="mw-ledger"
        ><input
          type="checkbox"
          checked=${s.ledgerEnabled}
          onChange=${(e) => this.set({ ledgerEnabled: e.target.checked })}
        />
        When it ends, report faults it suppressed that never cleared</label
      >
      ${s.ledgerEnabled
        ? html`<p class="hint" data-role="ledger-on">
            They appear together, as one situation for this window.
          </p>`
        : null}
    </div>`;
  }

  /* Card 4 lives in `mwreview.js`. Moved there when this module crossed the 400-line guard:
   * the review card is the one card with a clean props boundary — it reads the preview and the
   * visibility and emits two events — so it is the seam that costs the least to cut. */
  review() {
    const s = this.state;
    return html`<${ReviewCard} editing=${Boolean(this.props.initial)}
      preview=${s.preview}
      visibility=${s.visibility}
      busy=${s.busy}
      error=${s.error}
      ready=${this.complete(0) && this.complete(1)}
      whatIsMissing=${this.complete(0) ? "" : "step 1"}
      whenIsMissing=${this.complete(1) ? "" : "step 2"}
      onVisibility=${(value) => this.set({ visibility: value })}
      confirmNow=${this.props.initial ? null : can("mw.confirm") ? this.state.confirmNow : null}
      onConfirmNow=${(on) => this.setState({ confirmNow: on })}
      onBack=${() => this.setState({ card: 2 })}
    />`;
  }
}
