/* A broker's gNMI (ADR #607): the three steps that make gNMIc's telemetry the traps it reads.
 *
 * gNMIc runs beside the devices and speaks gNMI to them; NetCoreNOC gives the configuration that
 * turns a port or a BGP session that changes into the trap the device itself would have sent. The
 * commands here carry this broker's address, and the file is this appliance's own.
 */

import { html } from "../../../core/dom.js";
import { CopyButton } from "../../../widgets/copy.js";
import { Dialog } from "../../../widgets/dialog.js";
import { partHref, trapTarget } from "../../../core/brokers.js";

const Command = ({ text }) => html`<div class="px-cmd-wrap"><pre class="mono brk-cmd px-cmd">${text}</pre>
  <${CopyButton} text=${text} /></div>`;

/** Where the collector sends its traps: the proxy of a broker that has one, else this appliance. */
function destination(broker) {
  if (broker.intake === "proxy") return { host: "PROXY-ADDRESS", port: 162 };
  const { host, ask } = trapTarget(broker.udp_port || 162);
  return { host: ask ? "BROKER-ADDRESS" : host, port: broker.udp_port || 162 };
}

export function GnmiSetup({ broker, onClose }) {
  const origin = (globalThis.location && globalThis.location.origin) || "https://noc.example.com";
  const { host, port } = destination(broker);
  return html`<${Dialog} wide=${true} icon="graph" title="gNMI, through gNMIc" sub=${broker.name} onClose=${onClose}>
    <ol class="gnmi-steps">
      <li><b>Get the configuration</b>
        <span class="muted">On a host that reaches the devices, with <a href="https://gnmic.openconfig.net/install/"
          target="_blank" rel="noopener noreferrer">gNMIc</a> installed. List your devices in it, by IP address.</span>
        <${Command} text=${`curl -fO ${origin}/proxy/gnmic.yaml`} /></li>
      <li><b>Trust that host</b>
        <span class="muted">Add its address under Trap forwarders in <a href=${partHref(broker.id, "snmp")}>this broker's SNMP</a>,
          so that each alarm is the device's and not the collector's.</span></li>
      <li><b>Run it</b>${port === 162 ? null : html` <span class="muted">Set <code>port: ${port}</code> in the file first.</span>`}
        <${Command} text=${`GNMIC_USERNAME=… GNMIC_PASSWORD=… NETCORENOC=${host} gnmic --config gnmic.yaml subscribe`} /></li>
    </ol>
    <p class="muted">Ports that go down and BGP sessions that are lost. They open the same alarms as the devices' own traps.</p>
  <//>`;
}
