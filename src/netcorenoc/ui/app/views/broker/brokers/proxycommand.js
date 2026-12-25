/* The one command that installs a broker's proxy, for a shell or for PowerShell (ADR #562).
 *
 * Everything the installer needs is in it — the appliance's address, the token when it was just
 * issued, and the appliance's own key when it signed its certificate itself — so it is copied once
 * and nothing is typed on the proxy's host. The script and the program both come from this
 * appliance: they always agree with it, and a host that reaches nothing else can still install.
 *
 * The token is an environment variable of the command, not an option: an option is readable by every
 * user of that host while it runs. Whatever is typed into the address is refused unless it is a
 * plain URL, because it becomes part of a line somebody runs.
 */

const URL_SHAPE = /^https?:\/\/([A-Za-z0-9.-]+|\[[0-9A-Fa-f:.]+\])(:[0-9]{1,5})?$/;
const LOOPBACK = /^https?:\/\/(localhost|127\.0\.0\.1|\[::1\])(:|$)/;

/** What was typed as an address, as the proxy takes it: a bare name means https. */
export function address(text) {
  const typed = String(text || "").trim().replace(/\/+$/, "");
  return typed && !typed.includes("://") ? `https://${typed}` : typed;
}

export function isLoopback(origin) { return LOOPBACK.test(origin); }

/** Why no proxy could use this address, or null. */
export function addressProblem(origin) {
  if (!URL_SHAPE.test(origin)) return "Write it as https://name or https://name:port.";
  if (origin.startsWith("http://") && !isLoopback(origin)) {
    return "The token travels with every batch, so the appliance must be reached over https://.";
  }
  return null;
}

/** The command for `on` ("linux", "docker" or "windows"). `pin` is the appliance's own key. */
export function command(on, { origin, token, pin }) {
  if (on === "windows") {
    return `${token ? `$env:NETCORENOC_PROXY_TOKEN = '${token}'\n` : ""}Invoke-WebRequest ${origin}/proxy/install.ps1 -OutFile install-proxy.ps1 -UseBasicParsing
powershell -ExecutionPolicy Bypass -File .\\install-proxy.ps1 -Server ${origin}`;
  }
  const pinned = pin ? `k --pinnedpubkey '${pin}'` : "";
  return `curl -fsSL${pinned} ${origin}/proxy/install.sh | \\
  ${token ? `NETCORENOC_PROXY_TOKEN='${token}' ` : ""}sh -s -- ${on === "docker" ? "--docker " : ""}\\
  --server ${origin}${pin ? ` --pin '${pin}'` : ""}`;
}
