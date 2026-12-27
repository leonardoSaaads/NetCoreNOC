# 579. A plugin is a document one customer keeps

Release: v0.33.0

- **Context**: each customer talks and troubleshoots with tools of its own: Telegram, Jira, an API, a device
  NetCoreNOC does not speak to. One screen for the whole appliance showed every customer's tools to whoever opened it, and
  offered only the choices we had thought of.
- **Decision**: a plugin is a YAML or JSON document on one customer's page, in **Access**, **Communications** or
  **Routines**. It declares its own fields, actions and rules; the console draws its screen from it. Those that
  ship are documents too, and any customer may change its copy into whatever it needs.
- **One customer's, by construction**: `organization_id` is never null, every read names it in SQL, a plugin's
  secrets are sealed for it, and the statement that queues a notice checks the case's customer again. Another
  customer's plugin is the 404 of one that does not exist.
- **A case is whoever owns every element in it**, as for its emails and for who sees it, whatever broker heard
  them. A case with two customers' equipment is told to neither.
- **Data, not code**: no expression, loop or script. Values are filled into fixed places and escaped there. A
  sandbox for scripts was rejected: n8n's was escaped again in 2026 (CVE-2026-1470, CVE-2026-0863), and what
  runs beside the appliance is every customer's risk. Code has a place, and it is #583's.
- **After** Zabbix's media types and Airbyte's declarative connectors, which are YAML a person can share.
- **Trade-off**: a document cannot compute. What needs to is an MCP server (#583).
- **Email stays built in**, as the way every customer is talked to from the start.
- **Left out**: updating a customer's copy when the one that ships changes; it goes on as it was trusted, and
  a new one is added from the list.
