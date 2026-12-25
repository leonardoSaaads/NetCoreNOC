/* The pieces of two-factor sign-in (ADR #482): the QR code, the code field, the recovery codes and
 * the key to type. `twofactor.js` puts them in the sign-in's steps; Your account uses two of them.
 *
 *   * **The QR code** arrives as rows of `0`/`1` (`crosscutting/identity/qrcode.py`) and is drawn here as
 *     one inline SVG path — no image, no data URL, no third-party script near the secret. It is
 *     always dark on white, whatever the theme: a phone camera reads that best.
 *   * **The code field** is one real `<input>` (one-time-code autofill, numeric keypad, paste)
 *     drawn as six boxes behind it, so it reads like the app it is copied from.
 *   * **Recovery codes** can be copied or saved without being shown. `onKept` says the person did
 *     one of the three things that keep them — copied, saved, or put them on the screen.
 */

import { html, Component, cx } from "../core/dom.js";
import { Icon } from "../widgets/icons.js";

/** The QR code as one SVG path, with the four-module quiet zone the standard asks for. */
export function QrCode({ rows, label }) {
  const size = rows.length;
  const quiet = 4;
  let d = "";
  rows.forEach((row, y) => {
    let x = 0;
    while (x < size) {
      if (row[x] !== "1") { x += 1; continue; }
      const start = x;
      while (x < size && row[x] === "1") x += 1;
      d += `M${start + quiet} ${y + quiet}h${x - start}v1h${start - x}z`;
    }
  });
  const box = size + quiet * 2;
  return html`<svg class="qr-code" viewBox=${`0 0 ${box} ${box}`} role="img" aria-label=${label}
    shape-rendering="crispEdges"><rect width=${box} height=${box} fill="#fff" />
    <path d=${d} fill="#0b0d12" /></svg>`;
}

/** Six boxes over one real input. `onDone(code)` fires when the sixth digit arrives. */
export class CodeInput extends Component {
  componentDidMount() { this.focus(); }

  /** Back in the field after a refused code: disabling it while the server checked took the focus. */
  componentDidUpdate(before) {
    if (before.disabled && !this.props.disabled) this.focus();
  }

  focus() {
    if (this.props.autoFocus && this.input) this.input.focus();
  }

  change(raw) {
    const { recovery, onInput, onDone } = this.props;
    const value = recovery ? raw.slice(0, 11) : raw.replace(/\D/g, "").slice(0, 6);
    onInput(value);
    if (!recovery && value.length === 6 && onDone) onDone(value);
  }

  render({ id, value, recovery, disabled, describedBy }) {
    if (recovery) {
      return html`<input id=${id} class="code-recovery mono" value=${value} disabled=${disabled}
        autocomplete="off" autocapitalize="none" spellcheck=${false} placeholder="xxxxx-xxxxx"
        aria-describedby=${describedBy} ref=${(el) => { this.input = el; }}
        onInput=${(e) => this.change(e.currentTarget.value)} />`;
    }
    const digits = value.split("");
    return html`<div class=${cx("code-boxes", disabled && "is-disabled")}>
      <input id=${id} class="code-real" value=${value} disabled=${disabled} inputmode="numeric"
        autocomplete="one-time-code" maxlength="6" pattern="[0-9]*" aria-describedby=${describedBy}
        ref=${(el) => { this.input = el; }} onInput=${(e) => this.change(e.currentTarget.value)} />
      ${[0, 1, 2, 3, 4, 5].map((i) => html`<span key=${i} aria-hidden="true"
        class=${cx("code-box", i === digits.length && "is-next", digits[i] && "is-filled")}>${digits[i] || ""}</span>`)}
    </div>`;
  }
}

async function copyText(text) {
  try { await globalThis.navigator.clipboard.writeText(text); return true; } catch { return false; }
}

function saveText(name, text) {
  const blob = new globalThis.Blob([text], { type: "text/plain" });
  const url = globalThis.URL.createObjectURL(blob);
  const anchor = globalThis.document.createElement("a");
  anchor.setAttribute("href", url);
  anchor.setAttribute("download", name);
  anchor.click();
  globalThis.URL.revokeObjectURL(url);
}

/** How a hidden value is drawn: its shape, never its characters. */
function masked(text) { return text.replace(/[^ -]/g, "•"); }

/* The three states a secret on screen goes through (asked for by the owner, ADR #482):
 * `hidden` — nothing drawn but its count and the buttons that need no eyes (Copy, Save);
 * `masked` — its shape in dots, a warning that anyone who can see the screen can use it, and
 * "I'm ready — show them"; `shown` — the characters, with Hide. Copy and Save work in every state,
 * so a person in a public place never has to put a code on the screen at all. */

/** The recovery codes: copied or saved without being shown; shown only on purpose. */
export class RecoveryCodes extends Component {
  constructor(props) {
    super(props);
    this.state = { copied: false, saved: false, reveal: "hidden" };
  }

  text() {
    const { codes, account } = this.props;
    const lines = codes.map((c) => c.toUpperCase()).join("\n");
    return `NetCoreNOC recovery codes for ${account}\nEach works once, instead of an authenticator code.\n\n${lines}\n`;
  }

  kept() { this.props.onKept?.(); }

  async copy() {
    const copied = await copyText(this.text());
    this.setState({ copied });
    if (copied) this.kept();
  }

  save() {
    saveText(`netcorenoc-recovery-${this.props.account}.txt`, this.text());
    this.setState({ saved: true });
    this.kept();
  }

  render({ codes }, { copied, saved, reveal }) {
    const step = (next) => {
      this.setState({ reveal: next });
      if (next === "shown") this.kept();
    };
    return html`<div class=${cx("recovery-box", `is-${reveal}`)}>
      ${reveal === "hidden" ? html`<p class="recovery-hidden"><${Icon} name="lock" />
        <span><b>${codes.length} codes, hidden.</b></span></p>`
        : html`<ol class="recovery-codes mono" aria-label="Recovery codes">
            ${codes.map((c) => html`<li key=${c}>${reveal === "shown" ? c : masked(c)}</li>`)}
          </ol>`}
      ${reveal === "masked" ? html`<p class="recovery-warn" role="alert"><${Icon} name="warn" />
        Anyone who can see your screen can use them.</p>` : null}
      <div class="recovery-actions">
        <button type="button" class="btn-ghost recovery-copy" onClick=${() => this.copy()}>
          <${Icon} name=${copied ? "check" : "copy"} /> ${copied ? "Copied" : "Copy"}</button>
        <button type="button" class="btn-ghost recovery-save" onClick=${() => this.save()}>
          <${Icon} name=${saved ? "check" : "download"} /> ${saved ? "Saved" : "Save"}</button>
        ${reveal === "hidden" ? html`<button type="button" class="btn-ghost recovery-show" onClick=${() => step("masked")}>
            <${Icon} name="eye" /> Show</button>`
          : reveal === "masked" ? html`<button type="button" class="recovery-ready" onClick=${() => step("shown")}>
            I'm ready — show them</button>`
          : html`<button type="button" class="btn-ghost" onClick=${() => step("hidden")}>
            <${Icon} name="eye-off" /> Hide</button>`}
      </div>
    </div>`;
  }
}

/** The secret as text, for an app that cannot scan — under the same three states. */
export class ManualKey extends Component {
  constructor(props) {
    super(props);
    this.state = { open: false, copied: false, reveal: "masked" };
  }

  render({ secret }, { open, copied, reveal }) {
    const step = (next) => this.setState({ reveal: next });
    if (!open) {
      return html`<button type="button" class="linkish tf-manual" onClick=${() => this.setState({ open: true })}>
        Can't scan? Type a key</button>`;
    }
    return html`<div class="tf-key">
      <code class="mono" aria-label="Setup key">${reveal === "shown" ? secret : masked(secret)}</code>
      <button type="button" class="btn-ghost" aria-label="Copy the setup key"
        onClick=${async () => this.setState({ copied: await copyText(secret.replace(/ /g, "")) })}>
        <${Icon} name=${copied ? "check" : "copy"} /></button>
      ${reveal === "shown"
        ? html`<button type="button" class="btn-ghost" aria-label="Hide the setup key" onClick=${() => step("masked")}>
            <${Icon} name="eye-off" /></button>`
        : html`<button type="button" class="linkish" onClick=${() => step("shown")}>I'm ready — show it</button>`}
    </div>`;
  }
}
