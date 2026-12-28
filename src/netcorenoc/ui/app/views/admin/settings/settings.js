/* The appliance's settings, in the Config area: one address per section (ADRs #525, #590).
 *
 * `sections.js` names them, the sidebar lists them and this opens the one the address asks for:
 * the appliance itself (`system.js`), its identity provider (`sso.js`), its mailbox (`email.js`)
 * and, since models, traps and availability are each broker's own, the way to every broker's
 * (`networks.js`). The addresses these had as tabs still open them, and those of the tabs that
 * became each broker's (`?tab=correlation|autonomy|search|snmp`) open that broker's screen.
 *
 * **Unsaved changes are not lost to a link.** While a section says it is dirty, following any link
 * asks first, and closing the tab is asked by the browser.
 */

import { html, Component } from "../../../core/dom.js";
import { brokerAlias } from "../../broker/brokers/brokers.js";
import { EmailPanel } from "./email.js";
import { NetworkSettings } from "./networks.js";
import { currentAddress, sectionOf, settingHeading } from "./sections.js";
import { LeaveGuard } from "./setrows.js";
import { SsoPanel } from "./sso.js";
import { SystemSettings } from "./system.js";

const MOVED = {
  correlation: brokerAlias(null, "learning", { view: "models" }, true),
  autonomy: brokerAlias(null, "learning", { view: "autonomy" }, true),
  search: brokerAlias(null, "learning", { view: "training" }, true),
  snmp: brokerAlias(null, "snmp", {}, true),
};
const PANELS = { sso: SsoPanel, email: EmailPanel, networks: NetworkSettings };

export class Settings extends Component {
  constructor(props) {
    super(props);
    this.state = { held: null };
    this.dirty = false;
    this.onDirty = (dirty) => { this.dirty = dirty; if (!dirty && this.state.held) this.setState({ held: null }); };
    this.onUnload = (e) => { if (this.dirty) { e.preventDefault(); e.returnValue = ""; } };
    this.onLink = (e) => {
      const link = this.dirty && e.target.closest ? e.target.closest('a[href^="#/"]') : null;
      if (!link || e.ctrlKey || e.metaKey || e.shiftKey) return;
      e.preventDefault();
      e.stopPropagation();
      this.setState({ held: { href: link.getAttribute("href"), name: link.textContent.trim() || "it" } });
    };
  }

  componentDidMount() {
    globalThis.document.addEventListener("click", this.onLink, true);
    globalThis.window.addEventListener("beforeunload", this.onUnload);
    this.renew();
  }

  componentDidUpdate() { this.renew(); }

  componentWillUnmount() {
    globalThis.document.removeEventListener("click", this.onLink, true);
    globalThis.window.removeEventListener("beforeunload", this.onUnload);
  }

  /** An address of before is replaced, not pushed: Back must not land on it again. */
  renew() {
    const { params, query, navigate } = this.props;
    if (MOVED[query && query.get("tab")]) return;
    const href = currentAddress(params, query);
    if (!href) return;
    if (globalThis.location && globalThis.location.replace) globalThis.location.replace(href);
    else navigate(href);
  }

  leave() {
    const { href } = this.state.held;
    this.dirty = false;
    this.setState({ held: null });
    this.props.navigate(href);
  }

  render(props, { held }) {
    const Moved = MOVED[props.query && props.query.get("tab")];
    if (Moved) {
      const query = new URLSearchParams(String(props.query));
      const asked = query.get("tab");
      query.delete("tab");  // the Settings tab named it; the broker's screen has its own `view`
      if (asked === "snmp") query.set("broker", "1");
      return html`<${Moved} ...${props} query=${query} />`;
    }
    const key = sectionOf(props.params, props.query);
    const Panel = PANELS[key] || SystemSettings;
    return html`<div class="settings">
      ${held ? html`<${LeaveGuard} from=${settingHeading([key]).title} to=${held.name}
        onStay=${() => this.setState({ held: null })} onLeave=${() => this.leave()} />` : null}
      <${Panel} key=${key} section=${key} query=${props.query} navigate=${props.navigate} onDirty=${this.onDirty} />
    </div>`;
  }
}
