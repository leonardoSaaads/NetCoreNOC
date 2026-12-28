/* The bell: what asks for this person, and what the appliance wants dealt with (ADRs #387, #589).
 *
 * One line each — who mentioned you on which case, what is wrong and the screen that fixes it — and
 * a × on every line. Pressing a line goes there; `api/cases/headlines.py` writes the words.
 *
 *   * **A mention** is one line a case, however many times you were named on it. It leaves once you
 *     open it, dismiss it, or its case closes; the case keeps the conversation.
 *   * **A warning** is a condition, so dismissing it hides it from you for seven days and never for
 *     good: a warning one press could silence for ever is how appliances ship insecure. It leaves
 *     by itself once it is fixed. What you hid is counted at the foot and can be shown again.
 *
 * The number on the bell counts what is new to you: mentions, and traps being lost now. Standing
 * warnings are a dot, because a number that never goes down stops being read.
 */

import { html, Component, cx } from "../core/dom.js";
import { Icon } from "../widgets/icons.js";
import { absolute, plural, relative } from "../core/format.js";
import { get, post, del } from "../core/api.js";
import { markRead, watchMentions } from "../widgets/mentions.js";
import { session } from "../core/session.js";
import { Disclosure } from "./disclosure.js";

/** Traps being lost now: the one line nobody can dismiss. The banner says it on every screen too. */
function gapOf(stats) {
  const gaps = stats?.open_ingest_gaps ?? [];
  if (!gaps.length) return null;
  const lost = gaps.reduce((n, g) => n + (g.dropped || 0), 0);
  return { key: "gap", tone: "alarm", icon: "warn", title: "Traps are being dropped now",
    sub: `${plural(lost, "event")} lost · ${[...new Set(gaps.map((g) => g.reason))].join(", ")}` };
}

/** One line a case, newest first: who named you there, and how many times. */
export function byCase(mentions) {
  const cases = new Map();
  for (const m of mentions) {
    const held = cases.get(m.situation_id);
    if (held) { held.ids.push(m.id); held.who.add(m.who); } else {
      cases.set(m.situation_id, { ids: [m.id], who: new Set([m.who]), sid: m.situation_id, title: m.title, at: m.created_at });
    }
  }
  return [...cases.values()].map((c) => {
    const [first, ...others] = c.who;
    const times = c.ids.length > 1 ? ` ${c.ids.length} times` : "";
    return { key: `case-${c.sid}`, ids: c.ids, tone: "you", icon: "chat", href: `#/cases/${c.sid}`,
      title: `${first}${others.length ? ` and ${plural(others.length, "other")}` : ""} mentioned you${times}`,
      sub: `#${c.sid} ${c.title} · ${relative(c.at)}` };
  });
}

const warningLine = (n) => ({ key: n.digest, digest: n.digest, tone: "warn", icon: n.security ? "shield" : "warn",
  href: n.href, title: n.title, hidden: n.snoozed,
  // A warning with no screen of its own has nowhere else to say the rest.
  sub: n.href ? (n.security ? "Security" : null) : n.text, full: n.text });

export class Bell extends Component {
  constructor(props) {
    super(props);
    this.state = { warnings: [], inbox: { mentions: [] }, showHidden: false, error: null };
    this.seen = null;
  }

  componentDidMount() {
    this.read();
    this.stop = watchMentions((inbox) => this.setState({ inbox }));
  }

  componentWillUnmount() { this.stop?.(); }

  /** Read again when the appliance's own warnings change, or this account does. */
  componentDidUpdate() { if (this.signature() !== this.seen) this.read(); }

  signature() { return [session()?.email, ...(this.props.stats?.warnings ?? [])].join("\n"); }

  async read() {
    this.seen = this.signature();
    try {
      const { notices } = await get("/api/notices");
      this.setState({ warnings: (notices || []).map(warningLine), error: null });
    } catch (error) {
      this.setState({ error: error.message });
    }
  }

  /** The × of these lines: a mention is read, a warning is hidden for a week. */
  async dismiss(lines) {
    const ids = lines.flatMap((l) => l.ids || []);
    const digests = lines.filter((l) => l.digest).map((l) => l.digest);
    try {
      await Promise.all([ids.length ? markRead(ids) : null,
        ...digests.map((digest) => post("/api/notices/snooze", { digest, mode: "7d" }))]);
      if (digests.length) await this.read();
    } catch (error) {
      this.setState({ error: error.message });
    }
  }

  async restore(line) {
    try {
      await del(`/api/notices/snooze/${line.digest}`);
      await this.read();
    } catch (error) {
      this.setState({ error: error.message });
    }
  }

  render({ stats }, { warnings, inbox, showHidden, error }) {
    const gap = gapOf(stats);
    const mentions = byCase(inbox.mentions);
    const live = warnings.filter((w) => !w.hidden);
    const hidden = warnings.filter((w) => w.hidden);
    const lines = [...(gap ? [gap] : []), ...mentions, ...live];
    const fresh = mentions.length + (gap ? 1 : 0);
    const label = lines.length
      ? `Notifications: ${[mentions.length && plural(mentions.length, "mention"),
        live.length + (gap ? 1 : 0) && plural(live.length + (gap ? 1 : 0), "warning")].filter(Boolean).join(", ")}`
      : "Notifications: none";
    return html`<${Disclosure} id="noticePanel" icon="bell" label=${label} title="Notifications"
        tone=${gap ? "alarm" : null} badge=${fresh || null} dot=${live.length > 0}
        acts=${mentions.length + live.length > 1 ? html`<button type="button" class="btn-ghost notice-all"
          onClick=${() => this.dismiss([...mentions, ...live])}>Clear all</button>` : null}>
      ${error ? html`<p class="err" role="alert">${error}</p>` : null}
      ${lines.length ? html`<ul class="notes">${lines.map((l) => html`<${Line} key=${l.key} line=${l}
          onDismiss=${l === gap ? null : () => this.dismiss([l])} />`)}</ul>`
        : html`<p class="notes-none"><${Icon} name="check" /> You are up to date.</p>`}
      ${hidden.length ? html`<button type="button" class="btn-ghost notes-hidden" aria-expanded=${showHidden ? "true" : "false"}
          onClick=${() => this.setState({ showHidden: !showHidden })}>${hidden.length} hidden</button>
        ${showHidden ? html`<ul class="notes notes-quiet">${hidden.map((l) => html`<${Line} key=${l.key}
          line=${{ ...l, sub: `Back ${l.hidden.until == null ? "when it changes" : absolute(l.hidden.until)}` }}
          onRestore=${() => this.restore(l)} />`)}</ul>` : null}` : null}
    <//>`;
  }
}

/** One line: pressing it goes where it is dealt with, and the × beside it puts it away. */
function Line({ line, onDismiss, onRestore }) {
  const body = html`<span class="note-mark"><${Icon} name=${line.icon} /></span>
    <span class="note-text"><b>${line.title}</b>${line.sub ? html`<small>${line.sub}</small>` : null}</span>`;
  return html`<li class=${cx("note", `note-${line.tone}`)}>
    ${line.href ? html`<a class="note-main" href=${line.href} title=${line.full}
        onClick=${() => { if (line.ids) markRead(line.ids); }}>${body}</a>` : html`<div class="note-main">${body}</div>`}
    ${onDismiss ? html`<button type="button" class="note-x" title="Dismiss" aria-label=${`Dismiss: ${line.title}`}
      onClick=${onDismiss}><${Icon} name="cross" /></button>` : null}
    ${onRestore ? html`<button type="button" class="btn-ghost" onClick=${onRestore}>Show</button>` : null}
  </li>`;
}
