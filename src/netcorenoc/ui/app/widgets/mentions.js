/* Mentions in a case's feed (ADR #518), as Salesforce's Chatter has them.
 *
 * **Writing.** Typing `@` in the feed's composer lists who this post may mention — the agents that
 * serve the case's customer, and the people when the reader may be shown who people are — read
 * from `/api/noc/cases/{id}/mentionable`. Arrow keys move, Enter or Tab picks, Escape closes; the
 * pick is written into the text as `@[Name](agent:3)`, which is what the server reads. A mentioned
 * agent is woken about the case; a mentioned person finds it under the bell.
 *
 * **Reading.** `withMentions` draws each `@[Name](kind:id)` in a post as a chip with the name —
 * a text node, never markup — and leaves the rest of the text as it was.
 *
 * **The bell.** `watchMentions` reads `/api/me/mentions` every 20 seconds while something listens
 * (the bell does, always), and `MentionList` lists them in the bell's panel, unread first; opening
 * one marks it read.
 */

import { html, Component, cx } from "../core/dom.js";
import { get, post } from "../core/api.js";
import { relative, timeTitle } from "../core/format.js";

export const MENTION = /@\[([^\]\n]{1,80})\]\((user|agent):(\d{1,9})\)/g;
/** `@` then what is typed after it, at the caret: the start of a mention being written. */
const TYPING = /(^|[\s(])@([^\s@[\]()]{0,30})$/;
const POLL_MS = 20000;

/** One mention as it is drawn: `@Name`, marked as an agent's or a person's. */
export function chip(label, kind, key) {
  return html`<span key=${key} class=${cx("mention", `mention-${kind}`)}>@${label}</span>`;
}

/** ``text`` with each mention drawn as a chip. */
export function withMentions(text) {
  const out = [];
  let at = 0;
  let n = 0;
  for (const m of String(text).matchAll(MENTION)) {
    out.push(text.slice(at, m.index), chip(m[1], m[2], `m${n++}`));
    at = m.index + m[0].length;
  }
  return out.length ? [...out, text.slice(at)] : text;
}

/** The composer's text box, with the `@` list. Controlled: ``value`` and ``onInput(text)``. */
export class MentionBox extends Component {
  constructor(props) {
    super(props);
    this.state = { open: false, query: "", at: 0, list: null, active: 0 };
    this.el = null;
  }

  async load() {
    if (this.state.list !== null) return;
    try {
      this.setState({ list: (await get(`/api/noc/cases/${this.props.sid}/mentionable`)).mentionable });
    } catch {
      this.setState({ list: [] });
    }
  }

  typed(event) {
    const el = event.currentTarget;
    this.props.onInput(el.value);
    const m = el.value.slice(0, el.selectionStart).match(TYPING);
    if (!m) { if (this.state.open) this.setState({ open: false }); return; }
    this.setState({ open: true, query: m[2].toLowerCase(), at: el.selectionStart - m[2].length - 1, active: 0 });
    this.load();
  }

  matches() {
    const { list, query } = this.state;
    return (list || []).filter((c) => `${c.name} ${c.title || ""}`.toLowerCase().includes(query)).slice(0, 8);
  }

  pick(c) {
    const value = this.props.value;
    const caret = this.el ? this.el.selectionStart : value.length;
    const token = `@[${c.name.replace(/[[\]]/g, "")}](${c.kind}:${c.id}) `;
    const at = this.state.at;
    this.props.onInput(value.slice(0, at) + token + value.slice(caret));
    this.setState({ open: false });
    globalThis.setTimeout(() => {
      if (!this.el) return;
      this.el.focus();
      this.el.setSelectionRange(at + token.length, at + token.length);
    }, 0);
  }

  key(event) {
    const items = this.state.open ? this.matches() : [];
    if (!items.length) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      this.setState({ active: (this.state.active + step + items.length) % items.length });
    } else if (event.key === "Enter" || event.key === "Tab") {
      event.preventDefault();
      this.pick(items[this.state.active] || items[0]);
    } else if (event.key === "Escape") {
      event.preventDefault();
      this.setState({ open: false });
    }
  }

  render({ id, value, placeholder }, st) {
    const items = st.open ? this.matches() : [];
    const listId = `${id}-mentions`;
    return html`<div class="mention-box">
      <textarea id=${id} ref=${(el) => { this.el = el; }} rows="3" maxlength="8000"
        placeholder=${placeholder} value=${value} role="combobox" aria-autocomplete="list"
        aria-expanded=${st.open ? "true" : "false"} aria-controls=${listId}
        aria-activedescendant=${items.length ? `${listId}-${st.active}` : undefined}
        onInput=${(e) => this.typed(e)} onKeyDown=${(e) => this.key(e)}
        onBlur=${() => globalThis.setTimeout(() => this.setState({ open: false }), 150)}></textarea>
      ${st.open ? html`<ul id=${listId} class="mention-list" role="listbox" aria-label="Mention someone">
        ${st.list === null ? html`<li class="muted">Reading who you can mention…</li>`
          : !items.length ? html`<li class="muted">Nobody matches “${st.query}”.</li>`
          : items.map((c, i) => html`<li key=${`${c.kind}${c.id}`} id=${`${listId}-${i}`} role="option"
              aria-selected=${i === st.active ? "true" : "false"} class=${cx("mention-opt", i === st.active && "on")}
              onMouseDown=${(e) => { e.preventDefault(); this.pick(c); }}>
              <span class=${cx("mention-mark", `mention-${c.kind}`)} aria-hidden="true">${c.kind === "agent" ? "AI"
                : c.name.slice(0, 1).toUpperCase()}</span>
              <b>${c.name}</b> <span class="muted">${c.title}</span></li>`)}
      </ul>` : null}
    </div>`;
  }
}

let inbox = { mentions: [], unread: 0 };
let timer = null;
const listeners = new Set();

async function poll() {
  try { inbox = await get("/api/me/mentions"); } catch { /* the next read */ }
  for (const listener of listeners) listener(inbox);
}

/** Call ``listener(inbox)`` on every read of the caller's mentions; returns the stop. */
export function watchMentions(listener) {
  listeners.add(listener);
  if (timer === null) { poll(); timer = setInterval(poll, POLL_MS); }
  return () => {
    listeners.delete(listener);
    if (!listeners.size) { clearInterval(timer); timer = null; }
  };
}

/** Mark these mentions read (none named: every one), then read them again. */
export async function markRead(ids) {
  try { await post("/api/me/mentions/read", { ids }); } catch { /* the next read shows it */ }
  await poll();
}

/** The bell's mentions: unread first, each a link to its case. */
export function MentionList({ inbox: box }) {
  if (!box.mentions.length) return null;
  return html`<div class="mention-inbox">
    <div class="mention-inbox-head"><b>Mentions</b>
      ${box.unread ? html`<button type="button" class="tap" onClick=${() => markRead(null)}>Mark all read</button>` : null}
    </div>
    <ul class="notice-list">${box.mentions.map((m) => html`<li key=${m.id} class=${cx(!m.read && "mention-unread")}>
      <a class="mention-link" href=${`#/cases/${m.situation_id}`} onClick=${() => !m.read && markRead([m.id])}>
        ${m.text}</a>
      <span class="muted" title=${timeTitle(m.created_at)}>${relative(m.created_at)}</span>
    </li>`)}</ul>
  </div>`;
}
