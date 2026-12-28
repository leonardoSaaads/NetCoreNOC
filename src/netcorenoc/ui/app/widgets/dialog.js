/* The one window the console opens over a screen: a native `<dialog>` with a head, a body that
 * scrolls and a foot that does not (ADR #588).
 *
 * The browser gives a modal `<dialog>` what a hand-made one forgets: the page behind is inert, the
 * keyboard stays inside, Escape closes it and the focus returns to the button that opened it. This
 * adds the two habits people have — a × in the corner and a press outside — and keeps the acts on
 * screen however long the body is.
 */
import { html, Component, cx } from "../core/dom.js";
import { Icon } from "./icons.js";

let serial = 0;

export class Dialog extends Component {
  constructor(props) {
    super(props);
    serial += 1;
    this.id = `dialog-${serial}`;
  }

  componentDidMount() {
    this.from = globalThis.document.activeElement;
    if (this.box?.showModal && !this.box.open) this.box.showModal();
  }

  /** The browser returns the focus on `close()`, not when the element is taken away; and until it is
   * closed the page behind is inert, and refuses it. */
  componentWillUnmount() {
    this.box?.close?.();
    this.from?.focus?.();
  }

  render({ title, sub, icon, wide, onClose, onSubmit, acts, children }) {
    return html`<dialog class=${cx("modal", wide && `modal-${wide === true ? "wide" : wide}`)} ref=${(el) => { this.box = el; }}
        aria-labelledby=${this.id} onCancel=${(e) => { e.preventDefault(); onClose(); }}
        onMouseDown=${(e) => { if (e.target === this.box) onClose(); }}>
      <form class="modal-form" onSubmit=${(e) => { e.preventDefault(); if (onSubmit) onSubmit(); }}>
        <header class="modal-head">
          ${icon ? html`<span class="modal-mark"><${Icon} name=${icon} /></span>` : null}
          <div><h3 id=${this.id}>${title}</h3>${sub ? html`<p class="muted">${sub}</p>` : null}</div>
          <button type="button" class="modal-x" aria-label="Close" onClick=${onClose}><${Icon} name="cross" /></button>
        </header>
        <div class="modal-body">${children}</div>
        ${acts ? html`<footer class="modal-acts">${acts}</footer>` : null}
      </form>
    </dialog>`;
  }
}
