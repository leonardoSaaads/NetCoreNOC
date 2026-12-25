/* The way a trap travels through a proxy, drawn and live: devices → proxy → this appliance.
 *
 * What somebody installing a proxy asks — *did it work?* — answered by a line that turns green, as
 * Zabbix's proxy list answers it with a column of ages (ADR #562). The second line is the proxy
 * calling in; the first is a trap having come through it. Each state is also in words under its
 * mark: never the colour alone.
 */

import { html, cx } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";
import { count, relative } from "../../../core/format.js";

/** What a broker's row says about its proxy: whether it calls in, and whether traps came. */
export function proxyState(b) {
  const connected = Boolean(b.proxy_seen_at);
  return { connected, silent: b.status === "silent", off: b.status === "off", traps: Number(b.proxy_seq || 0) };
}

export function ProxyPath({ broker: b, fresh }) {
  const { connected: seen, silent, off, traps } = proxyState(b);
  const connected = seen && !fresh;  // `fresh`: it was given a new token and has not called since
  const link = off ? "off" : !connected ? "wait" : silent ? "warn" : "ok";
  const words = { off: "Switched off", wait: "Waiting for it to call…", warn: `Silent since ${relative(b.proxy_seen_at)}`,
    ok: b.proxy_host || "Connected" }[link];
  const came = traps > 0 || Boolean(b.last_trap);  // a proxy installed again counts from zero
  const flow = came ? "ok" : connected ? "wait" : "idle";
  const heard = b.last_trap ? `Last trap ${relative(b.last_trap)}` : came ? `${count(traps)} trap${traps === 1 ? "" : "s"}` : "No trap yet";
  const node = (icon, label, line, tone) => html`<li class=${cx("px-node", `is-${tone}`)}>
    <span class="px-node-icon"><${Icon} name=${icon} /></span><b>${label}</b><span class="muted">${line}</span></li>`;
  return html`<ol class="px-path" role="status" aria-live="polite">
    ${node("router", "Devices", heard, flow)}
    <li class=${cx("px-line", `is-${flow}`)} aria-hidden="true"></li>
    ${node("server", "Proxy", words, link)}
    <li class=${cx("px-line", `is-${link}`)} aria-hidden="true"></li>
    ${node("signal", "NetCoreNOC", connected ? "Connected" : "Ready", connected ? link : "ok")}
  </ol>`;
}
