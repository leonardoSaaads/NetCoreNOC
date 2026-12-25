/* A proxy broker's two panels: is its proxy working, and the command that installs it.
 *
 * **Health** is the path a trap travels (`proxypath.js`), then what the proxy reports (ADR #512), as
 * Zabbix's proxy list shows its last contact and queue: its host and version, how many traps it
 * forwarded, how many wait on its disk, how many it dropped, and the last `netcorenoc-proxy test`.
 *
 * **Install** is one command to copy (`proxycommand.js`, ADR #562), for Linux, Docker or Windows,
 * with this appliance's address and — when it was just issued — the token already in it. The rest
 * (the guide, the files, a private certificate) is folded: most people never need it.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";
import { CopyButton } from "../../../widgets/copy.js";
import { count, relative, timeTitle } from "../../../core/format.js";
import { address, addressProblem, command, isLoopback } from "./proxycommand.js";
import { ProxyPath } from "./proxypath.js";

const TABS = [["linux", "Linux", "terminal"], ["docker", "Docker", "box"], ["windows", "Windows", "cpu"]];
const WHERE = {
  linux: "In a terminal, on a Linux host in that network.",
  docker: "In a terminal, on a Linux host with Docker in that network.",
  windows: "In PowerShell as Administrator, on a host in that network with Python 3.10 or newer.",
};

/** The command that installs the proxy, for each kind of host. */
export class ProxyInstall extends Component {
  constructor(props) {
    super(props);
    this.state = { tab: "linux", pin: null, sha: null,
      server: (globalThis.location && globalThis.location.origin) || "https://noc.example.com" };
  }

  async componentDidMount() {
    const text = async (name) => (await fetch(`/proxy/${name}`, { credentials: "same-origin" })).text();
    try {
      const [ca, sums] = await Promise.all([text("ca.pem"), text("SHA256SUMS")]);
      const pin = ca.match(/^# (sha256\/\/[A-Za-z0-9+/]{43}=)$/m);
      const sha = sums.match(/^([0-9a-f]{64}) {2}netcorenoc-proxy\.pyz$/m);
      this.setState({ pin: pin && pin[1], sha: sha && sha[1] });
    } catch { /* the command stands without them: a public certificate needs no pin */ }
  }

  render({ token }, { tab, pin, sha, server }) {
    const origin = address(server);
    const problem = addressProblem(origin);
    const text = command(tab, { origin, token, pin: origin.startsWith("https://") ? pin : null });
    return html`<div class="px-install">
      <div class="access-tabs" role="tablist" aria-label="Install the proxy on">
        ${TABS.map(([id, label, icon]) => html`<button type="button" role="tab" key=${id}
          aria-selected=${tab === id} class=${cx("access-tab", tab === id && "on")}
          onClick=${() => this.setState({ tab: id })}><${Icon} name=${icon} /> ${label}</button>`)}
      </div>
      ${problem ? null : html`<div class="px-cmd-wrap"><pre class="mono brk-cmd px-cmd">${text}</pre>
        <${CopyButton} text=${text} primary /></div>`}
      <p class="px-where"><${Icon} name="terminal" /> <span>${WHERE[tab]}${token
        ? html` <b>The token is in the command, and is shown only now.</b>` : null}</span></p>
      <label class="px-server"><span>This appliance, as that host reaches it</span>
        <input type="text" value=${server} spellcheck=${false} autocomplete="off" inputmode="url"
          aria-invalid=${problem ? "true" : "false"}
          onInput=${(e) => this.setState({ server: e.target.value })} /></label>
      ${problem ? html`<p class="err" role="alert">${problem}</p>`
        : isLoopback(origin) ? html`<p class="px-warn" role="status"><${Icon} name="warn" />
          <span>This address works only on this same machine. For another host, write the appliance's own.</span></p>` : null}
      <details class="px-more"><summary>Files, guide and a private certificate</summary>
        <div class="px-links">
          <a href="/proxy/README.md" target="_blank" rel="noopener"><${Icon} name="book" /> Guide & troubleshooting</a>
          <a href="/proxy/netcorenoc-proxy.pyz" download><${Icon} name="download" /> netcorenoc-proxy.pyz</a>
          <a href="/proxy/SHA256SUMS" target="_blank" rel="noopener"><${Icon} name="shield" /> SHA256SUMS</a>
          ${pin ? html`<a href="/proxy/ca.pem" download><${Icon} name="lock" /> This appliance's certificate</a>` : null}
        </div>
        <p class="muted px-note">${pin
          ? "This appliance signed its own certificate: the command trusts its key and no other. On Windows, import the certificate above into Trusted Root first."
          : html`A certificate from your own CA: add <code class="mono">--cacert ca.pem</code> to curl and <code class="mono">--ca-file ca.pem</code> at the end.`}</p>
        ${sha ? html`<p class="px-sha muted">SHA-256 of the program: <code class="mono">${sha}</code></p>` : null}
      </details>
    </div>`;
  }
}

/** Whether the proxy works, from what it reports; what to run when it does not. */
export function ProxyHealth({ broker: b }) {
  const fact = (label, value, title) => html`<div class="px-fact"><dt>${label}</dt><dd title=${title || ""}>${value}</dd></div>`;
  return html`<div class="px-health">
    <${ProxyPath} broker=${b} />
    ${b.status === "silent" ? html`<p class="px-warn" role="status"><${Icon} name="warn" /> <span>It calls every minute and
      has not for over 3. On its host, <code class="mono">netcorenoc-proxy test</code> names the step that fails.</span></p>` : null}
    ${b.proxy_seen_at ? html`<dl class="px-facts">
      ${fact("Last contact", relative(b.proxy_seen_at), timeTitle(b.proxy_seen_at))}
      ${fact("Host", html`${b.proxy_host || "—"}${b.proxy_address ? html` <span class="muted">${b.proxy_address}</span>` : null}`)}
      ${fact("Version", b.proxy_version ? `v${b.proxy_version}` : "—")}
      ${fact("Forwarded", count(b.proxy_seq ?? 0))}
      ${fact("Waiting on its disk", b.proxy_backlog == null ? "—" : html`<span class=${cx(b.proxy_backlog > 0 && "px-num-warn")}>${count(b.proxy_backlog)}</span>`)}
      ${fact("Dropped (buffer full)", b.proxy_dropped == null ? "—" : html`<span class=${cx(b.proxy_dropped > 0 && "px-num-bad")}>${count(b.proxy_dropped)}</span>`)}
      ${fact("Last test", b.proxy_probe ? html`<code class="mono">${b.proxy_probe}</code> · ${relative(b.proxy_probe_at)}` : "none yet", b.proxy_probe_at ? timeTitle(b.proxy_probe_at) : "")}
      ${b.proxy_token_hint ? fact("Token", html`<code class="mono">…${b.proxy_token_hint}</code>`) : null}
    </dl>` : null}
  </div>`;
}
