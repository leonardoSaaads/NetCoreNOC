/* Reading again when the alarms change, and not only when a clock says so (ADR #615).
 *
 * A circuit's state is a computed answer, so it is not in the live stream; what changes it is, and
 * the stream tells of that within two seconds. So a screen that shows such an answer reads it then
 * — no more often than every few seconds, however many alarms arrive — and once more shortly
 * after, when the ports the alarm spoke of have been looked at. The clock stays underneath, for
 * what no alarm tells and for whoever has no stream.
 */

import { get, subscribe } from "./store.js";

const APART_MS = 4000, AFTER_MS = 9000;

/** What the stream says of the alarms, as one word to compare. */
function told() {
  const { stats, situations } = get();
  return `${stats ? stats.active_alarms : ""}|${situations.map((s) => `${s.id}:${s.status}:${s.updated_at}`).join()}`;
}

/** Call `read` every `everyMs`, and when the alarms change, while the page is seen. Returns what
 *  ends it. */
export function keepFresh(read, everyMs) {
  let known = told(), last = Date.now(), soon = null, after = null;
  const again = () => { last = Date.now(); if (!globalThis.document?.hidden) read(); };
  const clock = globalThis.setInterval(again, everyMs);
  const stop = subscribe(() => {
    const now = told();
    if (now === known) return;
    known = now;
    soon ??= globalThis.setTimeout(() => { soon = null; again(); }, Math.max(0, last + APART_MS - Date.now()));
    globalThis.clearTimeout(after);
    after = globalThis.setTimeout(again, AFTER_MS);
  });
  return () => {
    stop();
    globalThis.clearInterval(clock);
    globalThis.clearTimeout(soon);
    globalThis.clearTimeout(after);
  };
}
