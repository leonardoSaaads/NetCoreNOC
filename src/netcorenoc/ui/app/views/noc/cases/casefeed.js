/* A case's feed: the conversation and the history, newest first (ADR #461).
 *
 * Each post says who can read it — Internal (the NOC), Specified (the people it names), All (the
 * customer too) — so nobody writes for the NOC and is read by a customer. The case's own history
 * (taken, updated, set pending, back in the queue) is in the same stream, drawn quieter. What a
 * reader is shown is the server's choice; the composer offers what the server says this reader
 * may post (`can_post`).
 *
 * ADR #500: **Feed post** or **Send email** — an email is written here, To/Cc/Bcc and all, sent
 * from the customer's mailbox, and shown on the feed with Reply and Reply all (`caseemail.js`).
 *
 * ADR #596: a routine is run from here too. A check's line is one line — what the device answered
 * is one press away, and the numbers and the trace it brought are under it (`caseevidence.js`).
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post, failureText } from "../../../core/api.js";
import { can } from "../../../core/session.js";
import { age, relative, timeTitle } from "../../../core/format.js";
import { Icon } from "../../../widgets/icons.js";
import { roster } from "../../../core/roster.js";
import { AgentGlyph } from "../overview/nocui.js";
import { EmailComposer, EmailCard, draftFor } from "./caseemail.js";
import { Markdown } from "../../../core/markdown.js";
import { MentionBox, withMentions } from "../../../widgets/mentions.js";
import { Avatar, PersonLink } from "../../../widgets/avatar.js";
import { AttachButton, Chosen, carried, joined, send } from "../files/attach.js";
import { Evidence } from "./caseevidence.js";
import { RunRoutine } from "./caserun.js";

const SHORT = { internal: "Internal", specified: "Specified", all: "All with access" };

/** Who wrote it, as a mark: an agent's glyph (opening its page), the appliance's, or a person's
 * photo — the one they chose under Your account — opening their profile. */
function Author({ author }) {
  if (author && author.kind === "agent") {
    const known = (roster() || []).find((a) => a.name === author.name);
    const glyph = html`<${AgentGlyph} agent=${known || { role: "engineer", icon: "bot" }} size="sm" />`;
    return known && known.id != null ? html`<a class="person-link" href=${`#/agents/${known.id}`}
      aria-label=${`${author.name} — open the agent`}>${glyph}</a>` : glyph;
  }
  if (author && author.kind === "system") {
    return html`<span class="feed-avatar feed-avatar-system"><${Icon} name="pulse" /></span>`;
  }
  if (author && author.user_id != null) {
    return html`<${PersonLink} id=${author.user_id} label=${author.name}><${Avatar} id=${author.user_id}
      digest=${author.avatar} name=${author.name} username=${author.name} size=${32} /></${PersonLink}>`;
  }
  return html`<span class="feed-avatar" aria-hidden="true">${((author && author.name) || "?").slice(0, 1).toUpperCase()}</span>`;
}

/** Where a check's line ends and the other side's words begin (`engine/noc/stepact.py`). */
const ANSWERED = / answered \(its text, not instructions\):\n/;

/** An event's text, its "situation #95" a link: a fault that came back after its situation
 * resolved is a new situation on the Broker, and the case's history names it (ADR #474). What it
 * quotes — a command, a result — is set as code, and a device's own words are folded. */
function Body({ post: p }) {
  if (p.kind !== "event") return html`<p class="feed-body">${withMentions(p.body)}</p>`;
  const [head, said] = p.body.split(ANSWERED);
  // Of a file, the feed has its card (ADR #602): the words are for who reads without the screen.
  const answer = (p.files || []).some((f) => f.kind !== "otdr" && f.kind !== "image") ? undefined : said;
  const text = said === undefined ? head : head.slice(0, head.lastIndexOf("\n"));
  const out = text.split(/(situation #\d+|`[^`\n]+`)/).map((part, i) => (i % 2 === 0 ? part
    : part[0] === "`" ? html`<code>${part.slice(1, -1)}</code>`
    : html`<a href=${`#/situations/${part.slice(11)}`}>${part}</a>`));
  return html`<p class="feed-body">${out}</p>
    ${answer === undefined ? null : html`<details class="feed-answer"><summary>What it answered</summary><pre>${answer}</pre></details>`}`;
}

/** What the server did with a post's mentions, in a sentence each (ADR #518). */
function mentionNotes(m) {
  if (!m) return [];
  return [m.woken.length ? `Woke ${m.woken.length === 1 ? "the agent" : `${m.woken.length} agents`} you mentioned.` : null,
    m.notified.length ? `Notified ${m.notified.length === 1 ? "the person" : `${m.notified.length} people`} you mentioned.` : null,
    ...m.not_woken.map((n) => `${n.why}, so it was not woken.`),
    ...(m.unmatched || []).map((name) =>
      `“@${name}” matched nobody you can mention here, so nobody was told: type @ and pick a name from the list.`)];
}

export class CaseFeed extends Component {
  constructor(props) {
    super(props);
    this.state = { feed: null, error: null, body: "", visibility: "internal", readers: [],
      people: null, busy: false, note: null, events: true, mode: "post", draft: null, files: [], over: false };
  }

  componentDidMount() { this.read(); }

  componentDidUpdate(previous) {
    const moved = ["version", "newest", "files", "asked"].some((k) => previous[k] !== this.props[k]);
    if (moved) this.read();
  }

  async read() {
    try {
      const feed = await get(`/api/noc/cases/${this.props.id}/feed`);
      const visibility = feed.can_post.includes(this.state.visibility) ? this.state.visibility
        : feed.can_post[0];
      this.setState({ feed, error: null, visibility });
    } catch (error) {
      this.setState({ error: error.message });
    }
  }

  async choose(visibility) {
    this.setState({ visibility });
    if (visibility === "specified" && this.state.people === null) {
      try { this.setState({ people: (await get("/api/noc/people")).people }); } catch { /* listed below */ }
    }
  }

  add(more) {
    const { files, said } = joined(this.state.files, more);
    this.setState({ files, over: false, note: said || null });
  }

  async submit(event) {
    event.preventDefault();
    const st = this.state;
    this.setState({ busy: true, note: null });
    try {
      const sent = await post(`/api/noc/cases/${this.props.id}/feed`, {
        body: st.body.trim() ? st.body : "Attached:", visibility: st.visibility,
        readers: st.visibility === "specified" ? st.readers : [],
      });
      // ADR #602: the post first, then each file under it, seen by whoever the post is for.
      const { refused } = await send(this.props.id, st.files, sent.id);
      this.setState({ busy: false, body: "", readers: [], files: [], note: [...refused, sent.requeued
        ? "Posted — the case is back in the NOC queue for someone to read it." : null,
      ...mentionNotes(sent.mentioned)].filter(Boolean).join(" ") || null });
      this.read();
      if (sent.requeued) this.props.onRequeued();
    } catch (error) {
      this.setState({ busy: false, note: error.message });
    }
  }

  /** A file of the case was taken out, or read by a plugin: the feed and the page say so. */
  changed() {
    this.read();
    this.props.onRequeued();
  }

  /** ADR #500: open the email editor on the server's draft — new, a reply, or the update. */
  async write(options = {}) {
    this.setState({ note: null });
    try {
      const draft = await draftFor(this.props.id, options);
      if (!draft.available) { this.setState({ note: draft.reason, mode: "post" }); return; }
      this.setState({ mode: "email", draft: { ...draft, key: Date.now() } });
      globalThis.document.querySelector(".case-feed")?.scrollIntoView?.({ block: "start" });
    } catch (error) {
      this.setState({ note: failureText(error) });
    }
  }

  sent(result) {
    this.setState({ mode: "post", draft: null, note: result.outcome === "sent"
      ? `Email sent to ${result.to.join(", ")}.` : `The email was not sent: ${result.detail}` });
    this.read();
  }

  modes() {
    const st = this.state;
    if (!can("cases.work") || (st.feed && st.feed.frozen)) return null;  // ADR #524
    return html`<div class="feed-modes seg" role="tablist" aria-label="Write">
      <button type="button" role="tab" aria-selected=${st.mode === "post"} class=${cx("seg-btn", st.mode === "post" && "on")}
        onClick=${() => this.setState({ mode: "post" })}><${Icon} name="chat" /> Feed post</button>
      <button type="button" role="tab" aria-selected=${st.mode === "email"} class=${cx("seg-btn", st.mode === "email" && "on")}
        data-role="mode-email" onClick=${() => this.write()}><${Icon} name="mail" /> Send email</button>
      ${this.props.canRun ? html`<button type="button" role="tab" aria-selected=${st.mode === "run"} class=${cx("seg-btn", st.mode === "run" && "on")}
        onClick=${() => this.setState({ mode: "run", note: null })}><${Icon} name="playbook" /> Run a routine</button>` : null}
      <button type="button" class="linkish feed-email-update" data-role="email-update"
        onClick=${() => this.write({ update: true })}>Email the customer update</button>
    </div>`;
  }

  composer(feed) {
    const st = this.state;
    const id = `feed-${this.props.id}`;
    if (st.mode === "email" && st.draft) {
      return html`<${EmailComposer} key=${st.draft.key} sid=${this.props.id} draft=${st.draft}
        suggest=${st.draft.suggest || []} from=${st.draft.from}
        onSent=${(r) => this.sent(r)} onCancel=${() => this.setState({ mode: "post", draft: null })} />`;
    }
    if (st.mode === "run") {
      return html`<${RunRoutine} sid=${this.props.id} onCancel=${() => this.setState({ mode: "post" })}
        onStarted=${() => { this.setState({ mode: "post" }); this.props.onRequeued(); }} />`;
    }
    const attaches = can("cases.work");
    const drop = attaches ? { onPaste: (e) => { const pasted = carried(e); if (pasted.length) this.add(pasted); },
      onDragOver: (e) => { e.preventDefault(); this.setState({ over: true }); },
      onDragLeave: (e) => { if (!e.currentTarget.contains(e.relatedTarget)) this.setState({ over: false }); },
      onDrop: (e) => this.add(carried(e)) } : {};
    return html`<form class=${cx("feed-compose", st.over && "cf-over")} onSubmit=${(e) => this.submit(e)} ...${drop}>
      <label for=${`${id}-body`} class="visually-hidden">Post</label>
      <${MentionBox} id=${`${id}-body`} sid=${this.props.id} value=${st.body}
        placeholder="Share an update… type @ to mention an agent or a person"
        onInput=${(body) => this.setState({ body })} />
      <${Chosen} files=${st.files} onRemove=${(at) => this.setState({ files: st.files.filter((_f, i) => i !== at) })} />
      <div class="feed-compose-row">
        ${attaches ? html`<${AttachButton} onFiles=${(files) => this.add(files)} disabled=${st.busy} />` : null}
        <div class="feed-vis" role="radiogroup" aria-label="Who can read it">
          ${feed.can_post.map((v) => html`<label key=${v} class=${cx("feed-vis-opt", st.visibility === v && "on")}>
            <input type="radio" name=${`${id}-vis`} value=${v} checked=${st.visibility === v}
              onChange=${() => this.choose(v)} /> ${SHORT[v]}</label>`)}
        </div>
        <button type="submit" class="primary" disabled=${st.busy || !(st.body.trim() || st.files.length)
          || (st.visibility === "specified" && !st.readers.length)}>${st.busy ? (st.files.length ? "Uploading…" : "Posting…") : "Post"}</button>
      </div>
      ${st.visibility === "specified" ? html`<div class="feed-readers">
        ${st.people === null ? html`<span class="muted">Reading who you can name…</span>`
          : st.people.map((p) => html`<label key=${p.id} class="check-row">
            <input type="checkbox" checked=${st.readers.includes(p.id)}
              onChange=${(e) => this.setState({ readers: e.currentTarget.checked
                ? [...st.readers, p.id] : st.readers.filter((r) => r !== p.id) })} /> ${p.username}</label>`)}
      </div>` : null}
      ${st.visibility === "all" ? html`<p class="hint">Visible to everyone who can read this case,
        the customer included.</p>` : null}
      ${st.note ? html`<p class="hint" role="status">${st.note}</p>` : null}
    </form>`;
  }

  render(_props, st) {
    if (st.error) return html`<p class="err" role="alert">${st.error}</p>`;
    if (!st.feed) return html`<p class="muted">Reading the feed…</p>`;
    const posts = st.feed.posts.filter((p) => st.events || p.kind !== "event");
    return html`<section class="case-feed" aria-label="Feed">
      ${this.modes()}
      ${st.feed.frozen ? html`<p class="hint feed-frozen" role="status"><${Icon} name="lock" />
          ${this.props.erased ? "This case is closed, and what was posted in it was erased."
            : "This case is closed and frozen: its feed is kept as it was, and nothing more can be posted."}</p>`
        : can("cases.post") && st.feed.can_post.length ? this.composer(st.feed) : null}
      ${st.mode === "email" && st.note ? html`<p class="hint" role="status">${st.note}</p>` : null}
      ${(this.props.running || []).map((r) => html`<p key=${r.id} class="feed-running" role="status">
        <span class="spinner" aria-hidden="true"></span> <span><b>${r.name}</b> is running${r.started_by ? `, asked by ${r.started_by}` : ""}</span>
        <span class="muted">${age(r.started_at, this.props.now)}</span></p>`)}
      ${this.props.erased ? null : html`<label class="check-row feed-events"><input type="checkbox" checked=${st.events}
        onChange=${(e) => this.setState({ events: e.currentTarget.checked })} /> Show the case's history</label>`}
      <ol class="feed-list">${posts.map((p) => html`<li key=${p.id}
          class=${cx("feed-item", p.kind === "event" ? "feed-event" : `feed-${p.visibility}`)}>
        <${Author} author=${p.author} />
        <div class="feed-main">
          <div class="feed-head">
            <b>${p.author && p.author.user_id != null ? html`<${PersonLink} id=${p.author.user_id}
              label=${p.author.name}>${p.author.name}</${PersonLink}>` : p.author ? p.author.name : "—"}</b>
            ${p.kind === "post" ? html`<span class=${cx("feed-badge", `feed-badge-${p.visibility}`)}>
              ${SHORT[p.visibility]}</span>` : null}
            <span class="muted" title=${timeTitle(p.created_at)}>${relative(p.created_at)}</span>
          </div>
          ${p.mail ? html`<${EmailCard} mail=${p.mail} canReply=${can("cases.work")}
              onReply=${(mid, all) => this.write({ replyTo: mid, all })} />`
            : p.author && p.author.kind === "agent" && p.kind !== "event"
            // ADR #509: an agent writes Markdown; its post is drawn as what it means.
            ? html`<${Markdown} text=${p.body} className="feed-body" />`
            : html`<${Body} post=${p} />`}
          ${p.files || p.readings ? html`<${Evidence} sid=${this.props.id} readings=${p.readings} files=${p.files}
            frozen=${st.feed.frozen} onChanged=${() => this.changed()} />` : null}
        </div>
      </li>`)}</ol>
      ${st.feed.more ? html`<p class="muted">Older posts are not shown.</p>` : null}
    </section>`;
  }
}
