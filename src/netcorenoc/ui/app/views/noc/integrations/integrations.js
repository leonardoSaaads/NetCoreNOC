/* NOC → Integrations (ADR #582): the systems the NOC tells about its cases.
 *
 * One list and one question at a time. With nothing set up, the screen *is* the choice of a kind;
 * with something, each destination is a line that says where it writes, what it hears and whether it
 * is getting through — as Grafana's contact points do. The address is the state, so Back works:
 *
 *   #/integrations            the list
 *   #/integrations/add        which kind · …/add/telegram   its form
 *   #/integrations/7          one: its last notices · …/7/change   its form
 */

import { html, cx } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { can } from "../../../core/session.js";
import { Icon } from "../../../widgets/icons.js";
import { Empty, Loader } from "../../../widgets/widgets.js";
import { Toggle } from "../secrets/vaultui.js";
import { DestForm } from "./destform.js";
import { Destination } from "./destination.js";
import { DestError, DestMark, DestState, hears, sentence, where } from "./destui.js";

const HERE = "#/integrations";
const REFRESH_MS = 10000;

function Kinds({ kinds, onPick }) {
  return html`<div class="kind-grid itg-kinds">${kinds.map((k) => html`<button type="button" key=${k.id} class="kind-card"
      onClick=${() => onPick(k.id)}><${DestMark} kind=${k.id} />
    <span class="kind-card-text"><b>${k.label}</b><span>${k.about}</span></span></button>`)}</div>`;
}

export class Integrations extends Loader {
  constructor(props) {
    super(props);
    this.what = "the integrations";
    this.loadingLabel = "Reading the integrations";
  }

  componentDidMount() {
    super.componentDidMount();
    this.timer = setInterval(() => this.refresh(), REFRESH_MS);
  }

  componentWillUnmount() { clearInterval(this.timer); }

  async load() { return get("/api/noc/integrations"); }

  /** Re-read without the loading state; a failed look keeps what is on the screen. */
  async refresh() {
    try { this.setState({ data: await this.load(), status: "ready" }); } catch { /* the next look says */ }
  }

  routeKey() { return "integrations"; }

  /** `note` is said once, on the destination it is about. */
  go(path = "", note = null) {
    this.setState({ note: note && { of: path, text: note }, error: null });
    this.props.navigate(path ? `${HERE}/${path}` : HERE);
  }

  async saved(row, tried) {
    await this.refresh();
    this.go(String(row.id), tried ? "It works: the test was delivered." : "Saved.");
  }

  async toggle(row) {
    try {
      await post(`/api/noc/integrations/${row.id}/enabled`, { enabled: !row.enabled });
      this.setState({ error: null });
    } catch (error) {
      this.setState({ error: failureText(error) });
    }
    await this.refresh();
  }

  row(row, data, writable) {
    const kind = data.kinds.find((k) => k.id === row.kind);
    return html`<li key=${row.id} class=${cx("itg-line", !row.enabled && "is-off")}>
      <a class="itg-line-main" href=${`${HERE}/${row.id}`}>
        <${DestMark} kind=${row.kind} />
        <span class="itg-line-text"><b>${row.name}</b>
          <span class="muted">${where(row, kind)}</span>
          <span class="itg-line-hears">${hears(row, data.events, data.customers)}</span></span></a>
      <${DestState} row=${row} quiet=${writable} />
      ${writable ? html`<${Toggle} on=${row.enabled} label=${row.enabled ? "On" : "Off"}
        hint=${`${row.enabled ? "Switch off" : "Switch on"} ${row.name}`} onToggle=${() => this.toggle(row)} />` : null}
      <${DestError} row=${row} /></li>`;
  }

  list(data, writable) {
    const add = (id) => this.go(`add/${id}`);
    if (!data.integrations.length) {
      if (!writable) return html`<${Empty} icon="send" title="No integrations yet" will="An admin connects them here." />`;
      return html`<section class="itg-first"><h2>Where is your team?</h2>
        <${Kinds} kinds=${data.kinds} onPick=${add} /></section>`;
    }
    return html`<div class="itg-list">
      ${writable ? html`<div class="itg-bar"><button type="button" class="primary" onClick=${() => this.go("add")}>
        Add integration</button></div>` : null}
      <ul class="itg-lines">${data.integrations.map((r) => this.row(r, data, writable))}</ul>
      ${data.address ? null : html`<p class="hint"><${Icon} name="info" /> Notices carry no link until this console's address is
        set in <a href="#/settings?tab=email">Settings → Email</a>.</p>`}
    </div>`;
  }

  view(data) {
    const [first, second] = this.props.params || [];
    const writable = can("config.write");
    const { note, error } = this.state;
    const shared = { events: data.events, customers: data.customers, names: data.integrations.map((r) => r.name) };
    const failed = error && this.state.status === "ready" ? html`<p class="warnbox" role="alert">${sentence(error)}</p>` : null;
    if (first === "add" && writable) {
      const kind = data.kinds.find((k) => k.id === second);
      return kind ? html`<${DestForm} key=${kind.id} kind=${kind} ...${shared} onCancel=${() => this.go()}
          onSaved=${(row, tried) => this.saved(row, tried)} />`
        : html`<section class="itg-first"><h2>Where is your team?</h2><${Kinds} kinds=${data.kinds} onPick=${(id) => this.go(`add/${id}`)} />
          <button type="button" onClick=${() => this.go()}>Cancel</button></section>`;
    }
    const row = data.integrations.find((r) => String(r.id) === first);
    if (!row) return html`${failed}${this.list(data, writable)}`;
    const kind = data.kinds.find((k) => k.id === row.kind);
    if (second === "change" && writable) {
      return html`<${DestForm} key=${`${row.id}-change`} kind=${kind} row=${row} ...${shared}
        onCancel=${() => this.go(first)} onSaved=${(saved, tried) => this.saved(saved, tried)} />`;
    }
    return html`<${Destination} key=${row.id} row=${row} kind=${kind} note=${note && note.of === first ? note.text : null} events=${data.events}
      customers=${data.customers} onBack=${() => this.go()} onEdit=${() => this.go(`${first}/change`)}
      onChanged=${() => this.refresh()} onRemoved=${async () => { await this.refresh(); this.go(); }} />`;
  }
}
