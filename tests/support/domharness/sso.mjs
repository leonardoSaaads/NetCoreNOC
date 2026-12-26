/* The scenarios of single sign-on (ADRs #570-#574): the sign-in card, and Settings → Single
 * sign-on with the window a test or a confirmation opens at the provider.
 *
 * `run.mjs` spreads these among its own; what they share with it comes in as arguments, so the
 * proof that the UI really ran is the same one.
 */

import { settle } from "./env.mjs";

const text = (node) => (node ? node.textContent.replace(/\s+/g, " ").trim() : null);

export function ssoScenarios({ boot, proofOf }) {
  const hands = (env) => {
    const q = (selector) => env.document.querySelector(selector);
    const on = async (node, event, patch = {}) => {
      if (!node) throw new Error(`nothing to ${event}`);
      Object.assign(node, patch);
      node.dispatchEvent(new env.DomEvent(event));
      await settle(env);
    };
    return {
      q,
      on,
      type: (selector, value) => on(q(selector), "input", { value }),
      press: (label) => on(env.document.querySelectorAll("button")
        .find((b) => text(b).startsWith(label)), "click"),
      /** The page's next look at how the window ended. */
      tick: async () => {
        const at = env.timers.findLastIndex((t) => t.kind === "timeout" && t.ms === 1000);
        const [timer] = env.timers.splice(at, 1);
        await timer.fn();
        await settle(env);
      },
      posts: () => env.network.requests.filter((r) => r.method === "POST")
        .map((r) => ({ path: r.path, body: r.body })),
    };
  };

  return {
    /** The sign-in card: what it offers, and what pressing one of its two ways does. */
    async ssoSignIn(params) {
      const env = await boot(params);
      const { q, press, posts } = hands(env);
      const out = { card: text(q(".login-card")), hash: env.location.hash };
      if (params.press) await press(params.press);
      return {
        ...out,
        after: text(q(".login-card")),
        fields: Boolean(q("#lu")),
        refusal: text(q("#loginErr")),
        left: env.dialogCalls.filter((c) => c.kind === "assign").map((c) => c.url),
        remembered: env.cookies.value,
        posts: posts(),
        proof: proofOf(env),
      };
    },

    /**
     * Settings → Single sign-on: change a field that a test must cover, test it in a window, switch
     * it on and save. `outcomes` are the provider's answers, one per look; the save is confirmed
     * with the three fields, or — for an account of the provider's — in a second window.
     */
    async ssoSettings(params) {
      const env = await boot(params);
      env.navigate("#/settings?tab=sso");
      await settle(env);
      const { q, on, type, press, tick, posts } = hands(env);
      const out = { lines: env.document.querySelectorAll(".sso-copy code").map(text) };
      await type("#sso-client_id", params.clientId);
      out.lockedUntilTested = q("#sso-on").getAttribute("disabled") != null;
      for (const [index, outcome] of params.outcomes.entries()) {
        if (index === params.confirmAt) {
          await on(q("#sso-on"), "change", { checked: true });
          await press("Save…");
          out.asked = text(q(".stepup"));
          await press("Save");
        } else if (index === 0) {
          await press("Test the sign-in");
        }
        env.network.routes["POST /api/me/sso/flow"] = outcome;
        await tick();
        if (index === 0) out.waiting = text(q(".pw-window"));
      }
      return {
        ...out,
        report: text(q(".sso-report")),
        refused: text(q(".pw-window .err")),
        opened: env.windows.map((w) => ({ url: w.url, opener: w.opener, closed: w.closed })),
        posts: posts(),
        proof: proofOf(env),
      };
    },
  };
}
