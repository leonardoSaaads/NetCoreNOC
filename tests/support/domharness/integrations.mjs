/* The scenarios of NOC → Integrations (ADR #582): the choice of a kind, its form with a bot nobody
 * added to a chat yet, a refusal, a destination that is failing, and a change.
 *
 * `run.mjs` spreads these among its own, as `sso.mjs`'s.
 */

import { settle } from "./env.mjs";

const text = (node) => (node ? node.textContent.replace(/\s+/g, " ").trim() : null);

export function integrationScenarios({ boot, proofOf }) {
  return {
    /**
     * Open `params.at` and do `params.steps`, one after the other: `["press", label]`,
     * `["type", field label, value]`, `["answer", route, value]` (what the server says from now
     * on), `["tick"]` (the page's own next look) and `["see", name]` (keep what the screen shows).
     */
    async integrations(params) {
      const env = await boot(params);
      env.navigate(params.at);
      await settle(env);
      const { document } = env;
      const all = (selector) => document.querySelectorAll(selector);
      const fire = async (node, event, patch = {}) => {
        if (!node) throw new Error(`nothing to ${event}`);
        Object.assign(node, patch);
        const from = env.location.hash;
        node.dispatchEvent(new env.DomEvent(event));
        await settle(env);
        // A page that moved itself hears of it from the browser, as `env.navigate` does.
        if (env.location.hash !== from) env.navigate(env.location.hash);
        await settle(env);
      };
      const field = (label) => {
        const named = all("label").find((l) => text(l) === label);
        return named ? document.querySelector(`#${named.getAttribute("for")}`)
          : all("input").find((i) => i.getAttribute("aria-label") === label);
      };
      const seen = {};
      const steps = {
        press: async (label) => {
          const node = [...all("button"), ...all("a"), ...all(".itg-chip input")]
            .find((n) => text(n.tagName === "input" ? n.parentNode : n).includes(label));
          if (node && node.tagName === "input") await fire(node, "change", { checked: !node.checked });
          else if (node && node.getAttribute("type") === "submit") await fire(document.querySelector("form"), "submit");
          else await fire(node, "click");
        },
        type: (label, value) => fire(field(label), "input", { value }),
        answer: async (route, value) => { env.network.routes[route] = value; },
        tick: async () => {
          const at = env.timers.findLastIndex((t) => t.kind === "timeout" && t.ms === 3000);
          if (at < 0) throw new Error("the page is not looking by itself");
          const [timer] = env.timers.splice(at, 1);
          await timer.fn();
          await settle(env);
        },
        see: async (name) => {
          const submit = all("button").find((b) => b.getAttribute("type") === "submit");
          seen[name] = {
            screen: text(document.querySelector(".view")),
            lines: all(".itg-line").map(text),
            hash: env.location.hash,
            alert: text(document.querySelector("[role=\"alert\"]")),
            note: text(document.querySelector(".ok-note")),
            submit: submit && { label: text(submit), off: submit.getAttribute("disabled") != null },
            fields: Object.fromEntries(all(".itg-field label").map((l) => [text(l),
              (field(text(l)) || {}).value ?? text(field(text(l)))])),
          };
        },
      };
      for (const [step, ...given] of params.steps) await steps[step](...given);
      return {
        ...seen,
        posts: env.network.requests.filter((r) => r.method === "POST")
          .map((r) => ({ path: r.path, body: r.body })),
        proof: proofOf(env),
      };
    },
  };
}
