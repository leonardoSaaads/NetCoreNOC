/* The live updates: the stream, and the polling that stands in for it (ADR #615).
 *
 * What the console shows of the network arrives here and goes to the store; no screen reads it for
 * itself. A stream that ends is opened again after a while, and until its first update says that it
 * is really back the same three things are asked for by the clock.
 */

import { get } from "./api.js";
import { can, session } from "./session.js";
import * as store from "./store.js";

const POLL_INTERVAL_MS = 2500;
const STREAM_AGAIN_MS = 15000;

let stream = null;
let pollTimer = null;
let againTimer = null;

// ADR #496: the shell moved to another broker's screens; the stream re-opens on that network.
store.onBrokerChange(() => { if (session() && !session().mustChangePassword) startUpdates(); });

/** The stream open, and everything read once: what there is to wait for on a first screen. */
export function startUpdates() {
  stopUpdates();
  openStream();
  return poll();
}

/** Open the stream. The polling, if any, goes on until the first update says it is really back. */
function openStream() {
  againTimer = null;
  try {
    stream = new globalThis.EventSource(`/api/events${store.brokerQuery("?")}`);
    stream.addEventListener("update", (event) => {
      stopPolling();
      try { store.applyUpdate(JSON.parse(event.data)); store.setConnection("live"); }
      catch { /* a malformed frame is not a reason to tear down the stream */ }
    });
    stream.onerror = () => { closeStream(); startPolling(); };
  } catch {
    startPolling();
  }
}

function closeStream() {
  if (stream) { stream.close(); stream = null; }
}

function stopPolling() {
  if (pollTimer) { globalThis.clearInterval(pollTimer); pollTimer = null; }
}

export function stopUpdates() {
  closeStream();
  stopPolling();
  if (againTimer) { globalThis.clearTimeout(againTimer); againTimer = null; }
}

/** Poll, and try the stream again: a new leader or a proxy ends it, and neither is for good.
 *  Not all at once: every console on the appliance lost it in the same second. */
function startPolling() {
  if (!pollTimer) {
    store.setConnection("polling");
    pollTimer = globalThis.setInterval(poll, POLL_INTERVAL_MS);
  }
  if (can("events.stream")) againTimer ??= globalThis.setTimeout(openStream, STREAM_AGAIN_MS * (1 + Math.random()));
}

/**
 * One read of the three live things.
 *
 * Every screen renders from the store, so this is the only place the live triple is fetched; a
 * screen that needs something else fetches it itself (principle 4, applied to the client).
 */
async function poll() {
  if (!session()) return;
  const broker = store.get().broker;
  try {
    const [stats, graph, situations] = await Promise.all([
      get(`/api/stats${store.brokerQuery("?")}`),
      get(`/api/graph${store.brokerQuery("?")}`),
      // v0.16.0: no status filter — three tabs filter this page client-side, and the correlator
      // creates `new` (DECISIONS #254), so `open` would empty the default tab. Bounded at 50.
      get(`/api/situations?limit=50${store.brokerQuery("&")}`),
    ]);
    if (store.get().broker !== broker) return;  // another broker's answer, arriving late
    store.applyUpdate({ stats, graph, situations });
    if (pollTimer) store.setConnection("polling");
  } catch {
    store.setConnection("error");
  }
}
