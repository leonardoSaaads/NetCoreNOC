# Changelog

What each release changes for the people who run it, newest first. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) — pre-1.0, so a minor bump may break.
Every change in full, with its measurements, is in [`docs/changelog/`](docs/changelog/), a file per
minor version. `#N` is a decision in [`docs/adr/`](docs/adr/README.md); `FN` is a finding. What to do
to upgrade is in [`MIGRATION.md`](MIGRATION.md).

## [0.35.0] - 2027-01-01 — "one port, one alarm, one server less"

**A concentrator's RADIUS file is drawn in the case**, as an OTDR trace is. **The traps of an OLT and a BRAS say where
and whether it is over**, as their own MIBs do. **A server that dies is noticed in seconds.** And what a dark fibre cut
and spliced in a laboratory showed, with a language model running the OTDR. All of it was tried on a k3s cluster of three
servers, in a real browser. No migration and no setting; what an upgrade changes is in [`MIGRATION.md`](MIGRATION.md),
and each item in full in [`docs/changelog/0.35.md`](docs/changelog/0.35.md).

### Added

- **A RADIUS file in a case is drawn**: who was online, why sessions ended, how sign-ins went, and by port, for
  accel-ppp, VyOS and FreeRADIUS (`detail`, `radacct`, `radius.log`). The worst moment is a sentence, *40 of 40 fell on
  4 ports, all came back*. No subscriber is named, and a routine decides by the same numbers (#621).
- **RADIUS that does not answer is an alarm by syslog too**, in accel-ppp's, VyOS's and FreeRADIUS's words (#621).
- **Availability** says when no pod waits to take over (*Standby*), which server is lost, and which replica of the
  database must be rebuilt (#623).

### Fixed

- **The time or a sequence number was taken for the place of a fault** in 4 738 kinds of trap: each notice was an alarm
  that no recovery ended. The place is now what the vendor's MIB calls one: `0/1/3/12` for an ONT (#620).
- **61 recoveries opened an alarm of their own**, 26 of them *major*. Each ends its fault (#620).
- **A BRAS that lost its RADIUS server raised only a *warning***. It is *major* (#620).
- **The leader's server switched off kept the console away for 20 s and lost 27 s of traps sent straight to the
  cluster**: 5 s and 1.3 s now. Cut from the network, it took the database's minute: 17 s (#623).
- **A planned stop waited for the consoles left open.** It ends their live streams first (#623).
- **A list of cases was a list of addresses.** A case is called by its probable root (#622).
- **A plain sheet of circuits gave no path**, so a cut reached none of them (#622).
- A page opened by a link kept the scroll of the one before.
- **Every outage in a customer's service level was five minutes too long**, and longer when an alarm kept coming back:
  it ended when the case heard of the repair. It ends when the last alarm of the fault cleared, and so does the case's
  time to restore. Outages already written keep their times; *Change* corrects one (#618).
- **An alarm raised by syslog could be cleared while its port was still down**, and stayed for ever when the line of its
  recovery was lost. The reading of the ports now follows an alarm kept under the port's name too (#615).
- **A port told by a trap and by syslog was two alarms.** It is one, and either recovery ends it (#615).
- **OSPF and BGP neighbours that came back never cleared**, so a situation stayed open after the repair (#615).
- **A repaired circuit stayed *affected* for up to a minute**, and its screen for thirty seconds more. Both follow the
  alarms now, within a few seconds (#615).
- **A measured value could be read as a port**, `-10.5 dBm` as port 10/5, and put a sound circuit in a case's impact.
- *Since* on a circuit is the alarm's time, not the reading's. The example circuit of a new installation is not counted.
- **A stop waited for an agent's model**: up to a minute for the process to end, and up to ten when a leader had stepped
  down. It ends as soon as everything is kept.
- An access added to a broker is used for its wiring at once, and not at the next round, hours later.
- **A routine template chosen on a customer's page was made for every customer.** It stays with that customer.
- **A console that lost its live stream polled until it was reloaded**, as after a change of leader. It tries again.
- **The probable root of a situation merged, split or corrected by hand** is picked again from the alarms it has now.
- **A routine run by an agent or a person could work on the wrong device**: to wait to be asked, it had to give up the
  interface it was for. It keeps it, and the case says where it will work before it runs (#616).
- **An agent's run past its own time limit began again**, as if its provider had not answered. It ends there.
- **An agent was never told the hour**, and guessed when the next update to the customer comes: the case refused it,
  without saying what time it was. It is told both ways.
- An agent waited for an access its routines already had, when it was the network's; and one of another customer, at the
  same address, was counted as its own.
- **An agent was sent a situation without its end**, the case, when the cut had many alarms. The answer is a quarter of
  its size.
- *Hire an agent*: pressing the provider already chosen emptied its server and its model.
- *Start working this* could not be read under the pointer.
- *Resolve* says what the case still lacks before it is filled in, and no longer asks whether alarms that cleared are
  clear.

### Security

- **What two customers share is named to neither**: the history of one's plugin and an agent's page listed such a case
  by the addresses of both (#622).
- **A replica of the database that may be behind is not promoted** when the primary and the other replica are gone; the
  database waits for one of them, or for a person (#623).
- **A person limited to one customer could pause an agent that also serves the others**, and read how many cases those
  had. They act only on an agent whose customers they all see, and the counts are of their own (#617).

### Changed

- **Circuits down**: the circuits a case reaches are added at one press. After the repair the case says *Restored*.

### Removed

- What nothing used: `examples/`, laboratories and simulations run once by hand, and styles and functions no
  screen or module asked for.
  Nothing an installation runs (#619).

## [0.34.0] - 2026-12-28 — "hear the silence, know whom it reaches"

**What sends no trap is heard too**: a device that is off, syslog, gNMI. **Whom a cut reaches**: the cables read from
the devices or from NetBox, and the customers and circuits a case affects. **Each customer kept apart in the database
too**, with its own retention and its own audit. **The optical network, measured in the case**: a routine reads power,
OSNR and error rate, and brings the OTDR trace by itself. **Any file in a case**: a log, a configuration, a capture, a
BGP dump, a backup. **The console, screen by screen**: less text, and one place for what is set. Migrations 0067 to
0073 run at boot; no setting is renamed and every old address still opens its screen. Each item in full in
[`docs/changelog/0.34.md`](docs/changelog/0.34.md); what an upgrade changes is in [`MIGRATION.md`](MIGRATION.md).

**Before upgrading**: the appliance now asks each device every minute whether it is there (ICMP, then TCP 22, 443, 23
and 80). It sent nothing by itself until now: tell whoever watches your network, or switch it off on the broker's page.
A backup tool of your own must dump as the schema's owner
([`operate.md`](docs/operate.md#8-backups-upgrades-and-checks)).

### Added

- **A device that is off raises an alarm, with no trap.** Every element is asked whether it is there; one that used to
  answer and stops becomes *Device not answering*, and clears when it returns. Behind a remote proxy, the proxy asks.
  When a whole network goes quiet at once it waits twice as long before saying so (#605).
- **Syslog**, on the broker's trap port and through its proxy, off until you turn it on. Each broker has its level and
  its lines a second, and traps are never held back by it. Press a line that came to make it an alarm; no pattern to
  write. A case shows what its devices logged around it (#606).
- **A broker has its own access** to its devices, apart from the NOC's vault: SNMPv1, v2c, v3 and gNMI, for a device or
  a network, to read and nothing else. Written once and never shown again. Behind a remote proxy it is the proxy that
  reads, with the access in memory only (#612).
- **The NOC may read through a customer's brokers**, when the broker's admin allows it and a custodian turns it on. It
  gets the answer, never the credential, and either side ends it at once (#613).
- **Circuits say how they are now**: affected, at risk or up, and why. The ports they pass are read every minute, with
  their traffic, errors and optical power drawn for up to seven days. A port that goes down without a trap raises the
  alarm the trap would have (#614).
- **gNMI, through gNMIc**: the steps on the broker's page and a configuration file ready to use. The collector asks the
  broker for its devices, so none is written in a file. A port or a BGP session that goes down is the same alarm as the
  device's own trap (#607, #612).
- **Wiring, read from the devices** by LLDP, or drawn by hand; the network graph shows it. **NetBox** as a plugin of
  the customer: its names, cables and circuits, never written back. An SNMP credential may be for a whole network, and
  an element nobody named goes by the name it gives itself (#608).
- **Impact**, on a case: how many circuits and whose, which are only at risk because another way holds them, and why
  each one is there. It counts apart the circuits it could not check (#609).
- **Row-level security**: the database itself answers each reader with its customers' rows alone, behind the filter the
  application already had (#610). It needs the two roles Compose, the chart and the installer set up.
- **Records**, on the customer's page, for its admins: for how long its closed cases keep their files and what was
  written, and the audit rows about that customer, to search and to export (#611).
- **The OTDR trace comes to the case.** For a fibre cut, a routine starts the scan on the equipment, waits for it,
  brings the file and draws it on the feed, with the distance to the break. *Picture* saves it as an image, *SOR file*
  is the original. A plugin may bring one from a fibre monitoring system, or a PNG or JPEG (#595).
- **Files of any kind in a case.** Attach them, drop them or paste a screenshot, up to 12 MB each, or let a routine keep
  what a command answered or bring a file by SFTP: `.log`, `.conf`, `.json`, `.pcapng`, `.mrt`, `.backup`, any. A text
  opens on the screen and is searched whole, with the phrases the routine looked for a press away; **What changed**
  compares a configuration with the one before. A file attached by mistake is taken out. Agents list, search and
  compare them too. The template *Log and configuration* is a start (#602).
- **A plugin reads a file, or brings one**: `type: file`, `ends`, `brings`, and the filters `base64` and `contents`. A
  capture is read by the customer's own service, with a button on the file (#604).
- **Routines that measure**: numbers with their unit and the limits you write, one test for *every number is within
  limits*, and **Measurements** on the case, with how each one moved. Two templates for Cisco: *Optical channel* and
  *OTDR trace* (#594).
- **A routine knows the port**: `{port}`, `{interface}` and `{index}` go into its commands (#598), and **Interfaces**
  says whether it is for the span or for the channel (#600).
- **Refresh**, on a case, reads all of it again and keeps what you were typing (#596).
- **Config**, beside Broker and NOC in the top bar: people, vault access, the appliance's settings, each broker's own,
  the AI providers, the audit log and quarantine. A viewer, who can change none of it, does not see it (#590).
- **A × on every line of the bell**, and *Clear all*. A mention also leaves with its case, or after 14 days; a warning
  is hidden for seven days and comes back if it is still true (#589).
- **A contact's phone and e-mail are copied with a button**, and shown whole however long they are (#591).

### Changed

- **The broker's *SNMP* page is called *Traps***, for what it does: which traps its devices may send. What the broker reads
  them with is *Access*. Its address and its API are the same (#612).
- **Passwords, SNMP communities, hashes and keys read `<hidden>`** in what a device answers and in a case's files, for
  people and agents alike, and are never stored. A routine names others with `hide` (#603).
- **A routine you ask for goes on by itself**: the case says which one is running, and its conclusion is a line on the
  feed with the numbers, those out of their limits first. It held the page before, and a long one was lost (#596).
- **An agent is told what the routines already measured** when it takes a case (#594).
- **Merging or moving in a situation is one window**: the most likely situations first and why, then a drawing of what
  joins what. How sure you are is *Unsure*, *Likely* or *Certain* (#588).
- **The bell says a warning in a few words** and links to the screen that fixes it. Its number counts what is new to
  you: mentions, and traps being lost now (#589).
- **A customer's page**: one row of tiles, with what each part holds, in place of two rows of navigation and a
  paragraph. Contacts, documents, credentials, plugins and routines are cards (#591).
- **Forms and settings use the width of the window**: hiring an agent, a credential, a circuit, a maintenance window,
  each section of the settings (#591).
- **Where it runs** is drawn with lines that can be followed from box to box, one lane each (#592).
- **Devices that share a container's gateway address** are drawn, with the way out beside it, in place of a paragraph.
- **An audit row says which customers it is about**, and its hash covers it. The chain of the rows before is unchanged
  (#611).
- **Learning** is one row of tabs, Corpus among them; the API reference is folded by group.

### Fixed

- **What a device answered went to the feed and to the agents with its secrets in it**: password hashes, SNMP
  communities and keys of a `show running-config`, and so to the AI provider. Answers already on the feed are not
  rewritten: change those secrets if somebody they were not meant for read the case (#603).
- **Choosing the same file again did nothing**, after correcting it: importing a plugin, its document, or a list of
  traps.
- **Clears that cleared nothing**, by the names vendors use: Nokia's *RaisedNotif* and *ClearedNotif*, Cisco's
  *Asserted* and *Cleared*, and others. The pairs known from the start went from 1 445 to 2 974 (#597).
- **Two faults on one port of a Cisco optical device were one alarm**, and the clear of either ended both. Such an
  alarm that is active during the upgrade is cleared by hand, once (#599).
- **A routine for one severity did not run** when the first alarm of the situation was milder than the worst (#598).
- **A routine in a situation with equipment of two customers** goes to the case's customer's only (#600).
- **An agent confirming that a fault was over was woken again every half minute**, with a new measurement and new
  tokens each time, until it resolved the case. The NOC is asked once; a case taken back to wait for its RCA stays
  waiting, and one that a routine set to wait, with no owner, resolves by itself (#601).
- **The Overview said "Now 12 active" with none active**: it read the most active at once in the last five minutes.
  The elements with the most alarms no longer list those that have none.
- A case that a routine left waiting took the routine's name for its title.
- A restart in the middle of a routine left its case saying nothing; it now says to run it again (#596).
- *Clear all* no longer drops to a second line when the confidence reaches 100 %.
- A situation with more than a thousand alarms drew them all, a page 56 000 px tall: fifty are drawn, and the rest on
  request (#588).
- Eight screens scrolled sideways on a phone.
- A link to a case, customer, agent, circuit, broker or situation that is gone says so and leads to its list (#591).
- **The first screen tells devices the port that really listens**, not always 162: the installer's `--trap-port`, a
  broker's own, or, on Kubernetes, the command that prints the traps Service's address. So do the SNMPv3 commands (#593).
- Availability no longer says that a broker is sending traps before its first one.
- Closing a window or the bell with the keyboard gives the focus back to the button that opened it.
- Twenty permissions were listed under *Other* by their identifier, on Roles and on Your account (#591).
- A viewer opening a customer's Access was shown an error in red; it now says the role does not see credentials.
- A warning with a time in it ("27 h ago") came back to the bell every hour after it was hidden (#589).

## [0.33.0] - 2026-12-27 — "each customer, its own way"

**Each customer connects the tools it works with, and nothing of one is reached by another.** Each item in full in
[`docs/changelog/0.33.md`](docs/changelog/0.33.md); what an upgrade changes is in [`MIGRATION.md`](MIGRATION.md).

### Added

- **Plugins, for each customer** ([`docs/plugins.md`](docs/plugins.md)): **Add plugin** in its **Access**,
  **Communications** and **Routines** connects it to Telegram, Slack, Jira, PagerDuty, a webhook, an API or an MCP
  server. A plugin is a YAML or JSON document that draws its own screen; change one that ships, or write
  yours, with the errors and the screen beside it as you type (#579).
- **"Do you trust this plugin?"**: none does anything until an admin of that customer has read what it sends and
  to where. Any change to that stops it until it is read again. No customer reaches another's (#581).
- **The group and the case talk**: `/caso-exemplo we are on site` in the Telegram group, or `!caso-exemplo` in
  Slack, is posted in that customer's open case, and what the NOC writes to everyone goes back (#582).
- **Routines and agents use plugins**: a step *Use a plugin*, and `noc_list_plugins` and `noc_use_plugin` for the
  agents. A device NetCoreNOC does not speak to, as over MQTT, is an MCP server in the customer's own container:
  `examples/plugins/mqtt`, and `plugins.servers` in the chart (#583).
- **A case and its ticket, each up to date with the other**, in Jira, ServiceNow or a TMF621 system: a comment or a
  status there is on the case within half a minute, and the case's own go there. Open one from the case, or link
  one there is (#584).
- **A plugin signs in for its token**, OAuth 2.0's client credentials first (#585).
- **What a plugin is told waits until it is taken**: kept in the database and tried again, in order. One that does
  not answer holds back no other, and is a warning in the bell and on Availability (#580).
- **A customer's service level, optional** ([`docs/operate.md`](docs/operate.md)): off until turned on for that
  customer. A case says which circuits it put down, and a month is one page for each customer — availability, time
  down, repair times (mean, 95th percentile), the contract's goals met or missed, circuit by circuit — to print
  or take as a CSV. It is worked out from the outages people confirm, and says what it cannot know (#587).

### Changed

- A customer's **Email** is now **Communications**: its email as before, and its plugins.
- **The identity provider, agents' webhooks and plugins share one client** (#581), which never opens a
  link-local or cloud metadata address, whatever a name resolves to.
- A screen the rate limit puts off asks again by itself, instead of staying empty.
- **A case is the customer's whose equipment is in it**, whichever broker heard it: in the heading, the queue and
  the agents it is given to, as it already was for its email and plugins. A closed one stays whose it was (#586).
- A circuit with outages recorded is not removed: write the day it ceased.
- The schema gains `0064_plugins.sql`, `0065_plugin_tickets.sql` and `0066_service_level.sql`. Nothing is sent
  until an admin trusts a plugin.

### Fixed

- **A case with equipment of two customers showed each one's name and summary to a reader of the other** (#586).
- An agent was not told when a case's fault began.
- A routine of several steps written with the form opened again as JSON instead of the form.
- A date field's calendar could not be seen in the dark theme, and an audit log saved as CSV lost its accents in
  Excel and could carry a formula.

## [0.32.0] - 2026-12-26 — "your accounts, your database"

**People sign in with the organization's own accounts, and the appliance runs on a managed PostgreSQL under
Kubernetes.** Each item in full in [`docs/changelog/0.32.md`](docs/changelog/0.32.md); one URL that is now
refused is in [`MIGRATION.md`](MIGRATION.md).

### Added

- **Single sign-on** with OpenID Connect ([`docs/sso.md`](docs/sso.md)): Keycloak, Microsoft Entra ID, Okta,
  or SAML through Keycloak (#570). **Groups there give the role and the reach here**, by rules an admin
  writes (#571); a connection is switched on only after a sign-in tested it.
- **Provisioning** (SCIM 2.0): the provider creates people, moves them between groups and switches them off;
  whoever leaves is signed out at once (#572).
- What asks who is there again — a credential, a deletion, agents — is confirmed **at the provider** by the
  people it signs in (#573).
- **Emergency access**: the super admin always keeps a password, optionally the only one, and its use is told
  to every admin (#574).
- **A managed database on k3s and Kubernetes**, Supabase's among them: the installer's `--db managed` with
  `--db-ca-file` to verify who answers, the appliance's own role made by the migration, its password never
  sent (#576), and the server drawn beside the cluster on **Settings → System → Availability**.

### Changed

- **A storm is stored about a quarter faster**, and three trips to the database fewer for each new alarm
  (#578). [How far the database may be](docs/configure.md#a-managed-postgresql-supabase-and-others) is
  documented, with figures.
- The schema gains `0063_single_sign_on.sql`. Accounts, passwords and two-factor stay as they are until
  single sign-on is switched on.

### Fixed

- **Behind a connection pooler, a leader frozen with its node kept its lock and the standby never took over**:
  the pooler dropped the time limit that ends a silent session, without a word. Now 58 to 61 s, as without
  one; PgBouncer, which refused the connection, works in session mode too (#575).
- **With the cluster's only DNS on the node that was lost, no appliance led until it came back**: the standby
  held the lock and could not find the database. It keeps the address it knew (#577), and the installer
  offers a second CoreDNS where a cluster of two nodes or more runs one.
- A pooler with no connection to give, or whose database restarts, is waited for. It was logged as a crash,
  and a standby stopped.
- A transaction pooler (Supabase's port 6543) is refused at start, by the appliance and the installer: every
  appliance behind it would hold the lock that keeps one per schema.
- `--db managed` on k3s or Kubernetes never installed: the chart asked for a certificate the installer had not
  asked about. The network policies now let the appliance reach a database outside the cluster.
- `install.sh`, with the GitHub CLI signed in on a network that blocks Sigstore, said the download was
  not signed. It still refuses it, and now says that the check may not have been possible, and
  [what to do](docs/troubleshoot.md#the-downloads-signature-is-not-confirmed) (#569).
- The broker proxy logs a new reason for not reaching the server as soon as it meets it. It used to stay
  quiet when the first one had already been said a few times: a corrected token in a file others can read
  was refused with nothing in the log.

## [0.31.0] - 2026-12-26 — "no trap lost, every trap timed"

**The first release with published images.** Everything since 0.30.0, by what it is for; each item in
full in [`docs/changelog/0.31.md`](docs/changelog/0.31.md).

⚠ **Breaking.** The store is PostgreSQL 17 or newer: `NETCORENOC_DB` is gone, and a SQLite file from
0.30.0 is imported once, before the first start (#452, #541). Python 3.14 is the floor. A backup is a
`pg_dump` archive **and two key files**, `secret.key` and `secrets.key`, without which passwords,
personal data and device credentials are unreadable (#453, #455). [`MIGRATION.md`](MIGRATION.md) has
every step.

### Added

- **Signed releases** (#569): the appliance's and PostgreSQL's images for amd64 and arm64 and the
  Helm chart on `ghcr.io`, each with an SBOM and a provenance attestation, installed by digest.
  `install.sh` and the chart use them, so nothing is compiled on your server.
- **No trap lost** (#449-#451, #563): traps are received in a process of their own and kept on disk
  until the database has them, through a crash, a restart or a storm; each is timed against a target
  and a limit you set.
- **Brokers** (#494-#498, #562): one appliance, many networks. Each correlates, maps and learns on its
  own, its traps arriving on a port, by address range or through a remote proxy of one command.
- **The NOC plane** (#454-#511): a case for every situation, with its queue, clocks, feed and customer
  email; a vault for device credentials; routines that check a case before anyone is called; AI agents
  that work it through an MCP server, by tier, with read-only access and their cost shown.
- **High availability on Kubernetes** (#540-#558): a leader and a standby, CloudNativePG, a Helm chart,
  backups to a moment, and a three-server k3s install.
- **One-command install** (#547, #552-#557) that checks the host, sizes it and names a failure's
  probable cause.
- **Two-factor sign-in for every person** (#482), people limited to some customers (#499, #508), and a
  super admin.

### Changed

- **An agent's lease is a short name**, `lease-k7m2q9xd4h`, instead of a 400-character token that small
  models garbled (#567). It still needs that agent's own bearer token, and still ends within the hour.
- **The owner of a case is the agent it is with** (#568): reassigned from one agent to another, it
  named the first, who alone could resolve it. A person who took a case stays its owner.
- **One file per decision** (#566): `docs/adr/`, indexed by release; this file split by version.
- The console redrawn, its sign-in on one screen with no scrolling (#479, #561), and the README shows
  the product working for five minutes (#565).

### Fixed

- **`@Name` typed without picking it from the list told nobody** (#568). It now reaches the one person
  or agent with that name, and the feed says when it reached none.
- A customer's reply reaches its case, read or not, through either mailbox (#549).
- A forwarder's address is no longer taken for the device's (#546).

### Security

- A copy of the database gives away no secret, no password and no way to rewrite history: values are
  sealed under keys it never holds, and the appliance's own role owns nothing (#453).
- One lock file for CI, the image and development, each package checked against its hash (#560).

## Earlier releases

| Release | Date | |
|---|---|---|
| [0.30.0](docs/changelog/0.30.md) | 2026-10-09 | SNMPv3, recovery by email, and the console reviewed |
| [0.29.0](docs/changelog/0.29.md) | 2026-10-05 | the field review, and two more models |
| [0.28.1](docs/changelog/0.28.md) | 2026-10-03 | the repository, organised |
| [0.28.0](docs/changelog/0.28.md) | 2026-10-02 | the field review |
| [0.27.0](docs/changelog/0.27.md) | 2026-10-01 | the league |
| [0.26.0](docs/changelog/0.26.md) | 2026-09-28 | the model, and the bar it did not pass |
| [0.25.0](docs/changelog/0.25.md) | 2026-09-26 | people |
| [0.24.0](docs/changelog/0.24.md) | 2026-09-26 | plug and play |
| [0.23.0](docs/changelog/0.23.md) | 2026-09-26 | the console, round two |
| [0.22.0](docs/changelog/0.22.md) | 2026-09-25 | the console, repaired |
| [0.21.1](docs/changelog/0.21.md) | 2026-09-24 | planned work, repaired |
| [0.21.0](docs/changelog/0.21.md) | 2026-09-21 | planned work, and the severity that was there all along |
| [0.20.0](docs/changelog/0.20.md) | 2026-09-21 | the value is the control |
| [0.19.0](docs/changelog/0.19.md) | 2026-09-20 | the operator's day |
| [0.18.0](docs/changelog/0.18.md) | 2026-09-19 | the audit |
| [0.17.1](docs/changelog/0.17.md) | 2026-09-15 | the alarm vocabulary |
| [0.17.0](docs/changelog/0.17.md) | 2026-09-14 | the foundations |
| [0.16.7](docs/changelog/0.16.md) | 2026-09-13 | severity, and the number it refuses to invent |
| [0.16.6](docs/changelog/0.16.md) | 2026-09-12 | the evidence screens |
| [0.16.5](docs/changelog/0.16.md) | 2026-09-06 | the shell, corrected |
| [0.16.4](docs/changelog/0.16.md) | 2026-09-06 | the console's shell |
| [0.16.3](docs/changelog/0.16.md) | 2026-09-06 | the operator's declaration |
| [0.16.2](docs/changelog/0.16.md) | 2026-09-05 | a situation with a live alarm stops disappearing |
| [0.16.1](docs/changelog/0.16.md) | 2026-09-04 | the judge reads what the operator asserted, and then the screens learn a verb |
| [0.16.0](docs/changelog/0.16.md) | 2026-09-03 | a situation is something you can work, and every gesture is evidence |
| [0.15.5](docs/changelog/0.15.md) | 2026-08-30 | three places the source and the screen disagreed |
| [0.15.4](docs/changelog/0.15.md) | 2026-08-30 | the wheel the container actually builds |
| [0.15.3](docs/changelog/0.15.md) | 2026-08-29 | the console: identity, responsiveness, and the door that could lock you out |
| [0.15.2](docs/changelog/0.15.md) | 2026-08-28 | the fine-toothed comb |
| [0.15.1](docs/changelog/0.15.md) | 2026-08-27 | the package tree |
| [0.15.0](docs/changelog/0.15.md) | 2026-08-27 | the repository |
| [0.14.0](docs/changelog/0.1-to-0.14.md) | 2026-08-23 | the model family |
| [0.13.0](docs/changelog/0.1-to-0.14.md) | 2026-08-15 | the UI |
| [0.12.0](docs/changelog/0.1-to-0.14.md) | 2026-08-15 | the instrument and the shape |
| [0.11.0](docs/changelog/0.1-to-0.14.md) | 2026-08-14 | champion/challenger |
| [0.10.1](docs/changelog/0.1-to-0.14.md) | 2026-08-13 | the corrections v0.10.0 earned |
| [0.10.0](docs/changelog/0.1-to-0.14.md) | 2026-08-12 | the honest judge |
| [0.9.2](docs/changelog/0.1-to-0.14.md) | 2026-08-10 | the evidence boundary |
| [0.9.1](docs/changelog/0.1-to-0.14.md) | 2026-08-08 | the partial split |
| [0.9.0](docs/changelog/0.1-to-0.14.md) | 2026-08-03 | shadow mode |
| [0.8.1](docs/changelog/0.1-to-0.14.md) | 2026-08-02 | the dataset has a governed lifecycle |
| [0.8.0](docs/changelog/0.1-to-0.14.md) | 2026-08-01 | the scoreboard |
| [0.7.5](docs/changelog/0.1-to-0.14.md) | 2026-07-31 | the click means what the operator meant |
| [0.7.4](docs/changelog/0.1-to-0.14.md) | 2026-07-31 | no contradictions, no unowned debt |
| [0.7.3](docs/changelog/0.1-to-0.14.md) | 2026-07-30 | the data and engine layers |
| [0.7.2](docs/changelog/0.1-to-0.14.md) | 2026-07-30 | the HTTP package |
| [0.7.1](docs/changelog/0.1-to-0.14.md) | 2026-07-29 | the write perimeter |
| [0.7.0](docs/changelog/0.1-to-0.14.md) | 2026-07-25 | governance |
| [0.6.0](docs/changelog/0.1-to-0.14.md) | 2026-07-25 | the scoring seam |
| [0.5.0](docs/changelog/0.1-to-0.14.md) | 2026-07-24 | legible, installable, contributable |
| [0.4.0](docs/changelog/0.1-to-0.14.md) | 2026-07-23 | trustworthy by construction |
| [0.3.0](docs/changelog/0.1-to-0.14.md) | 2026-07-23 | first releases |
| [0.2.0](docs/changelog/0.1-to-0.14.md) | 2026-07-20 | first releases |
| [0.1.0](docs/changelog/0.1-to-0.14.md) | 2026-07-19 | first releases |
