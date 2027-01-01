/* How an agent runs, in the hiring form (ADRs #465, #471, #477, #564): where it thinks, and with
 * whose key.
 *
 * **The providers already connected come first, and one is chosen already**: a hire with a local
 * Ollama connected used to open on Anthropic, which had no key. The others wait folded, each a way
 * to connect it; there too are the agents that run elsewhere, on a machine of their own, woken by
 * a signed webhook or coming over MCP when they decide to. A key is asked only where there is more
 * than one; it is offered by name, never shown. The model is the provider's own list, asked of it
 * with that key, or typed; a model that cannot call tools cannot work a case, and says so. Steps,
 * tokens and prices have defaults and stay folded.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { get, post } from "../../../core/api.js";
import { BrandMark } from "../../../widgets/brands.js";
import { Icon } from "../../../widgets/icons.js";
import { Fold } from "../../../widgets/fold.js";
import { OllamaModels } from "./ollamamodels.js";

/** How an agent elsewhere is reached -> its mark: a signed POST is sent; MCP is a link. */
const ELSEWHERE_ICON = { webhook: "send", external: "link" };

/** The adapter and provider a provider card stands for. */
export function runOf(provider) {
  return provider.adapter === "claude" ? { adapter: "claude", provider: "anthropic" }
    : { adapter: "openai", provider: provider.id };
}

/** The provider an agent's state names: Anthropic for `claude`, its own for `openai`. */
export function providerFor(st) {
  if (st.adapter === "claude") return "anthropic";
  return st.adapter === "openai" ? st.provider : null;
}

/** The keys of `pid` among `keys`: its own kind, and for Anthropic a plain API token too. */
const keysOf = (keys, pid) => (keys || []).filter((k) => k.kind === `ai_${pid}`
  || (pid === "anthropic" && k.kind === "api_token"));

/** What choosing a provider sets: how it runs, and the model it starts from. */
const choose = (pv) => ({ ...runOf(pv), secret_id: "", model: pv.adapter === "claude" ? pv.models[0] : "" });

export class RunSettings extends Component {
  constructor(props) {
    super(props);
    this.state = { keys: null, models: null, details: null, asking: false, error: null };
  }

  componentDidMount() { this.readKeys(); }

  componentDidUpdate(previous) {
    const { st, catalogue } = this.props;
    if (providerFor(previous.st) !== providerFor(st)) {
      this.setState({ models: null, details: null, error: null });
      if (this.state.keys) this.preselect(this.state.keys);
    }
    // A local Ollama is asked for its models as soon as it is chosen: nothing but its list is asked.
    const local = (catalogue.providers || []).find((x) => x.id === providerFor(st) && x.own_host);
    if (local && st.secret_id && st.secret_id !== previous.st.secret_id) this.ask();
  }

  /** The provider keys agents may use — read once; filtered per provider when drawn. */
  async readKeys() {
    try {
      const vault = await get("/api/noc/secrets");
      const keys = vault.secrets.filter((s) => s.agent_access
        && (s.kind.startsWith("ai_") || s.kind === "api_token"));
      this.setState({ keys });
      const { st, hiring, catalogue } = this.props;
      const connected = (catalogue.providers || []).find((pv) => keysOf(keys, pv.id).length);
      if (hiring && connected && !keysOf(keys, providerFor(st)).length) this.props.onChange(choose(connected));
      else this.preselect(keys);
    } catch {
      this.setState({ keys: [] });
    }
  }

  /** The lab found it (ADR #505): one key for this provider, and the form still asked to choose it —
   *  whenever the provider is chosen, not only when the keys were first read. */
  preselect(keys) {
    const mine = keysOf(keys, providerFor(this.props.st));
    if (mine.length === 1 && !this.props.st.secret_id) this.props.onChange({ secret_id: String(mine[0].id) });
  }

  async ask() {
    const { st } = this.props;
    this.setState({ asking: true, error: null });
    try {
      const answer = await post(`/api/noc/secrets/${Number(st.secret_id)}/models`);
      this.setState({ asking: false, models: answer.models,
        details: answer.details && answer.details.length ? answer : null });
      if (answer.recommended && !st.model) this.props.onChange({ model: answer.recommended });
    } catch (error) {
      this.setState({ asking: false, error: error.message });
    }
  }

  /** The connected providers as cards; the ones to connect, and the agents elsewhere, folded. */
  cards(st, providers, keys) {
    const here = providerFor(st);
    const shown = providers.filter((pv) => keysOf(keys, pv.id).length || (!this.props.hiring && pv.id === here));
    const rest = providers.filter((pv) => !shown.includes(pv));
    return html`<div class="run-groups">
      ${shown.length ? html`<div class="run-pick" role="radiogroup" aria-label="AI provider">
        ${shown.map((pv) => html`<button type="button" key=${pv.id} role="radio" aria-checked=${here === pv.id}
            class=${cx("run-card", here === pv.id && "on")} onClick=${() => { if (here !== pv.id) this.props.onChange(choose(pv)); }}>
          <${BrandMark} brand=${pv.id} size=${36} />
          <span><b>${pv.label}</b><span class="muted">${pv.product}</span></span>
        </button>`)}
      </div>` : html`<p class="run-none"><${Icon} name="info" /> No AI provider is connected yet: connect one, then hire.</p>`}
      <${Fold} icon=${shown.length ? "more" : "sparkle"} title=${shown.length ? "Something else" : "Connect a provider"}
          value=${shown.length ? "another provider, or a machine of its own" : "or run it on a machine of its own"}
          open=${!shown.length || !here}>
        <div class="run-pick">
          ${rest.map((pv) => html`<a key=${pv.id} class="run-card" href=${`#/providers?connect=${pv.id}`}>
            <${BrandMark} brand=${pv.id} size=${36} />
            <span><b>${pv.label}</b><span class="muted">Connect</span></span></a>`)}
          ${[["webhook", "Webhook", "Woken by a signed POST"],
            ["external", "MCP", "Comes when it decides"]].map(([k, label, what]) => html`<button type="button"
              key=${k} aria-pressed=${st.adapter === k} class=${cx("run-card", "run-elsewhere", st.adapter === k && "on")}
              onClick=${() => this.props.onChange({ adapter: k })}>
            <span class="run-elsewhere-mark" aria-hidden="true"><${Icon} name=${ELSEWHERE_ICON[k]} /></span>
            <span><b>${label}</b><span class="muted">${what}</span></span>
          </button>`)}
        </div>
      <//>
    </div>`;
  }

  model(p, st, provider, { models, details, asking, error }) {
    const { field, set, catalogue } = this.props;
    if (provider.adapter === "claude") {
      return html`${field(`${p}-model`, "Model", html`<select id=${`${p}-model`} value=${st.model} onChange=${set("model")}>
          ${catalogue.models.map((m) => html`<option key=${m} value=${m}>${m}</option>`)}</select>`)}
        ${field(`${p}-effort`, "Effort", html`<select id=${`${p}-effort`} value=${st.effort}
          onChange=${set("effort")}>${catalogue.efforts.map((m) => html`<option key=${m} value=${m}>${m}</option>`)}</select>`)}`;
    }
    const chosen = details && details.details.find((m) => m.name === st.model);
    return field(`${p}-model`, "Model", html`<div class="model-row">
        <input id=${`${p}-model`} list=${`${p}-models`} required maxlength="200" spellcheck=${false}
          placeholder=${`e.g. ${provider.example_model}`} value=${st.model} onInput=${set("model")} />
        <datalist id=${`${p}-models`}>${(models || []).map((m) => html`<option key=${m} value=${m} />`)}</datalist>
        <button type="button" disabled=${!st.secret_id || asking} onClick=${() => this.ask()}>
          ${asking ? "Asking…" : models ? `${models.length} model${models.length === 1 ? "" : "s"}` : "List them"}</button>
      </div>`, error || (chosen && chosen.fit !== "agents"
      ? html`<span class="warn-text">${chosen.name}: ${chosen.why}.</span>` : null));
  }

  limits(p, st, provider) {
    const { field, set } = this.props;
    const priced = provider.adapter === "claude" ? null : Number(st.price_in) || Number(st.price_out);
    const value = [`${st.max_turns} steps`, `${Math.round(Number(st.max_run_tokens) / 1000)}k tokens a run`,
      priced === null ? null : priced ? `US$ ${st.price_in} / ${st.price_out} per 1M` : "no price"].filter(Boolean).join(" · ");
    return html`<${Fold} icon="chart" title="Limits" value=${value}>
      <div class="pe-fields">
        ${field(`${p}-turns`, "Most steps per run", html`<input id=${`${p}-turns`} type="number"
          min="1" max="60" value=${st.max_turns} onInput=${set("max_turns")} />`)}
        ${field(`${p}-run-tokens`, "Most tokens per run", html`<input id=${`${p}-run-tokens`} type="number"
          min="20000" max="5000000" step="10000" value=${st.max_run_tokens} onInput=${set("max_run_tokens")} />`,
          "At the limit the run stops.")}
        ${provider.id === "ollama" ? field(`${p}-ctx`, "Context window", html`<select id=${`${p}-ctx`}
          value=${String(st.num_ctx || 16384)} onChange=${set("num_ctx")}>
            ${[8192, 16384, 32768, 65536].map((n) => html`<option key=${n} value=${String(n)}>${n / 1024}k tokens</option>`)}
          </select>`, "Larger needs more memory on that machine.") : null}
        ${priced === null ? null : html`
          ${field(`${p}-price-in`, "US$ per 1M input tokens", html`<input id=${`${p}-price-in`}
            type="number" min="0" max="1000" step="0.01" value=${st.price_in} onInput=${set("price_in")} />`)}
          ${field(`${p}-price-out`, "US$ per 1M output tokens", html`<input id=${`${p}-price-out`}
            type="number" min="0" max="1000" step="0.01" value=${st.price_out} onInput=${set("price_out")} />`)}
          ${field(`${p}-price-cached`, "US$ per 1M cached tokens", html`<input id=${`${p}-price-cached`}
            type="number" min="0" max="1000" step="0.001" placeholder="as input" value=${st.price_cached}
            onInput=${set("price_cached")} />`)}
          ${provider.own_host ? null : html`<p class="hint run-price-hint">With no price its tokens are
            counted but its spend is not, so a budget cannot stop it.</p>`}`}
      </div>
    <//>`;
  }

  render({ st, catalogue, field, set }, state) {
    const { keys, details } = state;
    const p = "agent-form";
    const providers = catalogue.providers || [];
    const pid = providerFor(st);
    const provider = providers.find((x) => x.id === pid);
    if (keys === null) return html`<p class="muted">Reading the AI providers…</p>`;
    const mine = keysOf(keys, pid);
    const local = provider && provider.own_host;
    const ready = provider && (mine.length || !this.props.hiring);
    return html`<div class="run-settings">
      ${this.cards(st, providers, keys)}
      ${ready ? html`<div class="pe-fields">
        ${mine.length === 1 && Number(st.secret_id) === mine[0].id ? null
          : field(`${p}-key`, local ? "Server" : "Key", mine.length
            ? html`<select id=${`${p}-key`} required value=${st.secret_id} onChange=${set("secret_id")}>
                <option value="">Choose…</option>
                ${mine.map((k) => html`<option key=${k.id} value=${k.id}>${local ? `${k.name} — ${k.host}:${k.port}` : k.name}</option>`)}
              </select>`
            : html`<p class="warnbox" id=${`${p}-key`}>No ${provider.label} ${local ? "server" : "key"} agents may use.${" "}
                <a href=${`#/providers?connect=${pid}`}>Connect one</a></p>`)}
        ${this.model(p, st, provider, state)}
      </div>
      ${details ? html`<div class="run-models"><${OllamaModels} answer=${details} provider=${provider}
        secretId=${Number(st.secret_id) || null}
        picked=${st.model} onPick=${(model) => this.props.onChange({ model })} /></div>` : null}
      ${this.limits(p, st, provider)}` : null}
      ${st.adapter === "webhook" ? html`<div class="pe-fields">
        ${field(`${p}-url`, "Wake-up URL", html`<input id=${`${p}-url`} type="url" required
          placeholder="https://agents.example.net/netcorenoc" value=${st.url} onInput=${set("url")} />`,
          "A signed POST says why it is woken; it never carries a credential.", true)}
        ${field(`${p}-timeout`, "Wait for an answer (s)", html`<input id=${`${p}-timeout`}
          type="number" min="1" max="30" value=${st.timeout_s} onInput=${set("timeout_s")} />`)}
      </div>` : null}
      ${st.adapter === "external" ? html`<p class="hint">It connects over MCP with its key, given once it is hired.</p>` : null}
    </div>`;
  }
}
