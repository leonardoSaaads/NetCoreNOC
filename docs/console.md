# The console

One static web UI, loaded directly by the browser: **no build step, no npm, no lockfile, no
bundle.** The files a browser fetches are the files on disk. That is a test
(`tests/ui/test_build_step.py`), not an intention.

The console has three **planes**, switched from the middle of the top bar (ADRs #454, #590):

* **Broker** (phase 1) — receiving traps, correlating them into situations, training the models
  that do it, and the inventory.
* **NOC** (phase 2) — working the situations that reach the operations centre, with people and AI
  agents: **Cases**, **KPIs** and **Routines**, the **Customers** (each with its book, its
  equipment's credentials, its email and its plugins) and the **Agents**.
* **Config** — what is set, for both: who gets in, the appliance, each broker's own settings, the AI
  providers and the records of what was done.

The sidebar shows the plane you are in; a link into a screen opens its plane, and the switch
returns to the last screen you had open there. A plane with nothing for you is not drawn: a viewer
sees no Config, and reaches Cases (the customer's side of a case) in the NOC. The plane changes what
is offered, never what is allowed. **A view you cannot use is not rendered**, rather than drawn with
its controls disabled.

The Broker's views come in two groups — *Operations* and *Brokers* — plus the Overview. Your account
is in the menu at the right of the top bar.

## Operations — what is broken now

| View | The question it answers |
|---|---|
| **Situations** | Correlated groups of alarms, and **why each alarm was grouped**. A tab per state, each with how many wait in it. Each row names its probable root and its port ("linkDown on tim-rjo-barra-crs326 (ether5)") and each member its port when the trap named it (ADR #476). Any gesture on a new situation — start, confirm, correct, merge, hand-clear — opens it, and opens its case in the NOC queue |
| **Trap catalogue** | Every trap type, by name and severity: search, browse by vendor branch, name or grade a trap or a whole branch, import a trap list. Traps of 28 network vendors and the standard MIBs are named out of the box, with a default severity marked *built-in* that any rule or declaration overrides |
| **Maintenance** | Planned work: what is scheduled, what is running, and **what it still collects**. ADR #503: it opens on a **board** — *Running now* (and over how many hosts), *Next 24 hours*, *To confirm* (and when the first one lapses), *Last 7 days* (ended, and expired unconfirmed); **By broker**, a row per network with its running, upcoming and to-confirm windows and its own **Schedule**, which opens the form for that broker; and **the next seven days** as bars, one per window, with a line at now. Below it the upcoming list, every broker's windows, with a broker filter; *Schedule maintenance* may make a window **for one broker**, which then lists and covers that network's hosts only (ADR #496) |

The **Overview** has a broker selector at its heading's right — *All brokers*, or one — kept in the
address (`#/overview?broker=2`); every panel and the live figures follow it. Situations has the same
filter, and each row names its broker when more than one is monitored.

## Brokers — each monitored network, on its own (ADRs #494-#497)

A **broker** is one network this appliance monitors, owned by one customer; a customer may have
several (Acme's North-East and its South). Each correlates, maps and learns from its own traps
alone. The sidebar lists **All brokers**, then each broker; under the one open are its five screens,
each showing **that network alone**:

| View | The question it answers |
|---|---|
| **All brokers** | Every network, as Zabbix lists its proxies: its customer, how its traps arrive (its own UDP port, a remote proxy, or its ranges), whether they are arriving (*Listening*, *Receiving*, *Proxy silent*, a port error), its elements, live situations and last trap. An admin **adds a broker** on one screen — how its traps arrive (own port + ranges is preselected) and its name; a remote proxy's token and the command that starts it are shown once |
| **A broker** | What it is and how to send it traps; **Who answers**, **Syslog**, **gNMI** and **Wiring**, each a card with its state and its switch ([`configure.md`](configure.md#whether-a-device-is-there-syslog-gnmi-and-wiring-v0340)); **Access**, what it reads its devices with and whether the NOC may read through it (ADRs #612, #613); **Traps**, what its devices may send it; for an admin, *Change*, *Switch off* (its port closes, or its proxy keeps its traps on its own disk; its map and situations stay readable), *Issue a new token* (a proxy) and *Remove* (only while it has received nothing) |
| **Network graph** | Learned affinity between network elements, drawn the same way every time. Zoom with the wheel, `+`/`−`, double-click or pinch; drag or the arrow keys pan; `0` fits. *Find* centres an address or name. Select an element (click, or Tab and Enter) for its panel: situations and the last day's traps. *Elements by load* ranks the estate exactly |
| **Timeline** | Raises and clears over the window you pick, per element, with repeats of one trap folded into one row. Narrow by organization, element, trap (a name, or an OID meaning its branch) and kind; every filter is in the address and shown as a removable chip. From a situation card, the timeline opens as that situation's **sequence of events** |
| **Entities** | The estate as an inventory: counts that filter, search and sort, one row per element with its severity mix, situations, components and last trap. Open one for its last day and busiest components — and, for whoever may, to **name it** and **put it in its customer** (ADR #476); the identification evidence is behind a disclosure |
| **Maintenance** | That broker's planned work — the same board, its numbers alone — and *Schedule maintenance* for it |
| **Learning** | One row of tabs: **To judge**, **Corpus** (admins), **Models** (who decides in this broker; an admin may pin one model here only — model A in one network, model B in another), **Judge** (the league ranked on this broker's own labels) and **Site training** (adapting the shipped model to this broker's labels) |

The old addresses (`#/graph`, `#/timeline`, `#/entities`, `#/learning`, `#/promotion`) still work:
with more than one broker they open the screen inside the broker of what they name (an element, a
situation), else the last broker opened; with one network they show the screen as it always was.

### Learning and the Judge, as each broker shows them

| View | The question it answers |
|---|---|
| **To judge** and **Corpus** | ADR #484: where Labelling and Corpus were. What waits for you is first (ADR #564); under it, a UML class diagram says how a judgement teaches the models — `Alarm` (2..*) into a `Situation`, a judgement yields `Label`s (`PositivePair` from confirm, `NegativePair` from split), labels kept in the `Corpus`, the `Model` reading it — with this appliance's numbers in its compartments; each class is a button. **To judge** (proposals and groupings, one list, each with its action) and **Corpus** (admins: what capture holds, and the three retention tiers). `#/labelling` and `#/corpus` still open it |
| **Judge & promotion** | ADR #485: five tabs — **Overview** (who decides, the league table), **Charts** (every model on shared axes, or one model's ten, chosen from a row of pills; ROC on linear axes with its chance line from (0, 0) to (1, 1)), **Site labels**, **Live** and **Record** (the legacy challenger path); `?tab=` in the address, `?model=` opens Charts on that model. Since v0.29.0: **Who decides** (the champion, its score, and the two loops as five icons with a line each), **the league** table (six held-out suites plus the corpus), and **Learning and comparison** in three rows — *how good* (score, corpus, ROC on a log false-positive axis, precision–recall), *how honest* (calibration, residual) and *what it costs* (search history on a log loss axis, training time on a log axis, scoring cost per pair on a log axis). Before that, chart-first since v0.26.0: the shipped model on generated data (headline quantities beside the formula's, with intervals and n; precision–recall against its baseline; ROC; calibration; confusion; the search that chose it; one shape per feature), then this site's labels (sufficiency, the latest comparison, the latest search), then the live monitor. Every chart names its dataset and its n, and generated, site and live data never share an axis. The v0.11.0 record — seal, decisions, versions — is folded below, unchanged. |

## Config — what is set, for the Broker and the NOC

Its sidebar has five groups (ADR #590): **Access** (People & access, Vault access), **Appliance** (a line
for each section of Settings), **Broker** (each broker's own), **NOC** (AI providers) and **Records**
(Audit log, Quarantine). What belongs to one customer stays on that customer's page.

| View | The question it answers |
|---|---|
| **People & access** | Who can sign in, what each person and program may do, and what they see — four tabs: **People** (accounts; one opens like Your account — a header with the photo, name, role and two-factor, then **Profile**, **Customers** (every customer, or only these — their brokers and their side of the NOC, ADR #499), **Access** (its capability grid) and **Security** (password, two-factor, delete), ADR #490), **Roles** (what every person of a role holds by default), **Service tokens** (credentials for programs, each with a purpose, shown once — with a three-step start and the **API reference**) and **Visibility** (which network elements viewers and editors see, with worked examples — `org:<id>` names every element a customer owns, `broker:<id>` every element of a broker) |
| **Vault access** | Who holds the vault — custodians, NOC leads (who read the KPIs and the playbooks) and the tokens that are agents (*Custodians & agents*, for admins) — and the device credentials **no customer owns yet** (*Not assigned*): each opened below, with its facts, **Check now**, **Reveal…**, **Change…** (where its customer is chosen), agent access, its leases and its own audit history (ADR #481). A customer's credentials are in its **Access** |
| **The appliance's sections** | One address each (`#/settings/<section>`): **General** (who may send traps, how long history is kept, the target for classifying one), **Availability** (where it runs, drawn, and what to fix so it can be recovered), **Data retention**, **Single sign-on** (the identity provider, what each group gives, emergency access and provisioning, [`sso.md`](sso.md)), **Email** (the mailbox recovery links and case messages leave from), **Environment** (what is read at start-up) and **Guarantees** (what cannot be loosened). The addresses these had as tabs still open them |
| **Brokers** | What is each broker's own — its SNMP, its availability, its models — a card a broker, each opening its screen there |
| **AI providers** | The keys the NOC's agents think with; described [below](#noc--agents) |
| **Quarantine** | Datagrams the parser refused. **Reading this list is audited** |
| **Audit log** | ADR #486: every change, found by **period** (1 h to 30 days, or two dates), **person**, **section** (sign-in, people, situations, models, settings, NOC, audit — each with its count), **outcome** and a text; rows open in place (source address, details); *Load older* pages back; *Download view* saves the rows on screen as CSV; *Export all* the whole chain as NDJSON |

## NOC — Work

The NOC plane's sidebar reads like Paperclip's company (ADR #468): **Work** (Overview, Cases,
KPIs, Routines), **Customers** (all of them, then each by name with its open cases and, under the
one open, the parts of its book — ADRs #473, #481), **Agents** (all of them, then each by name with
its state and open cases) and **NOC** (Organization).

| View | The question it answers |
|---|---|
| **Overview** | The NOC now (ADR #470): the live cases as **Queue**, **Working** and **Pending**, each split by tier (an agents' tier, or the NOC team), by priority and by who holds them, and the takes running late. Each tile opens the cases it counts. Names are shown to roles that may see people. **Equipment reachability** (ADR #476) lists the elements whose management endpoint stopped answering the vault's checks, each a link to its element and, for a custodian, its credential. Until the first case reaches the NOC, **three panels** (ADR #490) are the whole screen, as the Broker's Overview is before its first trap (ADR #502) — set up or not (*Ready — waiting for the first case*); from the first case, the overview alone. They say what to set up, in order — **a customer** (its basic information and, in its Access, a device credential agents may use), **the agents** (an AI provider, an agent or a team, an entry point), then **work the cases** — each step done or to do in words, each a link |
| **Cases** | What the NOC has to take, what it is working, what waits on someone else, and what is over. A list view: **Queue**, **Working**, **Pending**, **Resolved**, **All**, each with its count, a filter over the rows on screen (number or words), and *Only mine*. Every row: priority (its colour on the row's edge too), the case, its status, **who holds it** — an agent at its tier, a person, the NOC team, or nobody — the **take** clock counted and drawn ("12m left", "late 15m"), the customer-update clock, the next update and when it opened. Read again every 15 s. A live case **hears its alarms** (ADR #474): what joined its situation, raised again or cleared is an event on its feed (an alarm just told of waits five minutes, so a flapping port is a line every five minutes; one back in a newer situation is named with it, a link), and a pending case whose fault came back returns to the queue. A case is opened from the Broker, by **Start working this** on an open situation (ADR #480) — confirming a grouping alone opens no case. |
| **KPIs** | How fast the NOC takes a case, documents it and restores service, over 24 hours, 7 or 30 days: taken within target, median time to take, the time past target summed over every late take, customer updates within 30 minutes; per priority, the take and restore targets, and the takes missed |
| **Routines** | Each customer's troubleshooting, by tier (ADR #492). Routines grouped by customer, filtered by customer, tier and a word — each a card with its tier, what it matches, its checks and runs — and one opened below as its flow of checks, where each answer leads (resolve, wait, NOC queue), its last runs and who asked for each, **How it improved** (every version, its note and how its runs ended; ADR #501), and its JSON. **New routine** (leads): start from a template, say who it is for (customer, tier), when it runs, the steps and how it ends. `#/playbooks` opens it too |

A situation the Broker opens becomes a case in the NOC queue (ADR #459). A case opens as a
**record**, as a case management system draws one (ADR #468):

* **The header** says what it is and holds what you may do now: *Take*, *Set pending…*,
  *Resolve…*, *Back to the queue* — each offered only when the server says you may.
* **The highlights**: priority (and whether it is still the Broker's — ADR #464), status, level
  (*With NOC Tier N*, or *With the NOC team*), owner, opened, the take clock.
* **The status path** — *Pending assignment → Working → Pending → Validate resolution → Resolved →
  Closed*, the handbook's — with the step it is on, how long it has been there, and what that step
  asks of the NOC. When its alarms clear, a case that someone holds goes to *Validate resolution*
  once: taken to be confirmed, or set to wait for its RCA, it stays where they put it (ADR #601).
* **Milestones**, beside the work: the **take** (critical 25 min, major 1 h, minor 2 h, from
  entering the queue), the **customer update** (30 min from the take), **restore service**
  (critical 4 h, major 24 h, minor 72 h, from the event to *validate* or *resolved*; it **pauses**
  while the case is pending and says so, ADR #478), the **next
  update** the NOC promised, and — while an agent holds the case and it can climb — when it
  **escalates** to the next tier. Each a mark, a word and a time, with a bar of the same fraction.
  Once the case is concluded (validate, resolved, closed) the next update reads **met** — no
  further update is owed (ADR #524).
* **A closed case is frozen** (ADR #524): a lock line under the status path, no composer and no
  action; the server refuses every post, email, update and routing on it with a 409, and the
  database keeps it as it was.
* **Assignment**: the agent that holds it, at which tier, since when; *Assign…* routes it to an
  agent or to the NOC team, *Escalate…* sends it up the chain now with the reason in the feed.
* **Tickets** (ADR #584), where the customer's desk is connected ([`plugins.md`](plugins.md)): the case's ticket
  in Jira, ServiceNow or a TMF621 system, a link to it, how it is there and when it was read. Without one,
  *Open a ticket* or *Link existing*.
* **Circuits down** (ADR #587), where the customer's service level is on ([`operate.md`](operate.md)): the
  circuits this fault put down, each from its first alarm until the last one cleared, by itself. *Add the N
  affected* takes those the case's **Impact** names (ADR #615); any other is searched for. *Change*
  corrects the times, or says how much does not count and why.
* **Measurements** (ADR #594): what the routines read on the devices, optical power, OSNR, error rate, the
  distance to the end of the fibre, each with the limit it should keep and how it moved while the case was open.
* **Refresh**, the round arrow beside the actions (ADR #596), reads the whole case again, in place: what you were
  typing stays.
* **Feed**, **Customer update** and **In the queue** (each time it entered the queue, with its
  clocks) are the record's three tabs.

* **Take** makes the case yours and *Working*; the take clock stops. *Take it over* takes someone
  else's — an agent's too; *Back to the queue* gives yours back.
* **The customer update** — title, executive summary, description, current analysis, NOC next step,
  customer next step, next update and priority — is edited by the owner and read by everyone who
  can read the case. Each company whose equipment the situation touches may have its **own
  executive summary**; an empty one reads the case's. The update's clock (30 min) stops the first
  time it is complete. Setting the priority by hand makes it yours: the Broker no longer raises it.
  **Send customer update** (ADR #478) posts the saved, complete update to everyone who may read the
  case, the customer included. Emailing it is a step of its own (ADR #500): *Send email* on the
  feed, or *Customer update* in the email editor, which fills in the update and whom the case's
  last message went to.
* **Set pending…** names who the NOC waits on (customer, carrier or fiber provider, scheduled
  maintenance, dispatch, device access, connectivity, vendor, site access, field technician, RCA)
  and when it looks again. It needs the complete customer update. When the next update comes, or a
  person posts on the feed, the case returns to the queue — and to its agent, woken, its
  escalation time started over. A case waiting on *device access* or *connectivity* returns the
  moment a custodian lets the agents use a credential for one of its devices. A pending case does
  not climb.
* **Resolve…** records the cause and the solution and closes the situation on the Broker. Tick
  *I checked the device* only when the alarms are verifiably gone: then they are cleared too.
* **The feed** is the conversation and the case's history, each entry with its author's mark — an
  agent's glyph, the appliance's, a person's initial. Each post says who reads it — **Internal**
  (the NOC), **Specified** (the people you name) or **All with access** (the customer too). A viewer
  posts to *All* only, sees networks rather than addresses, and no names.
* **Send email** (ADR #500), beside *Feed post* above the composer, opens a small editor: **To**,
  **Cc** and **Bcc** (the addresses this case's emails went to are suggested), a subject that keeps
  the case's tag `[NetCoreNOC #…]`, and a body with paragraphs, lists, quotes, bold, italic,
  underline, links and a size. It leaves through the customer's mail server (Customers → Communications)
  and appears on the feed as an email, sent or not, with why. **Every email on the feed — ours and
  the customer's — has Reply and Reply all**: the recipients and `Re:` are worked out, the original
  is quoted, and the reply is threaded so the customer's mail client keeps one conversation. A
  customer's reply lands on the feed as theirs and puts a pending case back in the queue, its clocks
  running. Bcc is shown to who works cases only.
* **Automated** means a playbook is checking the case (ADR #463): each of its steps, and the
  device's answer, appears in the feed as an internal event under the playbook's name. Taking the
  case stops it — the person wins.
* **Run a routine**, beside *Send email*, runs one on this case now. It goes on without you: the case says which is
  running and for how long, and its conclusion is a line on the feed, the numbers out of their limits first (ADR #596).
* **An OTDR trace on the feed** (ADR #595) is drawn from the equipment's own file: where the fibre ends, what it
  loses, each event in a table, and the value under the pointer. *Picture* saves it as an image to send to a carrier,
  *SOR file* is the original, for any OTDR program.
* **A concentrator's RADIUS file on the feed** (ADR #621) is drawn the same way: the worst moment in a sentence, who was
  online, why sessions ended, how sign-ins went, and a table by port. It is recognised by what it says, whatever its name:
  accel-ppp's log, VyOS's (`show log` of the PPPoE server), FreeRADIUS's `detail`, `radacct` as CSV, and `radius.log`.
  The pointer reads one instant on every chart. No subscriber is named.
* **Files of any kind** (ADR #602): **Attach**, drop them on the case, or paste a screenshot. A log, a configuration,
  JSON, a capture (`.pcapng`), a BGP dump (`.mrt`), a backup… up to 12 MB each; a program is refused. **Files** lists
  them all. A press opens one:
  * a text is searched whole, a part on the screen at a time, and the number of a line opens the file around it. The
    phrases a routine looked for are a press away, on the feed too;
  * **What changed** compares it with the one of the same name that last came from the same device, in any case of it;
  * a file that is not text is downloaded, or read by a plugin of the customer's, with a button here (ADR #604);
  * **Take it out…**, for who attached it or an admin, erases it; its name and who did it stay.
* **Passwords, keys and communities read `<hidden>`** (ADR #603), in files and in what a command answers. They are
  taken out before anything is stored; the case says how many. Inside a file that is not text they are not.
* **Routines are written by a lead or an agent** (ADR #492) — in the console's guided form or
  through the API — for one customer or for every customer, with a tier: a tier-1 agent never sees
  a tier-2 routine. One is active as soon as it is stored and acts only through read-only commands
  and credentials whose agent access is on. An agent **runs one on a case** in a single call
  (`noc_run_playbook`): the checks run and are audited under it, and the routine's conclusion comes
  back as advice — nothing is applied. *Off* stops it matching new cases and being run.
* **A routine is also a tool** (ADR #533). It may declare **inputs** (`host`, `text`, `number`) and
  then runs with them alone — no case needed — from its page (*Run now*) or by an agent
  (`noc_run_playbook` with `inputs`). Without a `match` it never runs on its own: it is a tool,
  called on demand. *When asked* (`on_demand`) keeps the `match` and waits all the same: it says which
  alarm of a case it works on (ADR #616), and the case shows the element and interface before *Run*. Its page shows its **contract** — what it takes and each result it may answer
  — the same one the API serves, so an agent reads how to call it as it reads an MCP tool's schema.
  A step may **ping** or **trace** a host (an mtr-style report: loss and latency per hop, and where
  the path degrades) with **no credential**; may read **another device** (`host` per step), so two
  ends of a circuit are compared; may **save** a value it read (`save`, a regex) and test it
  (`is`, `is_one_of`, `number_above`…); and may **call another routine** (`routine`), whose result
  is the step's answer — a tree of reusable checks, at most three deep and never one already on
  the way. A `report` end returns a result code and a summary for whoever asked. *Check* validates
  a draft as a write would, nothing stored as a routine, and lists under the form what is valid but almost
  surely not meant (a test on an SSH step's status line for what the device answered); agents read the same rules and six worked examples
  from `noc_routine_guide` before they write one, and `noc_check_playbook` before they store it —
  the tree once, then only what changes, on the draft the check keeps (#539).
  A run asked for with no case uses only credentials of the routine's customer, or of none.
* **A routine measures** (ADR #594). In the form, a step that runs a command may read numbers from the answer: the
  words the number comes after, its name, its unit and the limits it should keep, which are yours to write. *Every
  number is within limits* is then one test. Two templates, both for Cisco: *Optical channel* (power, OSNR, error
  rate before and after correction) and *OTDR trace*.
* **It knows where the alarm is** (ADR #598): `{ip}`, `{port}` (`0/0/0/1`), `{interface}` (`Optics0/0/0/1`),
  `{index}` (the `ifIndex`) and `{entity}` go into a command. **Interfaces**, in *When it runs*, is how the
  interface's name starts: a routine for `Ots` runs on the span and one for `Optics` on the channel, though both are
  in one situation (ADR #600).
* **It brings a file into the case** (ADR #602): *Bring a file* fetches one by SFTP, with the device's credential, and
  **Keep the answer as a file** does it for a command or a plugin. There you write its name (`{ip}.log`), the phrases
  to look for, and other words after which something is to be hidden. The template *Log and configuration* does both.
  A scan takes its time, so a step may **ask again until** the equipment says it is done.

## NOC — Customers

A NOC serves several customers, each its own way (ADR #473). **Customers** lists them, a card each
with its elements, open cases and what its book holds; an admin adds one there (a customer is an
organization) and puts its elements in it from each element's page. A customer's page is headed by
its name and the brokers that point to it, and **one row of tiles** is both its summary and the way
between its parts, which are also the lines under it in the sidebar (ADR #591): each tile says what
the part holds, or that it is not set up. **Access**, **Communications** and **Routines** each have **Add plugin**
(ADR #579, [`plugins.md`](plugins.md)): an editor drafts one, an admin of the customer trusts it:

| Part | What it holds |
|---|---|
| **Instructions** | How the customer wants the NOC to act — how to name its cases, who to call first, what never to touch — written by people; beside it the **NOC memory**, what the NOC learned working its network, kept by agents one dated line at a time (and by people: *Add to the memory*, *Condense*). Its elements below, each opening on the Broker |
| **Work Contact** | Who to call, company by company — the customer, its fibre provider, a vendor — each company's people and desks in the order they are called (1st, 2nd…), with their phone (`tel:`), email (`mailto:`), hours and notes; each is whole however long, with a button that copies it. A viewer sees that a contact exists, not its details |
| **Additional docs** | What the customer handed over for troubleshooting — topology, sites and shelves, equipment, procedures — as PDF, Word, Excel, PowerPoint, Visio, CSV/TSV, text or PNG/JPEG up to 12 MiB. *Read* shows the text the appliance read from it (what an agent reads); *Download* gives the file |
| **Circuits** | How each one is **now** — affected, at risk, up, or without anybody measuring it — and why, with the affected first in reach (ADR #614). Every circuit, searched by any word of its fields, attributes, path or notes — a port, an ODF position, a site, a provider's reference. One circuit draws its **path** from the A end to the Z end, site by site, each hop's segment and coordinates (shelf, slot, port, mode, ODF Tx/Rx) and, where its ports are read, whether each is up and its traffic, errors and optical power over the last hours or days; then the NOC's notes on it and everything else the customer's sheet said. *Import a sheet* takes the customer's own spreadsheet — pasted from Excel with its header rows of sites and segments, or an Excel/CSV/TSV document already in its Additional docs — shows what it found, and stores it only when asked; a circuit of the same name is replaced, its notes kept |
| **Access** | The credentials that reach the customer's equipment — SSH (password or key), SNMP v1/v2c or v3, **Telnet over TLS** (or plain Telnet, for equipment with nothing else), an API, SFTP — and its mail server (SMTP, IMAP), each with its status light, what it grants and whether agents may use it (ADR #481). Stored here with the customer already chosen; opened one at a time behind a step-up, as in the vault. Only a custodian sees them. **From its brokers** lets the NOC read through the access of each broker of this customer that allows it, without ever seeing it (ADR #613) |
| **Communications** | How the customer is talked to. Its email (ADR #500): the SMTP credential this customer's emails leave through (or the appliance's server, Config → Email), the sender they go out as, and the IMAP credential replies are read from, every minute. Recipients and copies are chosen on each email, on the case's feed. A reply lands on the case's feed as the customer's and puts a waiting case back in the queue; *Send a test message*; and the log of every message sent or read — *Sent*, *Not sent*, *On the case*, *No case*, *Refused* — with why. Choosing a credential is a custodian's act. And its chats and tools, as plugins: Telegram, Slack, Jira, PagerDuty, a webhook, or its own |
| **Routines** | ADR #501: this customer's routines and the shared ones that also run on its cases, each with its tier, whether it is on, its checks, runs and last run. One opens below as its tree, its recent runs and **How it improved**: every version, newest first, with who wrote it, why (its note) and how its runs ended; an earlier one shows its steps, and *Start an edit from* it restores it as a new version. *New routine for …* opens the guided form with the customer chosen; an edit asks *What changed, and why*. A lead's list (ADR #470). Above it, the plugins a step may use (ADR #583) |

**Records**, at the top of the customer's page, is for its admins alone (ADR #611): for how long its closed
cases keep their files and what was written, as the line a case goes along after it closes; and **What was
done**, the audit rows about this customer, searched, opened in place and exported.

A case is the customer's whose equipment it touches, whichever broker heard it (ADR #586); with equipment
of two, each reader is shown those in their own scope: *Its customers* on the case record opens each
one's book — and an agent reaches the devices with that customer's own credentials.

The day the NOC stops serving a customer, an admin ends it from its record (**End service…**, ADR
#477): what goes (its instructions and memory, contacts, documents, circuits) and what stays (its
elements, back in the default organization; its cases and their history; its maintenance windows;
the audit log) is shown first, its name is typed again and the admin confirms who they are. Adding
it again reinstates it, its book empty. A circuit is removed from its own row in the list; one with
outages recorded is not, the day it ceased is written on it instead.

**Service level**, a link beside *Import a sheet* in **Circuits** (ADR #587), is optional and off until
somebody turns it on for that customer: a month of its circuits against its contract, to read, print or take
as a CSV ([`operate.md`](operate.md)).

## NOC — Agents

| View | The question it answers |
|---|---|
| **All agents** | Who the NOC's AI agents are and what each is doing. One line per agent — its mark on its role's tile, name and title, role and tier, *Entry* when queued cases start with it, its state (idle, running, paused, error), open cases, last run, and this month's spend against its budget — filtered by state. An admin hires one here, and finds how an agent connects over MCP. A new hire comes with a first-line engineer's instructions already written and, while no agent is, as the entry point (ADR #478): a name is enough for it to work the queue — the connected AI provider and its model are chosen, and its place, customers, job and wakes are closed lines that say what they hold (ADR #564) |
| **An agent** (each in the sidebar) | What this agent is, what it did and what it costs. The header: its state, who it reports to, how it runs, its last run, and *Assign a case*, *Run now*, *Pause* / *Resume*. **Overview**: its latest run (what woke it, what it did, its tool calls, its cost), runs per day by how they ended, how many succeeded, its cases by priority and by status, its cases, its chain of command and its spend. **Instructions**: what its manager wrote — served to it as the MCP prompt `noc_agent`. **Runs**: each run, opened to its steps — every tool it called with what it asked (never a lease, token or key) and how the route answered. **Configuration**: how it runs and its limits |

* **Hiring** (an admin's): who it is (name, title, mark), its place (role, tier, manager — or the
  NOC team — and whether cases start with it), how it runs — **Claude** (the appliance runs it
  through the Anthropic API, with an API key a custodian stored under Config → AI providers), **Webhook**
  (an agent elsewhere, woken by a signed POST) or **External** (it connects over MCP on its own) —
  what it is told, and when it wakes and its limits (heartbeat, escalation time, run time, monthly
  budget).
* **Its key is shown once**, when it runs elsewhere, with the MCP client configuration — the key
  read from the environment, never written in the file. The appliance never shows a Claude agent's
  key to anyone. *Issue a new key…* replaces it (the old one stops at once); *Retire…* revokes it
  for good, moves its reports up and lets its cases climb.
* **Pausing** an agent makes its key open nothing until it is resumed.

## NOC — the NOC itself

| View | The question it answers |
|---|---|
| **Organization** | Who reports to whom. A chart, the **NOC team** — the people — on top, then each agent as a card: its mark, name, role, tier, state and open cases. Choosing a card opens its place beside the chart: its manager, role, tier, whether cases start with it, and its instructions — which an admin changes there. An admin can also **drag an agent onto its new manager** (or the NOC team): a dialog proposes the tier one below that manager's and nothing moves until it is confirmed; a drop that would make a loop is not taken (ADR #477). A case climbs one tier each time it is not concluded in time or its agent escalates it — to its manager when the chart reaches the next tier, else to whoever works there — and the tiers are filters (ADR #523): a minor or major case starts at Tier 1, a critical one at Tier 2 (an entry agent first, else anyone there); a minor case stops at Tier 2, a major one at Tier 3, and Tier 4 works critical cases alone. Past its ceiling, or with nobody at the next tier, it comes to the NOC team. Tier 1 asks Tier 2 a question by mentioning it on the feed; the case stays Tier 1's |
| **Vault access** | Who holds the vault — custodians, NOC leads (who read the KPIs and the playbooks) and the tokens that are agents (*Custodians & agents*, for admins) — and the device credentials **no customer owns yet** (*Not assigned*): each opened below, with its facts, **Check now**, **Reveal…**, **Change…** (where its customer is chosen), agent access, its leases and its own audit history (ADR #481). A customer's credentials are in its book; the AI providers' keys under Agents |

The **AI providers** (ADRs #471, #481) are a screen of **Config**: Anthropic, OpenAI, Google AI
Studio, xAI, Meta, a local Ollama and Ollama Cloud, each a card with its mark, keep the keys the
NOC's agents think with; a cloud key goes only to its own API, and a custodian lists the models it
may use. **A local Ollama takes no key** (ADR #477): it is connected by where it runs, and opens on
the models pulled there — which can call tools, and so work a case, the one to try first named.
Since ADR #487 **Connect Ollama finds it by itself** (this host, `host.docker.internal`, a compose
service `ollama`, the Docker bridge, the container's gateway) and lists the servers that answered,
with their models; each model can be **tried** — one timed turn with one tool, "Called the tool ·
2.1 s" or "Answered without the tool" — before an agent is hired on it. An Ollama agent has a
**context window** (16k by default; 8k to 64k), which is what lets a local model read its whole
instructions and tools.

Every credential, wherever it is listed, shows a status light (green answers, yellow intermittent
or slow, red does not answer, grey not checked), the name, where it works, what it grants and
whether agents may use it.

* **Only custodians see the vault**: every admin, and each editor an admin names under
  *Custodians & agents*. Anyone else who opens a customer's Access or the vault is told why and
  shown nothing.
* **A new credential** is a type (SSH with a password or a key, SFTP, SNMP v1/v2c or v3, Telnet,
  API token, SMTP, IMAP, other), the access it grants on the device (view only, diagnostic,
  operator, root), where it works (host, port, protocol version), its customer, and its fields. The fields are drawn from the server's own
  catalogue, secret ones are password inputs, and none is ever pre-filled again.
* **Revealing, changing, deleting, and letting agents use a credential** each open a step-up card:
  your username and password again, and an authenticator code — the code field is shown disabled,
  with the reason, until two-factor sign-in exists. A revealed credential is shown once, secret
  fields masked until you press *Show*, and hidden again after thirty seconds. Switching agents
  **off** never asks for a password: the off switch must always be reachable.
* **The light is about the endpoint**: green means the host answered (an SSH greeting, an SMTP
  banner, an open port), not that the password works — the panel says so beside it.
* **Agents** are the NOC's agents (*Agents* — each hired with a key of its own), and any service
  token an admin named under *Custodians & agents*. They never see a secret:
  they lease a credential a custodian switched agents on for, and each lease, use and end is in the
  credential's history.
* **SSH host key**: the first SSH connection to a device pins the key it presents, and the panel
  says when; a different key later is refused. After replacing a device, *Forget…* (a step-up)
  lets the next connection pin the new one. Changing the host or port forgets it too.

**Your account** opens from your photo and name in the top bar (ADR #482): a header with your photo
(the camera badge or *Upload photo* changes it), your name, role and whether two-factor is on; then
three tabs — **Profile** (display name, recovery email and a **Brief Summary** of up to 600
characters, ADR #533), **Security** (two-factor sign-in: when it
was set up and last used, recovery codes left, *New recovery codes* and *Move to a new phone*, each
asking for your password and a current code; and your password) and **Permissions** (what you can
do, by category, with each capability one click away).

**The Overview before the first trap** (ADR #483) is three pictures instead of a paragraph: point
your equipment's traps here (the destination to copy, and a live "waiting" mark), confirm the
situation and open a case, and the NOC works it. It turns into the real Overview by itself.

### Signing in (two steps since ADR #482, one card since ADR #561)

One card, in the middle of the page, that never needs scrolling. **The password**, then **the
six-digit code** from your authenticator app; the sixth digit submits. No phone? "Lost your phone?
Use a recovery code".

The first time — and after an admin reset — the card walks three stages instead: **Scan** the QR
code (the key as text on request); **Recovery**, ten codes to copy, save or show, which opens the
next stage; **Code**, the first one your app shows. The codes and the key are hidden by default:
Copy and Save need nothing on screen, *Show* draws dots and a warning, and only *I'm ready — show
them* reveals them. Only a right code opens the session, and a wrong one says how many tries are
left.

The sign-in screen is the card and nothing else it does not need: username, password, and — once an
admin has set up **Config → Email** — **Forgot your password?**, which emails a single-use link to
the account's recovery address. The link opens a new-password form with the same confirmation and
length indicator as every other password form. Without email, the card says to ask an admin.

With [single sign-on](sso.md) the first button is **Sign in with** your provider, and *Sign in with a
password* is a line under it — *Emergency access* where only the super admin may use one (ADR #574). A
link opened before signing in still opens its screen afterwards. An account of the provider's has its
role, its reach and its email read-only here, says which groups gave them, and confirms what asks for a
confirmation in a window at the provider (ADR #573).

### Access: roles and people (v0.25.0)

A role is the most a person can ever hold. On **Roles** you can give every person of a role less;
on a person you can give that one person less again. Neither can give more: a capability above the
role is drawn locked with the role that holds it. **The admin role is the exception: it always
holds every capability** (v0.30.0), so its grid is drawn as a fact and an admin person's access
cannot be narrowed — give someone the editor role to give them less. A service token of any role
can still be narrowed. Every change is a new version of the policy, audited, and **Roles →
History** restores any earlier one. An account you create has to set its own password at first
sign-in.

### Service tokens and the API reference (v0.30.0)

Below the tokens, the **API reference** lists every call the appliance serves, grouped, each with
the capability it needs, whether its answer depends on visibility, its parameters and a ready
`curl` using `$NETCORENOC_TOKEN`. **Calls available to** narrows it to what a viewer, editor or
admin token — or one of your tokens, with its own narrowing — may call. It is read from the
appliance's own OpenAPI schema, so it is never out of date. The schema itself is at
`/api/openapi.json` for code generators, to any signed-in person or token (ADR #535):
`curl -H "Authorization: Bearer $NETCORENOC_TOKEN" https://<appliance>/api/openapi.json`, or, with
no token, `python -m netcorenoc openapi --output openapi.json` on any host with the release.
`/openapi.json` redirects there.

### Traps and Email (v0.30.0)

**Brokers → a broker → Traps** (each broker's own since ADR #525; *SNMP* before v0.34.0): every v1 and v2c trap is accepted
out of the box. Switch off a version you do not use; accept only listed communities (each shown
afterwards by its first letter and length); add SNMPv3 users — name, security level, authentication
and privacy protocols and passphrases, and optionally an engine ID — with the Cisco IOS and Net-SNMP
lines that make a device send as that user. A broker follows the Default broker's policy until it
is given its own (*Give this broker its own policy*) and returns to it with *Follow the Default
broker's again*; replay protection is the Default broker's, for every broker. One SNMPv3 user name
means one set of keys on the appliance. What each broker refused since start is counted by reason.
A save applies at once.

**Config → Email**: pick the provider (Gmail, Microsoft 365, Yahoo, iCloud, Zoho, SendGrid,
Amazon SES, Mailgun) and enter the address and an app password, or choose **Custom SMTP server**
for every field — host, port, security, sign-in, certificate verification, timeout. **Send test**
reports what the server answered. The console address for links is filled from the address you
are using; set it to the one people reach.

### Photos

A photo is cropped to a square and re-encoded at 192 px in your browser before it is sent, which
removes its location data; the appliance checks it again and keeps at most 64 KB. Without one, the
console shows initials. Viewers see only their own photo; editors and admins see everyone's, as
they see names in a situation's history.

**A person's profile** (ADR #533) opens from their photo or name wherever the console shows one —
a case's feed and holder, the NOC overview, a situation's history (`#/people/<id>`): their photo,
name, username, role, since when, whether the account is disabled, and their Brief Summary. It is
read-only, and follows the photo's rule: a viewer opens only their own; for anyone else the
answer is the same *no such person* as for an account that does not exist. It never shows an
address.

### Passwords, and the two things the appliance will not let you do

Both password forms — the forced change at first sign-in and the change on **Your account** — ask
twice, refuse a mismatch **before sending anything**, and offer a reveal control that is off by
default and reachable from the keyboard. The length indicator beside the new-password field reports
the bound the *server* enforces, served on `/api/me` and beside the forced-change demand; the
console carries no copy of it. The rule is length and only length: 12–128 characters, no
composition requirement, no expiry ([NIST SP 800-63B](https://pages.nist.gov/800-63-3/sp800-63b.html)).

Changing your password **signs out every session the account holds, including the one you are
using.** The screen says so before the click and after it.

The appliance also refuses to remove its own last administrator — a role change, a deletion, and
(when one exists) a disable are all refused while exactly one enabled admin remains. **People** shows
that account's role as locked rather than offering a control that would fail. If an appliance ends
up with no admin anyway, [`troubleshoot.md`](troubleshoot.md) has the recovery; before v0.15.3 there
was none (F79).

## The Overview: six questions, in the order you ask them (v0.16.7)

The landing screen answers six, top to bottom, and the order is the decision rather than the
layout:

1. **How bad is it** — active alarms by severity: critical, major, minor, warning, `indeterminate`,
   and **unplaced**. The last row is the one to read first on a new appliance, and it is explained
   below.
2. **What is happening** — alarms **active** at each point of the range you pick, stacked by
   severity band, `unplaced` included (v0.23.0). A burst that is still active stays on the chart;
   its last point equals the severity card. The range reaches the query: *7d* reads seven days.
3. **What needs working** — *Open situations*: how many are New and how many Open, and the six
   newest of the one you pick.
4. **Which element is worst** — the six assets with the most alarms active now (as many rows as
   the Situations card beside it, so the two end level), counting Critical, + Major, + Minor or
   All, each with its trend. The count opens its timeline. Beside it, a compact graph of the estate
   in the Graph screen's layout.
5. **Is the appliance itself keeping up** — the trap rate and the correlation latency (p95) first,
   then CPU, memory, storage, the database and the queue, as series (v0.29.0). A rising rate with a
   flat latency is a busy network handled; a rising latency is the appliance falling behind before
   its queue shows it.
6. **Which model decides** — who decides, then three charts: score by model, ROC (held-out generated
   data) and the challengers' live agreement with the champion. The Judge screen has the rest.

**A chart point is the most alarms active at once inside its bucket** (v0.29.0), and buckets sit on
fixed boundaries — a multiple of the bucket width, never "now minus the range". Before, each refresh
re-cut the buckets at the instant it was asked and read one instant per bucket, so a burst between
two readings vanished and reappeared and the chart changed shape on every refresh. The number
labelled *now* is the count at this instant.

**Planned work** is three counts — running, scheduled, to confirm — the coming week as seven
columns (how many windows start each day), and the next three windows with "and N more". The
running tile turns red: while a window is in force, the counts on the rest of the screen are
incomplete by construction. With nothing planned the card is one line: no alarm is suppressed
anywhere (ADR #490).

**Trap pipeline** is one strip of tiles — backlog, oldest waiting, in and classified per second,
the decision latency's p95, the share within the KPI's target and limit, the spool — each note in
the tile's tooltip; then the delay buckets as one bar and two short charts, throughput and backlog
(ADR #490).

### Why the severity panel may read `—` on every band

**Because the appliance has not been able to place your alarms, and says so rather than guessing.**
It learns severity from the trap stream: a varbind becomes the severity field only when a small
vocabulary match **and** an ordinality check against observed alarm lifetimes agree, and the second
check needs fifty *closed* alarms on the element. Until both agree, every alarm counts under **not
placed** and every band reads `—`.

A `0` would be a different claim — *"I checked every active alarm and none is critical"* — and the
appliance has not checked. Once it has placed something, an empty band reads `0`, and the two
readings mean what they say.

**To fill it now**, declare a severity for an alarm class: *Alarm classes → a class → severity*. A
declaration takes precedence over the learned value at read time, moves every active alarm of that
class at once, and the panel says how many of its bands came from a declaration so the two are
never confused. Nothing overwrites what the appliance learned.

**Every chart names its source and the span it actually covers**, and the span comes from the data
rather than from the window that was requested: ask for seven days on a busy appliance and the axis
will tell you it is showing the most recent minute, because the read is bounded at a thousand
alarms. A metric the host will not give up renders `—` and the words *not measured*, never `0`; a
gap in a series **breaks** the line rather than being drawn through.

Three things that would be reasonable to expect and are **not** there, because nothing measures
them: **top elements over a chosen week** (the appliance counts alarms active now, not a count over
a window), **severity over time** (measured on this project's own corpus, the whole alarm history
spans 1.14 seconds and nothing has cleared, so a time axis would be a claim about a corpus rather
than a statement about the data), and anything derived from the sampled shadow opinions. All three
would need a table, columns and a route parameter of their own; none is planned.

The host and work series — trap rate, correlation latency, CPU, memory, storage, database and queue
depth — are sampled by the appliance every 30 s and kept for seven days (`host_sample`; the trap
rate and latency since v0.29.0), so the range you pick reaches the query and a reload loses nothing.
A series starts at the first reading; a bucket with no reading draws nothing rather than a zero.

## The screen this product exists for

**Situations** is a list of dense cards — id, status, alarm count, age — that expand in place. An
expanded card shows the probable root cause, the member alarms in a compact table with severity
encoded in colour **and** a four-bar level **and** text, and then the section the whole product is for:

> **Why these were grouped**

One row per link, carrying the score, the pair, and **the three named terms with each term's number
beside its bar**: temporal, class affinity, entity affinity. You can answer *"why did the system
group these alarms?"* without leaving the screen.
[`correlation.md`](correlation.md#reading-a-breakdown) is how to read one.

## Working a situation (v0.16.0)

A card carries **three states**, and the tabs above the list are those states: **new** (the
correlator formed it and nobody has looked), **open** (an operator has touched it), **resolved**
(it is finished, and `resolution` says why — `operator`, `self_cleared`, `idle`, `merged`,
`manual_clear`). *"The network fixed it"* and *"nobody looked at it for an hour"* are different
facts and the console now says which.

**Only *Confirm grouping* opens a situation** (ADR #489). Merging, moving members out, splitting
one off and clearing by hand keep it on the New tab — they correct the grouping, they do not accept
it. A merge into a New situation leaves it New; a situation with no member left (merged away) is not
listed.

Every operation on a card is a **statement**, and the card is laid out so the statement comes
first: one row of decisions above the member table, the table itself, and then the two questions
you only sometimes ask — *why did it group these* and *is the grouping shaped wrong*.

| control | what it says | what it teaches |
|---|---|---|
| **Confirm grouping** | these belong together | every pair in the situation, positive |
| **Start working this** (an open situation) | the NOC works this one: its case opens in the queue (ADR #480) | nothing about the grouping |
| **Move N selected…** → a situation | they do not belong here, and they belong there | a negative pair against the members they left, and a positive against the ones they joined |
| **Move N selected…** → *A new situation* | these do not belong with the rest | a negative pair for each marked member against each unmarked one |
| **Merge…** | these are one incident | the cross pairs, from the two memberships as they were |
| **Save** a name | nothing about the grouping | nothing |
| **clear**, beside a member alarm | this ALARM is stale | nothing |

**Merge… sits in the decision bar, beside Confirm** (ADRs #489, #588), and reads **Move N selected…**
once members are ticked. It opens one window: New and Open situations in one list, **the most likely
related first** — devices in common, the same customer, how close they started, each row saying why.
For a move, *A new situation* heads the list: these members on their own. Picking a row draws which
situation joins which and how many alarms the result holds; nothing is sent until the button that
says it is pressed. An Open situation always stays, and otherwise the picked one joins this one.
There is no situation id to type and none to remember.

**A long membership is drawn fifty rows at a time**, with *Show more* and *All* under it. The box in
the header marks every member, drawn or not.

**A move of several alarms is one gesture** (v0.29.0): one request, one history row, and one
negative label — the moved set against the members it left; pairs inside the moved set are asserted
neither way. **Ticking every member offers *Merge…* instead**: moving them all
would leave an empty situation behind, so the server refuses that move and the console sends the
merge, which leaves one situation. The history folds repeated identical gestures into one row
(`move · 20 alarms`), and **Confirm stays offered after a move or a merge** — a restructure changes
a grouping, it does not say the result is right.

***Grouping is wrong* is gone** (ADR #489): measured as almost never pressed — an operator fixes a
wrong grouping by merging or moving instead, and those assert the same negatives. The `split`
verdict route stays for programs.

The last two are the release's central distinction. A hand-clear is a fact about an alarm's
lifecycle, not about whether the grouping was right, so it carries **no confidence control** and
reaches the correlator through nothing.

**How sure are you?** — *Unsure*, *Likely* or *Certain* (ADR #588). A gesture is evidence, and evidence
that cannot say how sure it was is evidence you cannot weigh later. The three carry 40, 80 and 100 %;
the weight that produces is `0.6 + 0.4 x c`, so *Likely* counts at 92 %, and below 50 % the action
still happens and teaches nothing. Your confidence is stored
**per gesture and per operator**, exactly as you gave it — it is never folded into a weight at rest,
so a later release can check whether your stated 0.8 corresponds to being right eight times in ten.

**What has been done to this situation** is the card's third section: every gesture, its actor, its
confidence and its age, appended and never edited. The situation's `id` is still its identity and
its permalink still works; a name is a label on top of it.

## Telling the appliance what you already know

The appliance starts knowing nothing about your network and learns it from the trap stream. Three
things it cannot infer, and until v0.16.3 had nowhere for you to write down, are declared from the
member row itself — the row where the trap appears, while you are looking at it:

* **which equipment this is.** The name appears on this row, on **Entities**, and on the **Network
  Graph**, because all three read the same record. It is a label, not a rename: correlation is
  keyed on the address and is unaffected.
* **what this trap means.** The name appears on every alarm of that class, on the **Trap
  catalogue**, and on the timeline. Where you have not named one, the row shows the vendor the appliance
  resolved from the OID's enterprise arc, beside the OID — a vendor is not a name, so it never
  takes the name's place.
* **how serious it is.** Per kind of trap, from the five severities the appliance renders.

**What you declare wins, and what the appliance learned is kept.** The pill marks a declared
severity and names the learned one in its tooltip, and *Clear* puts the appliance's own value back.
Nothing you declare here teaches the correlator anything: a name is not a claim about which alarms
belong together, and a severity is a claim about a kind of trap rather than about a link.

**One interruption, and only one.** If the appliance has *learned* a severity here — which takes
200 observations and 50 closed alarms whose lifetimes confirmed the ordering — and your declaration
is two or more steps away from it, the row asks you to confirm and shows you what it learned.
Cancel writes nothing. Anything closer than two steps is saved without a word.

## Settings — three classes, and one has no controls

*Mechanism* is yours to set, with the cost stated beside it. *Hardening-only* you may make stricter
and not looser — the project floor is shown, and a looser value is refused with the reason, by the
console before it is sent and by the appliance if it is sent anyway. *Structural* is a fact with no
control: `seal: 0 queries` has no edit box because it is a guarantee, not a preference.

Since ADRs #526 and #590 each section is a line in Config's sidebar with its own address, and reads as
Paperclip's settings do: a few cards of rows — the setting's name and one line of cost on the left, its control or
its value on the right. Each card carries its class as a tag (*Yours to set*, *Stricter only*,
*Always true*, *Needs a restart*). A live value has a small badge saying where it comes from
(*Default* — the environment — or *Saved here*); the three columns (environment default, database
override, effective) are one click away under *Where each value comes from*, so *"why is this value
what it is?"* still has an answer on screen. Nothing is saved until the save bar, which appears only
while something differs, is used; lowering history opens the deletion review instead of saving.
Opening another section, or closing the tab, while a change is unsaved asks first: *Stay*, or
*Discard and open …* (ADR #528).

## Nothing destructive happens without a preview

The apply control does not exist until you have asked what would be destroyed. Where a route has no
preview mode, the console says so rather than inventing a count.

## Appearance and keyboard

The look follows Paperclip (ADR #479): neutral grey surfaces with hairline borders, one blue accent
kept for state (links, focus, the active plane), Inter served from the appliance itself
(`vendor/inter-*.woff2`, so the CSP still allows nothing from elsewhere), one segmented control for
every range, tab and plane switch, and frameless charts on a hairline grid. The mark is an **N**
drawn as a network: four nodes and three links, the diagonal for the Broker's correlation and the
ringed node for the probable root cause (`app/shell/logo.js`, the same drawing as `favicon.svg`).

Dark, light, or your system's preference; compact or comfortable density; and since v0.16.4 the
sidebar collapses to icons. All three are remembered in cookies that carry a name from a closed set
and nothing else — never a user id, never a token ([#172](adr/0172-theme-persistence-goes-to-a-cookie-not-localstorage.md), [#290](adr/0290-the-sidebars-state-is-a-cookie-because-the-themes-already.md)).

The sidebar is **one tab stop** with arrow-key navigation, and focus moves into the work area when
you navigate. Collapsed it is icon-only, so every item keeps its label in the accessible tree and
gains an explicit name carrying its badge — a collapsed rail's accessible name is the whole of its
usability for a screen-reader operator.

## Autonomy, and the kill switch (v0.26.0)

Autonomy is off until an admin turns a grade on in **Brokers → a broker → Learning → Autonomy**
(each broker's own, ADR #514; the top bar's mark opens it): *grouping* (accept a
model-made situation as an incident), *naming*, *closing* (resolve a situation whose remaining alarms
are quiet and cannot clear themselves), *severity*. Every act names the model that made it and the
evidence it acted on, and is later judged by what operators did next; when agreement falls below the
floor, autonomy **turns itself off** and the bell says why. While any grade is on, the top bar of
every screen says so and carries **Stop autonomy** — one click, for an editor or an admin, that turns
every grade off. A model's name for a situation is marked as the model's; your rename replaces it.

## The top bar: what it holds, and what it stopped holding

Until v0.16.4 it carried four counters — devices, classes, active alarms, open situations. At
390 px they wrapped it onto four rows, and with the nav strip and the warning banners **360 px of
an 844 px phone** were spent before the work area began. They are gone; it is 94 px now.

What replaced them is two disclosures:

* **the bell** (ADR #589) — who mentioned you, one line a case, and what the appliance wants dealt
  with, one headline each. Pressing a line opens the case or the screen that fixes it, its **×** puts
  it away, and *Clear all* does so for every line. The number counts what is new to you — mentions,
  and traps being lost now; standing warnings are a dot.
* **the health control** — one word summarising whether the appliance is keeping up, then CPU,
  memory and storage as three meters with a two-hour sparkline each, then the backlog, p95 latency
  and the derived trap rate on one secondary line. "Behind" means the oldest trap waiting to be
  classified is past the KPI's target (ADR #451). The three host readings are stdlib reads
  (`/proc/stat`, the cgroup's limit, `os.statvfs`) and the dependency count is still five. It opens
  on hover as well as on click, because health is a glance; the bell keeps click only, because a
  warning is something you act on.

**A mention leaves** once its case is opened or closed, once put away, or after 14 days; the case keeps
the conversation. **A warning is hidden, not deleted**: its × hides it from you for seven days, and it
comes back if it is still true — a security one too, since a warning one press could silence for good
is how appliances ship insecure. It leaves by itself once fixed. *N hidden*, at the foot, shows them
again; an admin can always see who hid one.

An **ingest gap** is still a banner above the work area as well as being in the bell: a panel an
operator has to open is the wrong home for *"traps are being lost now"*.

## Which clock every time is in

Every absolute timestamp reads `2026-09-06 14:32:07 -03:00` — your browser's zone, with **the
offset from UTC in the text**, not only in a tooltip. The top bar names the zone itself, because a
name and an offset are different facts: the first says whose clock, the second makes the arithmetic
against a UTC log trivial. The database stores every instant in UTC (`timestamptz`).

**A trap's timestamp is when the appliance received the datagram**, not when the equipment raised
the alarm — [`operate.md`](operate.md) says why that matters after an incident.

## Two regions, and there used to be three

The shell is a navigation sidebar and a work area. Until v0.15.2 there was a third — a 320-pixel
detail panel — and **no view ever wrote to it**: it showed *"Select something to see its detail
here."* on all seventeen screens, permanently, and was hidden outright below 760 px. It is removed
rather than completed ([decision #219](adr/0219-the-detail-panel-is-removed-because-no-view-populates.md)), because what a selection would have
shown is already in the expanded card, in place. The work area is 320 px wider on every screen.

## Two things the console does not do

Stated here rather than discovered:

* **The network graph is not keyboard-operable** and has no screen-reader equivalent beyond its
  label. Everything it shows is on the **Entities** screen as text, and the graph says so. No
  screen-reader testing has been performed.
* **There is no uptime figure**, and no per-process breakdown. What the appliance measures — CPU,
  memory and storage, from stdlib reads (`/proc/stat`, the cgroup's limit, `os.statvfs`; no
  `psutil`) — is in the top bar's health control on every screen, with a two-hour sparkline each.

## How the console is tested

By executing it. `tests/support/domharness/` links and evaluates the whole ES module graph —
including the vendored bytes `CHECKSUMS.txt` pins — in a DOM under `node:vm`, and drives it against
responses captured from the real server. Five invariants are asserted behaviourally rather than by
reading the source as text: the per-role screen boundary, the partial-split payload, a gesture
surviving a server-sent update, escaping, and least privilege at the client.

It needs **Node ≥ 22 on `PATH` and nothing else**, and `make dom` prints how many tests actually
EXECUTED. Without Node they **skip, loudly** — `27 skipped` rather than `27 passed`, and that
difference is the one to read.

**And it cannot see everything.** The harness cannot see whitespace and cannot see emptiness: v0.13.0
shipped six visual defects with 1428 tests green, and v0.14.0 five with 1542. If you change anything
rendered, open a browser.

## Maintenance: declaring planned work (v0.21.0)

A **maintenance window** says *"this equipment is going quiet on purpose, between these two
instants, in this time zone."* A target under a window is **not collected by default**; what still
gets through is the set of rules you write.

### The form is four cards, one at a time

Never two hundred fields at once. Each card collapses to a one-line summary, so you can see where
you are without scrolling:

1. **What** — a name, an optional description, the organization, and who may see the details.
2. **When** — the site's time zone (shown as a value; type a city to change it, or *Use mine*),
   start and end, with presets — *Now*, *In 1 h*, *Tonight 22:00* for the start and 30 min to 8 h
   for the length. Moving the start keeps the length. The patch band either side defaults to
   **1 minute** (v0.29.0; it was 10, which hid real faults either side of a short window). The bar
   under the fields draws the window and both patch bands to scale; it is hand-written SVG, so the
   test suite can read each band's width as a number rather than look at a picture.
3. **Where** — the elements. The card shows a live count of devices and active alarms this would
   affect, computed by the **same code the API's `preview` runs**, so the number you read and the
   number an agent reads cannot disagree.
4. **What still gets through** — the per-target rules.

Every open card ends in one row: **Back** on the left, **Next** (or the submit) on the right.

### The time zone is mandatory, and it is a zone rather than a city

Search for the city you think in: *Brasília*, *Washington*, *Beijing*. The picker shows the city
and stores the canonical IANA zone (`America/Sao_Paulo`, `America/New_York`, `Asia/Shanghai`) —
none of those three cities has a zone of its own, and a window stored under a label its `zoneinfo`
cannot load would schedule at the wrong hour. Every time is shown twice: **site time** and **your
time**, because the person declaring the work and the person on shift are often not in one place.

### Three kinds of rule, and how they compose

| Rule | *"Collect only…"* |
|---|---|
| **Severity** | …alarms at or above a severity |
| **OID subtree** | …traps whose trap-OID, or whose varbinds, sit under an arc |
| **Time slot** | …traps inside a narrower window than the whole |

> **Rules of different kinds are ANDed; rules of the same kind are ORed.**

So *"only critical alarms"* on one host and *"only traps between 11:15 and 11:20, and only OIDs
under `1.3.6.1.4.1.2011.5.25.31.1.1.1.1`"* on another is one window with two targets — and the
second host's trap at 11:17 on an unrelated OID does not pass, because the slot and the subtree
intersect. Two subtrees on one target are a union, because you wrote the second one to admit more.

An OID rule matches on **arc boundaries**. A rule for `…1.1.1.1` admits `…1.1.1.1.4.2` and does
**not** admit `…1.1.1.10`: the tenth column of a table is not inside the first column's subtree.

### Over six hours, somebody has to agree

Up to six hours the window takes effect as scheduled. Over six hours it waits in **Pending
confirmation** and **suppresses nothing at all** until an editor or an admin confirms it — if
nobody does, it expires having suppressed nothing, which is the safe direction. A window an **agent**
created always waits for a human; a window you created yourself you may confirm yourself — and,
from v0.29.0, **as you schedule it**: the review card offers *Confirm it now* (on by default) and the
button reads *Schedule and confirm* (`confirm: true` on `POST /api/maintenance-windows`; refused for
a service token). That matters for work that starts now: a long window left pending expires at its
start, so a separate Confirm pressed a minute later met a window that no longer existed. A refused
Confirm now says why on the window's row, and the list re-reads itself every 30 s. A deployment that
wants two different people can withhold the confirm capability from the role that holds the write
capability; they are separate for that reason.

### What happens to a fault that outlives the window

**By default, nothing** (v0.24.0). A window discards what it covers: no alarm, no situation, during
the window or after it. That is what a window is for.

If you want to know about faults that started during the window and never cleared, tick *"When it
ends, report faults it suppressed that never cleared"* on the window. The appliance then keeps a
**state ledger** while the window is in force: per element, class and instance, whether it saw a
raise and whether it saw a clear. Six numbers, and **no varbinds, no severity and no payload** —
recording those would be collecting the trap you asked it not to collect. When the window closes,
everything raised inside it that never cleared appears **together, as one situation for the
window**, each alarm marked *"raised during maintenance, still active"* and with **no severity**:
the appliance is not failing to place one, it never saw the trap.

The marker stays while the alarm is still active and has not been reported again since the window
closed; an editor who has seen it can acknowledge it (the ✓ beside it), which records who and when
and leaves the alarm exactly where it is.

### Changing a window that is running

Open the window's row. A running window can be **ended now**, **extended** (+30 min, +1 h, +2 h) or
**shortened**, and its name, description and visibility edited. Its start, zone, patch band,
targets and rules cannot change while it is in force — end it and schedule another — because the
minutes already past must answer to the window that was actually in force.

### The marker every role sees

A device or a situation under planned work carries a badge saying so, with how long is left — on
**every** screen, for **every** role, including a viewer looking at a window whose details are
restricted. A host that goes quiet with no marker reads as a healthy host, which is the one way
this feature could make an outage harder to see. What the window *is* — its name, its owner, its
rules — follows its visibility setting. That it exists does not.

## Explanations live behind the `i` (v0.22.0)

A sentence the console still needs sits behind a small **i** beside the thing it explains, never as
a paragraph above it. The **i** is a button: Tab reaches it, Enter or Space opens it, Escape closes
it, and a screen reader hears the text on focus without opening anything. Nothing is hover-only.

## A situation's sequence of events, for the RFO (v0.23.0)

The situation icon beside a card's permalink opens `#/timeline?sid=N`. Above the usual lanes and
bursts — narrowed to that situation's alarms and to its whole span — the **Sequence of events**
lists one step per element and trap, in the order they were first seen, with the offset from the
first (to the hundredth of a second), the count and the severity, on a time axis. The first step is
marked *first*: where the chain starts and the likeliest trigger, which is a reading and not a
verdict. **Copy as text (RFO)** puts the same rows on the clipboard for the outage report.
