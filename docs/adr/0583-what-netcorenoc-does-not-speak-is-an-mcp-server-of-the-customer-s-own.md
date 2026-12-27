# 583. What NetCoreNOC does not speak is an MCP server of the customer's own

Release: v0.33.0

- **Context**: a case on an MQTT gateway needs a protocol we do not have, and it will not be the last. A document
  cannot speak one (#579).
- **Decision**: a plugin may name an MCP server, and its tools become the customer's. A routine has a step **Use a
  plugin**; agents have two tools of ours, `noc_list_plugins` and `noc_use_plugin`, on the case they work.
- **Two tools, not one for each**: a model chooses worse among many, and every tool is paid for in each request.
  The list is read when a case needs it, and holds only what an admin ticked.
- **A tool is pinned to what it said when it was trusted**: name, description and schemas. One that changed is not
  called until somebody reads it, which is the defence OWASP and the CSA give against tool poisoning. An answer
  reaches an agent marked untrusted, bounded, with secrets struck out.
- **One container for each customer**, never beside the appliance: no shared process, network or token. The chart
  writes a NetworkPolicy that lets the appliance in and the server out to the listed addresses only, and refuses
  to install without policies. The appliance never holds the Docker socket.
- **Our own client**, for the 2026-07-28 revision with the older handshake after it: two methods of the protocol
  do not need the SDK's dependencies in the appliance. The example server uses the official SDK.
- **Rejected**: running a server's command inside the appliance (stdio), which is somebody's code with
  everybody's secrets.
- **Left out**: signing in to a server through a browser, since nobody is there when an agent works at night.
