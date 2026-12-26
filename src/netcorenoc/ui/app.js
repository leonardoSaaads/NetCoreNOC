/* NetCoreNOC console — entry point.
 *
 * This file boots and does nothing else. It resolves a session, mounts either the sign-in card or
 * the shell, and opens the update stream. Every decision about *what a principal may see* is in
 * `app/core/router.js` and `app/core/registry.js`; every decision about *what a screen shows* is in the view
 * module that owns it.
 *
 * ## What replaced what
 *
 * v0.12.0's `ui/app.js` was 52 738 bytes with 55 top-level functions and no test executed it.
 * The replacement is a module graph: this entry point, fourteen infrastructure modules and
 * seventeen views, each under the 400-line guard `tests/repo/test_architecture.py` now applies to
 * JavaScript as well as Python. **Replacing one 52 KB file with one 52 KB file in a new syntax
 * would have been failing while appearing to succeed** (Part XI), so the shape is the deliverable
 * and the framework is only what makes the shape affordable.
 *
 * No build step, no npm, no lockfile, no bundle. `type="module"` and relative specifiers; the
 * source a maintainer edits is the source the browser runs.
 */

import { html, render } from "./app/core/dom.js";
import { get, post, setUnauthenticatedHandler } from "./app/core/api.js";
import { setSession, session } from "./app/core/session.js";
import { Login } from "./app/signin/login.js";
import { backWhereItWas, signedOutHere } from "./app/signin/sso.js";
import { Shell } from "./app/shell/shell.js";
import * as store from "./app/core/store.js";
import { apply as applyTheme } from "./app/core/theme.js";
import { currentFragment } from "./app/core/router.js";

const POLL_INTERVAL_MS = 2500;
const ROOT_ID = "root";

let stream = null;
let pollTimer = null;

function root() { return globalThis.document.getElementById(ROOT_ID); }

/** Mount whatever the current session says should be on screen. */
function draw() {
  const active = session();
  if (!active) {
    render(html`<${Login} onSignedIn=${signedIn} mustChange=${false} />`, root());
    return;
  }
  if (active.mustChangePassword) {
    render(html`<${Login} onSignedIn=${signedIn} mustChange=${true} />`, root());
    return;
  }
  render(html`<${Shell} onSignOut=${signOut} />`, root());
}

async function signedIn(me) {
  setSession(me);
  if (session().mustChangePassword) { draw(); return; }
  backWhereItWas();
  draw();
  startStream();
  await poll();
}

async function signOut() {
  try { await post("/api/logout", {}); } catch { /* the session is going away regardless */ }
  stopStream();
  store.reset();
  setSession(null);
  signedOutHere();
  // A signed-out browser must not sit on a deep link it can no longer resolve.
  globalThis.location.hash = "";
  draw();
}

/* ---------- live updates: SSE primary, polling fallback ---------- */

// ADR #496: the shell moved to another broker's screens; the stream re-opens on that network.
store.onBrokerChange(() => { if (session() && !session().mustChangePassword) { startStream(); poll(); } });

function startStream() {
  stopStream();
  try {
    stream = new globalThis.EventSource(`/api/events${store.brokerQuery("?")}`);
    stream.addEventListener("update", (event) => {
      try { store.applyUpdate(JSON.parse(event.data)); store.setConnection("live"); }
      catch { /* a malformed frame is not a reason to tear down the stream */ }
    });
    stream.onerror = () => { stopStream(); startPolling(); };
  } catch {
    startPolling();
  }
}

function stopStream() {
  if (stream) { stream.close(); stream = null; }
  if (pollTimer) { globalThis.clearInterval(pollTimer); pollTimer = null; }
}

function startPolling() {
  if (pollTimer) return;
  store.setConnection("polling");
  pollTimer = globalThis.setInterval(poll, POLL_INTERVAL_MS);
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
    if (!stream) store.setConnection("polling");
  } catch {
    store.setConnection("error");
  }
}

/* ---------- boot ---------- */

setUnauthenticatedHandler(() => {
  stopStream();
  store.reset();
  setSession(null);
  draw();
});

export async function boot() {
  applyTheme();
  let me = null;
  // **The `catch` covers the request and nothing else.** Wrapping the render in it too would mean
  // that any error inside a screen sent the operator to the sign-in card — a console that
  // silently logs you out when a component throws, during the incident that made the component
  // throw. A render error must surface as an error, not as a session that appears to have ended.
  try {
    me = await get("/api/me");
  } catch {
    setSession(null);
    draw();
    return;
  }
  await signedIn(me);
}

/** Exported for the harness, which awaits it rather than racing the module's own boot. */
export const booted = boot();

/** Read once so an unused import cannot hide a routing module that failed to load. */
void currentFragment;
