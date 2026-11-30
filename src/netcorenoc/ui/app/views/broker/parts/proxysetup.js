/* A proxy broker's two panels: is its proxy working, and how to install it (ADR #512).
 *
 * **Health** reads what the proxy reports, as Zabbix's proxy list shows its last contact and queue:
 * when it last called and from which host, its version, how many traps it forwarded, how many
 * wait on its disk and how many it dropped, and the identifier of the last `netcorenoc-proxy test`
 * that reached this broker — the same one the test printed on the proxy's host. A proxy that never
 * called, or went quiet, says what to run.
 *
 * **Install** gives the three ways in tabs — Linux (one installer, a systemd service), Windows (a
 * scheduled task) and Docker — with this appliance's address filled in, the downloads it serves at
 * `/proxy/`, the SHA-256 to compare, and the guide. The token is never in a command: the installer
 * asks for it on the proxy's host.
 */

import { html, Component, cx } from "../../../dom.js";
import { Icon } from "../../../icons.js";
import { count, relative, timeTitle } from "../../../format.js";

const TABS = [["linux", "Linux", "terminal"], ["windows", "Windows", "cpu"], ["docker", "Docker", "network"]];

function commands(tab, origin) {
  if (tab === "windows") {
    return `Invoke-WebRequest ${origin}/proxy/install.ps1 -OutFile install.ps1
powershell -ExecutionPolicy Bypass -File .\\install.ps1 -Server ${origin}`;
  }
  if (tab === "docker") {
    return `curl -fsSLO ${origin}/proxy/netcorenoc-proxy.pyz
curl -fsSLO ${origin}/proxy/Dockerfile
docker build -t netcorenoc-proxy .
printf '%s\\n' 'ncp_…' > proxy.token && chmod 600 proxy.token
docker run -d --name netcorenoc-proxy --restart unless-stopped -p 162:1162/udp \\
  -e NETCORENOC_PROXY_SERVER=${origin} \\
  -v "$PWD/proxy.token:/run/secrets/proxy.token:ro" \\
  -v netcorenoc-proxy:/var/lib/netcorenoc-proxy netcorenoc-proxy`;
  }
  return `curl -fsSLO ${origin}/proxy/install.sh
sudo sh install.sh --server ${origin}`;
}

const NOTES = {
  linux: "Needs Python 3.10+ and systemd. It asks for the token (not shown as you paste it), installs the service netcorenoc-proxy as its own user, then tests every step to this server.",
  windows: "In PowerShell as Administrator; needs Python 3.10+ from python.org. It asks for the token, registers the task “NetCoreNOC Proxy” (at boot, as SYSTEM), opens UDP 162 and tests.",
  docker: "Paste the token into proxy.token first. The buffer lives in the volume, so waiting traps survive a new container. Then: docker exec netcorenoc-proxy netcorenoc-proxy test",
};

class Copy extends Component {
  async copy() {
    try {
      await globalThis.navigator.clipboard.writeText(this.props.text);
      this.setState({ said: "Copied" });
    } catch {
      this.setState({ said: "Select and copy" });
    }
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.setState({ said: null }), 2500);
  }

  componentWillUnmount() { clearTimeout(this.timer); }

  render(_props, { said }) {
    return html`<button type="button" class="btn-ghost px-copy" onClick=${() => this.copy()}>
      <${Icon} name=${said === "Copied" ? "check" : "copy"} /> ${said || "Copy"}</button>`;
  }
}

/** The three ways to install the proxy, this appliance's address filled in. */
export class ProxyInstall extends Component {
  constructor(props) {
    super(props);
    this.state = { tab: "linux", sha: null };
  }

  async componentDidMount() {
    try {
      const sums = await (await fetch("/proxy/SHA256SUMS", { credentials: "same-origin" })).text();
      const line = sums.split("\n").find((l) => l.endsWith("  netcorenoc-proxy.pyz"));
      this.setState({ sha: line ? line.split(" ")[0] : null });
    } catch { /* the sum is a convenience; the installer checks it anyway */ }
  }

  render(_props, { tab, sha }) {
    const origin = (globalThis.location && globalThis.location.origin) || "https://noc.example.com";
    const text = commands(tab, origin);
    return html`<div class="px-install">
      <div class="access-tabs" role="tablist" aria-label="Install the proxy on">
        ${TABS.map(([id, label, icon]) => html`<button type="button" role="tab" key=${id}
          aria-selected=${tab === id} class=${cx("access-tab", tab === id && "on")}
          onClick=${() => this.setState({ tab: id })}><${Icon} name=${icon} /> ${label}</button>`)}
      </div>
      <div class="px-cmd-wrap"><pre class="mono brk-cmd px-cmd">${text}</pre><${Copy} text=${text} /></div>
      <p class="muted px-note">${NOTES[tab]}</p>
      <div class="px-links">
        <a href="/proxy/netcorenoc-proxy.pyz" download><${Icon} name="download" /> netcorenoc-proxy.pyz</a>
        <a href="/proxy/README.md" target="_blank" rel="noopener"><${Icon} name="book" /> Guide & troubleshooting</a>
        <a href="/proxy/SHA256SUMS" target="_blank" rel="noopener"><${Icon} name="shield" /> SHA256SUMS</a>
      </div>
      ${sha ? html`<p class="px-sha muted">SHA-256 of this build: <code class="mono">${sha}</code></p>` : null}
    </div>`;
  }
}

/** Whether the proxy works, from what it reports; what to run when it does not. */
export function ProxyHealth({ broker: b }) {
  const fact = (label, value, title) => html`<div class="px-fact"><dt>${label}</dt><dd title=${title || ""}>${value}</dd></div>`;
  if (!b.proxy_seen_at) {
    return html`<div class="px-empty"><${Icon} name="info" />
      <span><b>Its proxy has not connected yet.</b> Install it on a host in this network (below);
        it calls in within a minute and runs a test you will see here.</span></div>`;
  }
  const quiet = b.status === "silent";
  return html`<div class="px-health">
    ${quiet ? html`<p class="px-warn" role="status"><${Icon} name="warn" /> Silent for over 3 minutes — it
      calls every minute. On its host run <code class="mono">netcorenoc-proxy test</code>; it names the step that fails.</p>` : null}
    <dl class="px-facts">
      ${fact("Last contact", relative(b.proxy_seen_at), timeTitle(b.proxy_seen_at))}
      ${fact("Host", html`${b.proxy_host || "—"}${b.proxy_address ? html` <span class="muted">${b.proxy_address}</span>` : null}`)}
      ${fact("Version", b.proxy_version ? `v${b.proxy_version}` : "—")}
      ${fact("Forwarded", count(b.proxy_seq ?? 0))}
      ${fact("Waiting on its disk", b.proxy_backlog == null ? "—" : html`<span class=${cx(b.proxy_backlog > 0 && "px-num-warn")}>${count(b.proxy_backlog)}</span>`)}
      ${fact("Dropped (buffer full)", b.proxy_dropped == null ? "—" : html`<span class=${cx(b.proxy_dropped > 0 && "px-num-bad")}>${count(b.proxy_dropped)}</span>`)}
      ${fact("Last test", b.proxy_probe ? html`<code class="mono">${b.proxy_probe}</code> · ${relative(b.proxy_probe_at)}` : "none yet", b.proxy_probe_at ? timeTitle(b.proxy_probe_at) : "")}
      ${b.proxy_token_hint ? fact("Token", html`<code class="mono">…${b.proxy_token_hint}</code>`) : null}
    </dl>
  </div>`;
}
