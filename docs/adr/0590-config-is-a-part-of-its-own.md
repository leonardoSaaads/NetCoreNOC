# 590. Config is a part of its own

Release: v0.34.0

- **Context**: people, settings, the audit log and quarantine were a group of the Broker's sidebar, the vault was in
  the NOC's, and the AI providers were a tab of Agents. Most of it only admins and editors may change, and somebody
  looking for a setting had to know which half of the product it lived in.
- **Decision**: a third part in the top bar, **Broker | NOC | Config**, with what is set for both: *Access* (people,
  vault access), *Appliance* (one address for each section), *Broker* (what is each broker's own), *NOC* (AI
  providers) and *Records* (audit log, quarantine). Who can reach none of it, as a viewer, sees no Config.
- **It changes no permission**: each screen keeps its capability and the server decides, as in #454.
- **What belongs to a customer or a broker stays with it**: its plugins, credentials, email and routines on the
  customer's page, its SNMP and models on the broker's. Config links to the latter and copies neither.
- **Each section has an address** (`#/settings/availability`) and a line in the sidebar, in place of tabs inside tabs.
  Every old address still opens what it named.
- **Reason**: products of this kind keep configuration apart from the work, as
  [Grafana's *Administration*](https://grafana.com/docs/grafana/latest/whatsnew/whats-new-in-v9-5/) and Zabbix's do.
- **Trade-off**: changing a setting while working a case is one switch away; the switch goes back to the screen left.
