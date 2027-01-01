/* The scenario of a customer's plugins (ADR #579): the shelf in a tab, the screen a document draws,
 * the question before it is trusted, and a routine's step that uses one.
 *
 * `run.mjs` spreads it among its own, as `sso.mjs`'s.
 */

import { settle } from "./env.mjs";

const text = (node) => (node ? node.textContent.replace(/\s+/g, " ").trim() : null);

export function pluginScenarios({ boot, proofOf }) {
  return {
    /**
     * Open `params.at` and do `params.steps`, one after the other: `["press", label]`,
     * `["type", label, value]`, `["choose", label, value]`, `["submit", form's class]`,
     * `["attach", label, files]` and `["drop", selector, files]` (each `{ name, size }`),
     * `["answer", route, value]` (what the server says from now on), `["tick", ms]` (the page's
     * own next look), `["stream", "lost" | "again" | an update]` (the live stream ends, is tried
     * again, or brings news) and `["see", name]` (keep what the screen shows).
     */
    async plugins(params) {
      const env = await boot(params);
      env.navigate(params.at);
      await settle(env);
      const { document } = env;
      const all = (selector) => document.querySelectorAll(selector);
      const fire = async (node, event, patch = {}) => {
        if (!node) throw new Error(`nothing to ${event}: ${all("button").map(text).join(" | ")}`);
        Object.assign(node, patch);
        const from = env.location.hash;
        node.dispatchEvent(new env.DomEvent(event));
        await settle(env);
        // A page that moved itself hears of it from the browser, as `env.navigate` does.
        if (env.location.hash !== from) env.navigate(env.location.hash);
        await settle(env);
      };
      const field = (label) => {
        const named = all("label").find((l) => (l.getAttribute("for") || "") && text(l).startsWith(label));
        return (named && document.querySelector(`#${named.getAttribute("for")}`))
          || [...all("input"), ...all("select"), ...all("textarea")].findLast((n) => n.getAttribute("aria-label") === label)
          || all("label").filter((l) => text(l).startsWith(label))
            .map((l) => l.querySelector("input") || l.querySelector("textarea") || l.querySelector("select")).findLast(Boolean);
      };
      const seen = {};
      const steps = {
        press: async (label) => {
          const chip = all(".plg-chip input").find((n) => text(n.parentNode) === label);
          if (chip) await fire(chip, "change", { checked: !chip.checked });
          else await fire([...all("button"), ...all("a")].find((n) => text(n).startsWith(label)
            || text(n.querySelector(".kind-card-text b")) === label || n.getAttribute("aria-label") === label), "click");
        },
        type: (label, value) => fire(field(label), "input", { value }),
        choose: (label, value) => fire(field(label), "change", { value }),
        attach: (label, files) => fire(field(label), "change", { files }),
        drop: async (selector, files) => {
          const event = Object.assign(new env.DomEvent("drop"), { dataTransfer: { files } });
          document.querySelector(selector).dispatchEvent(event);
          await settle(env);
        },
        submit: (name) => fire(document.querySelector(`${name} form`) || document.querySelector(`form${name}`), "submit"),
        answer: async (route, value) => { env.network.routes[route] = value; },
        tick: async (ms) => {
          const at = env.timers.findLastIndex((t) => t.ms >= ms && t.ms < ms + 1000);
          if (at < 0) throw new Error(`nothing waits ${ms} ms`);
          const [timer] = env.timers.splice(at, 1);
          await timer.fn();
          await settle(env);
        },
        stream: async (what) => {
          if (what === "lost") env.eventSources.at(-1).onerror();
          else if (what === "again") env.timers.findLast((t) => t.kind === "timeout" && t.ms >= 15000).fn();
          else env.eventSources.at(-1).emit("update", what);
          await settle(env);
        },
        see: async (name) => {
          seen[name] = {
            screen: text(document.querySelector(".view")),
            hash: env.location.hash,
            shelf: all("a.plg-card").map(text),
            choices: all(".plg-choice").map((n) => text(n.querySelector(".kind-card-text b"))),
            fields: all(".plg-form .plg-field").map((n) => text(n.querySelector("label") || n)),
            values: all(".plg-form input").map((n) => n.value).filter(Boolean),
            trust: text(document.querySelector(".plg-trust")),
            verdict: text(document.querySelector(".plg-verdict")),
            preview: all(".plg-side label").map(text),
            options: all("option").map(text),
            buttons: all("button").map(text),
            pictures: all("img").length,
            live: text(document.querySelector(".conn")),
            streams: env.eventSources.map((e) => (e.closed ? "closed" : "open")),
            links: all(".view a").map((n) => n.getAttribute("href")),
          };
        },
      };
      for (const [step, ...given] of params.steps) await steps[step](...given);
      return {
        ...seen,
        posts: env.network.requests.filter((r) => r.method === "POST")
          .map((r) => ({ path: r.path, body: r.body })),
        reads: env.network.requests.filter((r) => r.method === "GET").map((r) => r.path),
        files: env.files,
        proof: proofOf(env),
      };
    },
  };
}
