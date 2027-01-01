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
import { startUpdates, stopUpdates } from "./app/core/updates.js";
import { apply as applyTheme } from "./app/core/theme.js";
import { currentFragment } from "./app/core/router.js";

const ROOT_ID = "root";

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
  await startUpdates();
}

async function signOut() {
  try { await post("/api/logout", {}); } catch { /* the session is going away regardless */ }
  stopUpdates();
  store.reset();
  setSession(null);
  signedOutHere();
  // A signed-out browser must not sit on a deep link it can no longer resolve.
  globalThis.location.hash = "";
  draw();
}

/* ---------- boot ---------- */

setUnauthenticatedHandler(() => {
  stopUpdates();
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
