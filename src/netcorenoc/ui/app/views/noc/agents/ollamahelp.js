/* NOC → Agents → AI providers → Ollama: what to change when no Ollama answered (ADR #550).
 *
 * The appliance asked the host's own addresses (`host.docker.internal`, the default bridge's
 * gateway, the route's gateway) and says why none answered: the host **dropped** the connection
 * (a firewall that lets only some networks reach port 11434 — often `docker0` alone, which is why
 * another app in a container reaches Ollama and this one does not), or it **refused** it (Ollama
 * listens on 127.0.0.1, its default). Each cause gets the lines for the common hosts; the Compose
 * file names the appliance's bridge `netcorenoc0`, so a rule can name it.
 */

import { html } from "../../../core/dom.js";

export function ollamaSteps(cause, bridge, inContainer) {
  if (cause === "firewall") {
    return html`<p>The host <b>dropped</b> the connection: Ollama may be running, but a firewall on the host lets
      only some networks reach port 11434 — often <code>docker0</code> alone, which is why another app in a container
      reaches it and this one does not. This appliance comes in through the bridge <code>${bridge}</code>:</p>
      <ul class="ollama-steps">
        <li>NixOS: <code>networking.firewall.interfaces.${bridge}.allowedTCPPorts = [ 11434 ];</code></li>
        <li>Ubuntu, Debian (ufw): <code>sudo ufw allow in on ${bridge} to any port 11434 proto tcp</code></li>
        <li>Fedora, RHEL, Alma, Rocky (firewalld): <code>sudo firewall-cmd --permanent --zone=docker --add-interface=${bridge}</code>${" "}
          then <code>sudo firewall-cmd --reload</code></li>
      </ul>`;
  }
  if (cause === "loopback") {
    return html`<p>The host <b>refused</b> the connection: nothing listens on port 11434 where a container can
      reach it. Ollama listens on <code>127.0.0.1</code> by default${inContainer
        ? html`, and in a container 127.0.0.1 is the container itself` : null}.</p>
      <ul class="ollama-steps">
        <li>Linux service: <code>sudo systemctl edit ollama</code>, add <code>[Service]</code> and${" "}
          <code>Environment="OLLAMA_HOST=0.0.0.0"</code>, then <code>sudo systemctl restart ollama</code></li>
        <li>NixOS: <code>services.ollama.host = "0.0.0.0";</code></li>
        <li>By hand: <code>OLLAMA_HOST=0.0.0.0 ollama serve</code></li>
      </ul>
      <p class="muted">Ollama has no password: keep port 11434 closed to the rest of the network.</p>`;
  }
  return html`<ol class="ollama-steps">
    <li>Start it on that machine: <code>ollama serve</code></li>
    <li>Let this appliance reach it: <code>OLLAMA_HOST=0.0.0.0 ollama serve</code>${inContainer
      ? html` (NetCoreNOC runs in a container: 127.0.0.1 is the container itself)` : null}</li>
    <li>Pull a model that can call tools: <code>ollama pull qwen3:8b</code></li>
  </ol>`;
}
