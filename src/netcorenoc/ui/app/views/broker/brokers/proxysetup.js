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
 * `/proxy/`, and the guide. Every download is checked against the SHA-256 this page shows *before*
 * it runs (ADR #527): the page reached the admin over the console's own session, so a file changed
 * on the way to the customer's host fails the check instead of running as root. The token is never
 * in a command: the installer asks for it on the proxy's host.
 */

import { html, Component, cx } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";
import { count, relative, timeTitle } from "../../../core/format.js";

const TABS = [["linux", "Linux", "terminal"], ["windows", "Windows", "cpu"], ["docker", "Docker", "network"]];

/** The commands for one tab. With the console's sums (`sums`, name → SHA-256) each download is
 *  checked against what this page shows before it runs — the installer runs as root/Administrator,
 *  so a changed one must fail here, not after (ADR #527). */
function commands(tab, origin, sums) {
  const sha = (name) => sums[name] || "<SHA-256 from SHA256SUMS>";
  if (tab === "windows") {
    return `Invoke-WebRequest ${origin}/proxy/install.ps1 -OutFile install.ps1 -UseBasicParsing
if ((Get-FileHash install.ps1).Hash -ne '${sha("install.ps1")}') { throw 'install.ps1 is not the one this console shows' }
powershell -ExecutionPolicy Bypass -File .\\install.ps1 -Server ${origin} -Sha256 ${sha("netcorenoc-proxy.pyz")}`;
  }
  if (tab === "docker") {
    return `curl -fsSLO ${origin}/proxy/netcorenoc-proxy.pyz -O ${origin}/proxy/Dockerfile
printf '%s  %s\\n' ${sha("netcorenoc-proxy.pyz")} netcorenoc-proxy.pyz ${sha("Dockerfile")} Dockerfile | sha256sum -c -
docker build --build-arg PROXY_SHA256=${sha("netcorenoc-proxy.pyz")} -t netcorenoc-proxy .
(umask 077; printf '%s\\n' 'ncp_…' > proxy.token) && sudo chown 10162 proxy.token
docker run -d --name netcorenoc-proxy --restart unless-stopped \\
  --network host --read-only --cap-drop ALL --security-opt no-new-privileges \\
  -e NETCORENOC_PROXY_SERVER=${origin} \\
  -v "$PWD/proxy.token:/run/secrets/proxy.token:ro" \\
  -v netcorenoc-proxy:/var/lib/netcorenoc-proxy netcorenoc-proxy`;
  }
  return `curl -fsSLO ${origin}/proxy/install.sh
echo '${sha("install.sh")}  install.sh' | sha256sum -c - \\
  && sudo sh install.sh --server ${origin} --sha256 ${sha("netcorenoc-proxy.pyz")}`;
}

const NOTES = {
  linux: "Needs Python 3.10+ and systemd. The installer is checked against this page before it runs as root; it asks for the token (not shown as you paste it), installs the service netcorenoc-proxy as its own user, then tests every step to this server. A private CA: add --ca-file ca.pem.",
  windows: "In PowerShell as Administrator; needs Python 3.10+ from python.org. The installer is checked against this page first; it asks for the token, registers the task “NetCoreNOC Proxy” (at boot, as SYSTEM), opens UDP 162 and tests.",
  docker: "Both files are checked against this page, and the build refuses another proxy. Paste the token into proxy.token first. Host networking keeps each device's own address; the proxy listens on UDP 1162 (devices to 1162, or redirect 162 — see the guide). Then: docker exec netcorenoc-proxy netcorenoc-proxy test",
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
    this.state = { tab: "linux", sums: {} };
  }

  async componentDidMount() {
    try {
      const text = await (await fetch("/proxy/SHA256SUMS", { credentials: "same-origin" })).text();
      const sums = Object.fromEntries(text.split("\n").map((l) => l.match(/^([0-9a-f]{64}) {2}(\S+)$/))
        .filter(Boolean).map(([, hash, name]) => [name, hash]));
      this.setState({ sums });
    } catch { /* the sum is a convenience; the installer checks it anyway */ }
  }

  render(_props, { tab, sums }) {
    const origin = (globalThis.location && globalThis.location.origin) || "https://noc.example.com";
    const text = commands(tab, origin, sums);
    const sha = sums["netcorenoc-proxy.pyz"];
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
      ${sha ? html`<p class="px-sha muted">SHA-256 of this build: <code class="mono">${sha}</code> — the
        same on the proxy's host (<code class="mono">sha256sum</code>) means it is this appliance's.
        On the host, <code class="mono">netcorenoc-proxy report</code> gives one page to send to the
        NOC, without the token.</p>` : null}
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
