/* A panel opened from the top bar: a button, what it opens, and every way of closing it.
 *
 * The bell (`notices.js`) and the appliance's health (`health.js`) are the same mechanism with
 * different contents (DECISIONS #288, #289). Both panels are anchored to the bar's right edge
 * (F111), and both close on Escape, on a second press, on a press outside and on following a link
 * inside.
 */

import { html, Component, cx } from "../core/dom.js";
import { Icon } from "../widgets/icons.js";

/** A disclosure that closes on Escape, on a second press, and on a click outside it.
 `badge` is a count; `dot` marks
 * that there is something without counting it; `acts` sit in the panel's head. */
export class Disclosure extends Component {
  constructor(props) {
    super(props);
    this.state = { open: false };
    this.root = null;
    this.onDocument = this.onDocument.bind(this);
    this.onKey = this.onKey.bind(this);
  }

  componentDidMount() {
    globalThis.document.addEventListener("click", this.onDocument, true);
    globalThis.document.addEventListener("keydown", this.onKey);
  }

  componentWillUnmount() {
    globalThis.document.removeEventListener("click", this.onDocument, true);
    globalThis.document.removeEventListener("keydown", this.onKey);
    this.cancelHover();
  }

  cancelHover() {
    if (this.hoverTimer) globalThis.clearTimeout(this.hoverTimer);
    this.hoverTimer = null;
  }

  /**
   * Hover opens it, on a mouse only — `hover` is the opt-in and the two timers are not optional.
   *
   * `matchMedia("(hover: hover) and (pointer: fine)")` because on a touch screen the browser
   * synthesises a hover from the tap that is also the click: without the query the panel opens on
   * hover and the click that caused it immediately closes it again, which reads as a control that
   * does nothing. Touch keeps the click, which is the gesture that exists there.
   *
   * The delays: opening waits 120 ms so a pointer crossing the bar on its way somewhere else does
   * not fling panels open; closing waits 260 ms because the panel is anchored to the bar's right
   * edge and reaching it means leaving the 28 px button, and a panel that vanishes while you move
   * toward it cannot be read. A panel opened by a **click** ignores both — `pinned` — because a
   * deliberate press should not be undone by the pointer wandering off.
   */
  hover(open) {
    const fine = globalThis.matchMedia?.("(hover: hover) and (pointer: fine)")?.matches;
    if (!fine || !this.props.hover) return;
    if (this.pinned && !open) return;
    this.cancelHover();
    this.hoverTimer = globalThis.setTimeout(
      () => this.setState({ open }),
      open ? 120 : 260,
    );
  }

  /* Close on a click outside — and on a **link inside**, which is not the same rule.
   *
   * Found in the live pass: following a warning's link navigated to Settings and left the panel
   * hanging over it, because the click was inside `this.root` and the early return kept it open.
   * A disclosure that survives the navigation it caused is a disclosure an operator has to dismiss
   * twice. The opener itself is exempt — that click is the toggle, and closing here as well would
   * make it a no-op. */
  onDocument(event) {
    if (!this.state.open) return;
    const inside = this.root && this.root.contains(event.target);
    if (inside && !this.isNavigation(event.target)) return;
    this.close();
  }

  /** A line put away takes the focused button with it: the keyboard stays in the panel. */
  componentDidUpdate() {
    const { document } = globalThis;
    if (this.pinned && this.state.open && document.activeElement === document.body) this.panel?.focus();
  }

  /** Every close goes through here, so none of them can leave `pinned` set behind it.
   *
   * A panel dismissed with Escape or the × that stayed pinned would be a panel hover could open
   * and never close again — the bug you get for free by writing `setState({open: false})` in four
   * places and remembering the flag in three. Closed from inside, the focus goes back to the button
   * that opened it, before the panel takes it away. */
  close() {
    this.cancelHover();
    this.pinned = false;
    if (this.panel?.contains(globalThis.document.activeElement)) this.opener?.focus();
    this.setState({ open: false });
  }

  /** Did this click land on something that takes the operator elsewhere?
   *
   * `toLowerCase()` rather than a comparison against `"A"`: an HTML document reports `tagName`
   * upper-case and an XHTML one reports it as authored, and the DOM harness is the second kind.
   * Written the case-sensitive way this closed correctly in Chromium and not at all under the
   * harness — a difference that would have shipped as *"no test could see it"* rather than as a
   * bug, which is the failure mode this project has met eight times. */
  isNavigation(target) {
    for (let node = target; node && node !== this.root; node = node.parentNode) {
      if (String(node.tagName).toLowerCase() === "a" && node.getAttribute?.("href")) return true;
    }
    return false;
  }

  onKey(event) {
    if (event.key === "Escape" && this.state.open) this.close();
  }

  render({ id, icon, label, title, badge, dot, tone, acts, children }, { open }) {
    return html`<div class="disclosure" ref=${(node) => { this.root = node; }}
         onMouseEnter=${() => this.hover(true)} onMouseLeave=${() => this.hover(false)}>
      <button type="button" ref=${(node) => { this.opener = node; }} class=${cx("icon", "disclosure-open", tone && `disclosure-${tone}`)}
              aria-expanded=${open ? "true" : "false"} aria-controls=${id}
              aria-label=${label} title=${label}
              onClick=${() => {
                this.cancelHover();
                this.pinned = !open;
                this.setState({ open: !open });
              }}>
        <${Icon} name=${icon} />
        ${badge ? html`<span class="disclosure-badge">${badge}</span>` : dot ? html`<span class="disclosure-dot"></span>` : null}
      </button>
      <div id=${id} class="disclosure-panel" role="dialog" aria-label=${label} hidden=${!open}
           tabindex="-1" ref=${(node) => { this.panel = node; }}>
        ${open
          ? html`<div class="disclosure-head">
                <h2 class="disclosure-title">${title}</h2>
                ${acts}
                ${/* The dismiss the operator asked for. Escape, a second press of the opener and a
                      click outside all close this panel and always did — but none of the three is
                      VISIBLE, and a control an operator cannot see is a control they do not have.
                      `aria-label` rather than a bare glyph: the accessible name of a control whose
                      text content is "×" is the multiplication sign. */
                  null}
                <button type="button" class="disclosure-close" aria-label="Close"
                        title="Close (Esc)"
                        onClick=${() => this.close()}>×</button>
              </div>
              <div class="disclosure-body">${children}</div>`
          : null}
      </div>
    </div>`;
  }
}
