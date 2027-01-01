# Decisions, by release

Written by `make adr-index` from the files of this folder; do not edit it. `#N`, `ADR #N` and
`DECISIONS #N` anywhere in this repository name the file whose name starts with that number. The
rules are in [`README.md`](README.md).

## v0.35.0

- [615](0615-one-port-one-alarm-and-a-screen-that-keeps-up.md) One port, one alarm, and a screen that keeps up
- [616](0616-a-routine-that-waits-to-be-asked-says-where-it-works.md) A routine that waits to be asked says where it works
- [617](0617-an-agent-is-stopped-by-who-sees-all-it-serves.md) An agent is stopped by who sees all it serves
- [618](0618-a-service-is-back-when-its-last-alarm-cleared.md) A service is back when its last alarm cleared
- [619](0619-what-nobody-runs-leaves-the-tree.md) What nobody runs leaves the tree
- [620](0620-what-a-trap-says-is-read-from-its-mib.md) What a trap says is read from its MIB
- [621](0621-a-concentrators-file-is-read-as-sessions.md) A concentrator's file is read as sessions
- [622](0622-a-case-is-called-by-its-probable-root.md) A case is called by its probable root
- [623](0623-a-server-that-dies-is-noticed-in-seconds.md) A server that dies is noticed in seconds

## v0.34.0

- [588](0588-a-merge-is-one-window-that-draws-its-result.md) A merge is one window that draws its result
- [589](0589-the-bell-is-headlines-that-go-away.md) The bell is headlines that go away
- [590](0590-config-is-a-part-of-its-own.md) Config is a part of its own
- [591](0591-a-screen-uses-its-width-and-says-things-once.md) A screen uses its width and says things once
- [592](0592-a-line-in-the-picture-can-be-followed.md) A line in the picture can be followed
- [593](0593-devices-are-told-the-port-that-listens.md) Devices are told the port that listens
- [594](0594-a-routine-reads-numbers-with-the-limits-they-keep.md) A routine reads numbers, with the limits they keep
- [595](0595-the-otdr-trace-comes-to-the-case.md) The OTDR trace comes to the case
- [596](0596-a-routine-asked-for-goes-on-by-itself.md) A routine asked for goes on by itself
- [597](0597-clears-by-the-vendors-other-names.md) Clears, by the vendors' other names
- [598](0598-a-routine-knows-where-the-alarm-is.md) A routine knows where the alarm is
- [599](0599-one-trap-for-every-fault-is-one-alarm-for-each.md) One trap for every fault is one alarm for each
- [600](0600-a-routine-says-which-interfaces-it-is-for.md) A routine says which interfaces it is for
- [601](0601-the-noc-is-asked-once-whether-a-fault-is-over.md) The NOC is asked once whether a fault is over
- [602](0602-any-file-may-go-in-a-case.md) Any file may go in a case, and no format needs a module
- [603](0603-secrets-are-hidden-where-the-text-enters.md) Secrets are hidden where the text enters
- [604](0604-a-plugin-is-given-a-file-or-brings-one.md) A plugin is given a file, or brings one
- [605](0605-a-device-that-is-off-sends-no-trap-so-it-is-asked.md) A device that is off sends no trap, so it is asked
- [606](0606-syslog-is-chosen-at-the-socket.md) Syslog is chosen at the socket, and read by whole sentences
- [607](0607-gnmi-comes-in-as-the-traps-it-replaces.md) gNMI comes in as the traps it replaces
- [608](0608-the-wiring-is-read-and-a-person-has-the-last-word.md) The wiring is read, and a person has the last word
- [609](0609-a-case-says-whose-circuits-it-reaches.md) A case says whose circuits it reaches
- [610](0610-the-database-keeps-customers-apart-too.md) The database keeps customers apart too
- [611](0611-each-customer-says-how-long-it-is-kept.md) Each customer says how long it is kept, and reads its own audit
- [612](0612-a-broker-has-its-own-access.md) A broker has its own access to its devices
- [613](0613-the-noc-reads-through-a-broker-if-both-agree.md) The NOC reads through a broker when both agree
- [614](0614-a-circuit-says-how-it-is-now.md) A circuit says how it is now

## v0.33.0

- [579](0579-a-plugin-is-a-document-one-customer-keeps.md) A plugin is a document one customer keeps
- [580](0580-what-a-plugin-is-told-waits-in-an-outbox.md) What a plugin is told waits in an outbox, in the database
- [581](0581-a-plugin-does-nothing-until-an-admin-of-its-customer-trusts-it.md) A plugin does nothing until an admin of its customer trusts exactly what it says
- [582](0582-what-people-write-in-the-group-goes-into-the-case.md) What people write in the group goes into the case
- [583](0583-what-netcorenoc-does-not-speak-is-an-mcp-server-of-the-customer-s-own.md) What NetCoreNOC does not speak is an MCP server of the customer's own
- [584](0584-a-case-and-its-ticket-are-one-row-read-again.md) A case and its ticket are one row, read again
- [585](0585-a-plugin-signs-in-for-its-token.md) A plugin signs in for its token
- [586](0586-a-case-is-its-equipments-customers.md) A case is the customer's whose equipment is in it
- [587](0587-a-service-level-is-worked-out-from-outages.md) A service level is worked out from outages, and is optional

## v0.32.0

- [570](0570-people-sign-in-through-one-openid-connect-provider.md) People sign in through one OpenID Connect provider
- [571](0571-groups-at-the-provider-give-the-role-and-the-reach.md) Groups at the provider give the role and the reach
- [572](0572-the-provider-provisions-people-over-scim.md) The provider provisions people and groups over SCIM 2.0
- [573](0573-an-account-of-the-providers-confirms-there.md) An account of the provider's confirms at the provider
- [574](0574-the-super-admin-keeps-a-password-for-emergencies.md) The super admin keeps a password, for emergencies
- [575](0575-what-a-session-needs-is-set-on-it.md) What a database session needs is set on it, not asked for as it opens
- [576](0576-the-migration-makes-the-runtime-role.md) On a managed database, the migration makes the role the appliance runs as
- [577](0577-an-appliance-that-knew-the-database-s-address-keeps-it.md) An appliance that knew the database's address keeps it when the DNS stops answering
- [578](0578-what-a-batch-can-write-once-it-writes-once.md) What a batch can write once, it writes once: a distant database is paid by the trip

## v0.31.0

- [447](0447-every-trap-is-classified-within-the-deadline-of-its-own.md) Every trap is classified within the deadline of its own arrival, or counted
- [448](0448-the-batch-path-pays-per-situation-once-per-batch-and-per.md) The batch path pays per situation once per batch, and per pair only what it must
- [449](0449-traps-are-received-and-decoded-in-a-process-of-their-own.md) Traps are received and decoded in a process of their own
- [450](0450-every-accepted-trap-is-spooled-raw-to-disk-before.md) Every accepted trap is spooled raw to disk before it is decoded or classified
- [451](0451-the-classification-kpi-is-a-target-and-a-limit-an-admin-sets.md) The classification KPI is a target and a limit an admin sets; it measures, never discards
- [452](0452-postgresql-is-the-system-of-record-sqlite-is-an-import.md) PostgreSQL is the system of record; SQLite is an import source
- [453](0453-a-breach-of-the-database-hands-over-no-secret-no-password.md) A breach of the database hands over no secret, no password and no way to rewrite history
- [454](0454-phase-2-begins-the-console-has-two-planes-the-broker.md) Phase 2 begins: the console has two planes, the Broker and the NOC
- [455](0455-device-credentials-are-sealed-twice-under-two-keys-and-two.md) Device credentials are sealed twice, under two keys and two ciphers, and bound to where they work
- [456](0456-only-custodians-hold-the-vault-only-people-step-up.md) Only custodians hold the vault, only people step up, and the second factor is a stated placeholder
- [457](0457-a-credentials-status-light-is-its-endpoints-checked-without.md) A credential's status light is its endpoint's, checked without opening the seal
- [458](0458-agents-get-a-signed-short-bound-lease-never-a-secret.md) Agents get a signed, short, bound lease — never a secret
- [459](0459-a-situation-the-broker-opens-is-a-case-the-noc-works.md) A situation the broker opens is a case the NOC works, in the same transaction
- [460](0460-the-noc-is-measured-by-two-clocks-per-queue-cycle-and-a-miss.md) The NOC is measured by two clocks per queue cycle, and a miss reports its overrun
- [461](0461-a-case-feed-post-says-who-may-read-it-a-persons-post-sends.md) A case feed post says who may read it; a person's post sends a pending case back
- [462](0462-the-executor-acts-on-a-device-for-an-agent-read-only.md) The executor acts on a device for an agent, read only, with the host key pinned
- [463](0463-playbooks-troubleshooting-trees-agents-write-run-before.md) Playbooks: troubleshooting trees agents write, run before the NOC is called
- [464](0464-a-cases-priority-and-its-clocks-follow-what-the-broker-shows.md) A case's priority and its clocks follow what the Broker shows
- [465](0465-the-nocs-agents-an-organization-of-ai-agents-each.md) The NOC's agents: an organization of AI agents, each with its own key
- [466](0466-the-mcp-server-every-tool-is-a-route-called-with-the-callers.md) The MCP server: every tool is a route, called with the caller's own key
- [467](0467-routing-and-the-climb-and-how-an-agent-is-woken.md) Routing and the climb, and how an agent is woken
- [468](0468-the-noc-plane-redrawn-paperclips-organization-salesforces.md) The NOC plane, redrawn: Paperclip's organization, Salesforce's case record
- [469](0469-the-owners-test-round-two-devices-to-log-in-to-and-what.md) The owner's test round: two devices to log in to, and what it found
- [470](0470-the-noc-at-a-glance-its-leads-and-a-customer-update-everyone.md) The NOC at a glance, its leads, and a customer update everyone working keeps
- [471](0471-ai-providers-keys-in-the-vault-and-agents-on-any-openai.md) AI providers' keys in the vault, and agents on any OpenAI-compatible API
- [472](0472-what-an-agent-costs-published-prices-an-owners-prices.md) What an agent costs: published prices, an owner's prices, budgets that stop it
- [473](0473-each-customers-book-instructions-memory-workbook-documents.md) Each customer's book: instructions, memory, workbook, documents and circuits
- [474](0474-a-case-hears-its-alarms-and-may-wait-while-the-noc-watches.md) A case hears its alarms, and may wait while the NOC watches
- [475](0475-the-bundled-pack-pairs-a-vendors-fault-with-its-recovery.md) The bundled pack pairs a vendor's fault with its recovery
- [476](0476-the-operators-review-round-what-the-console-said-too-little.md) The operators' review round: what the console said too little of
- [477](0477-a-local-ollama-without-a-key-ending-a-customer-moving.md) A local Ollama without a key; ending a customer; moving an agent by dragging it
- [478](0478-agents-that-work-a-case-with-nothing-typed-wake-wait-tell.md) Agents that work a case with nothing typed: wake, wait, tell the customer
- [479](0479-the-consoles-identity-after-paperclip-neutral-surfaces-inter.md) The console's identity, after Paperclip: neutral surfaces, Inter, one control family, a new mark
- [480](0480-start-working-this-opens-the-case-on-an-open-situation-only.md) Start working this opens the case, on an open situation only; the password meter and the cards after Paperclip
- [481](0481-each-customers-equipment-access-and-its-email-secure-telnet.md) Each customer's equipment access and its email; secure Telnet; AI providers under Agents
- [482](0482-two-factor-sign-in-for-every-person-an-authenticator-code.md) Two-factor sign-in for every person: an authenticator code after the password
- [483](0483-the-overview-before-the-first-trap-three-pictures-instead.md) The Overview before the first trap: three pictures instead of a paragraph
- [484](0484-learning-labelling-and-corpus-as-one-screen-around-a-uml.md) Learning: Labelling and Corpus as one screen, around a UML diagram
- [485](0485-judge-promotion-in-five-tabs-the-roc-charts-reference-line.md) Judge & promotion in five tabs; the ROC chart's reference line
- [486](0486-the-audit-log-found-by-period-person-section-and-outcome.md) The audit log, found by period, person, section and outcome
- [487](0487-a-local-ollama-that-works-its-own-api-with-a-context-window.md) A local Ollama that works: its own API with a context window, found and tried
- [488](0488-starting-a-site-search-holds-the-event-loop-for-nothing.md) Starting a site search holds the event loop for nothing
- [489](0489-only-a-confirmed-grouping-is-open-merging-asks-new-or-open.md) Only a confirmed grouping is open; merging asks New or Open and offers the likely ones
- [490](0490-fewer-words-aligned-cards-the-overviews-an-element-a-person.md) Fewer words, aligned cards: the Overviews, an element, a person, an agent
- [491](0491-each-status-offers-its-own-gestures-a-pending-proposal.md) Each status offers its own gestures; a pending proposal is answered, never promoted
- [492](0492-routines-a-customers-and-a-tiers-run-by-an-agent-in-one-call.md) Routines: a customer's and a tier's, run by an agent in one call
- [493](0493-an-import-that-shows-the-file-it-wants-settings-and-lists.md) An import that shows the file it wants; Settings and lists at the page's width
- [494](0494-brokers-one-appliance-many-networks-and-how-a-trap-reaches.md) Brokers: one appliance, many networks, and how a trap reaches its own
- [495](0495-one-lane-per-broker-its-correlation-its-learning-its-decider.md) One lane per broker: its correlation, its learning, its decider, its judge
- [496](0496-a-brokers-screens-read-that-network-alone-a-person-may-be.md) A broker's screens read that network alone; a person may be limited to brokers
- [497](0497-the-console-a-brokers-section-each-networks-screens-inside.md) The console: a Brokers section, each network's screens inside it
- [498](0498-what-the-broker-soak-found.md) What the broker soak found
- [499](0499-a-person-may-be-limited-to-customers-their-brokers-and-their.md) A person may be limited to customers: their brokers and their side of the NOC
- [500](0500-a-cases-email-is-written-and-answered-on-its-feed.md) A case's email is written and answered on its feed
- [501](0501-routines-on-each-customers-page-and-every-version-a-routine.md) Routines on each customer's page, and every version a routine had
- [502](0502-the-nocs-overview-is-its-set-up-pictures-until-the-first.md) The NOC's Overview is its set-up pictures until the first case
- [503](0503-maintenance-opens-on-a-board-of-every-brokers-planned-work.md) Maintenance opens on a board of every broker's planned work
- [504](0504-the-consoles-files-by-plane-the-stylesheet-in-parts.md) The console's files by plane: the stylesheet in parts, the screens in folders
- [505](0505-what-a-gemini-agent-found-in-the-lab-busy-providers-keys.md) What a Gemini agent found in the lab: busy providers, keys, the live list
- [506](0506-a-resolved-situation-is-history-a-card-shows-what.md) A resolved situation is history; a card shows what the operator just changed
- [507](0507-the-default-customer-every-broker-points-to-exactly-one-noc.md) The Default customer: every broker points to exactly one NOC customer
- [508](0508-a-person-reaches-brokers-and-noc-customers-separately-one.md) A person reaches brokers and NOC customers separately; one super admin reaches everything
- [509](0509-an-agents-markdown-is-drawn-the-agents-page-forecasts.md) An agent's Markdown is drawn; the agent's page forecasts its month
- [510](0510-email-set-up-in-steps-outlook-com-signs-in-with-microsoft.md) Email set up in steps; Outlook.com signs in with Microsoft
- [511](0511-a-broker-is-removed-after-a-step-up-and-kept-as-removed.md) A broker is removed after a step-up, and kept as removed
- [512](0512-the-proxy-its-own-folder-one-file-to-install-a-test-of-every.md) The proxy: its own folder, one file to install, a test of every step
- [513](0513-the-people-list-is-a-table.md) The people list is a table
- [514](0514-autonomy-is-each-brokers-own.md) Autonomy is each broker's own
- [515](0515-an-ai-agent-serves-its-customers-and-reads-what-a-person.md) An AI agent serves its customers, and reads what a person released
- [516](0516-quarantine-is-a-triage-system-is-in-sections.md) Quarantine is a triage; System is in sections
- [517](0517-a-case-names-its-customer-a-credential-reads-as-a-record.md) A case names its customer; a credential reads as a record page
- [518](0518-mentions-in-a-cases-feed-wake-an-agent-and-ring-a-persons.md) Mentions in a case's feed wake an agent and ring a person's bell
- [519](0519-an-agent-that-advises-the-supervisor-helps-tier-1-and-never.md) An agent that advises: the supervisor helps Tier 1 and never does its work
- [520](0520-a-busy-provider-is-waited-for-a-run-it-cut-short-is-resumed.md) A busy provider is waited for; a run it cut short is resumed
- [521](0521-the-customer-is-told-as-the-customer-a-carrier-is-named.md) The customer is told as the customer; a carrier is named as the carrier
- [522](0522-a-person-limited-to-some-customers-is-told-about-their.md) A person limited to some customers is told about their networks alone
- [523](0523-the-tiers-are-filters-the-lowest-takes-a-case-first.md) The tiers are filters: the lowest takes a case first, a critical one starts at Tier 2
- [524](0524-a-closed-case-is-frozen-a-concluded-case-owes-no-next-update.md) A closed case is frozen; a concluded case owes no next update
- [525](0525-what-belongs-to-one-network-is-that-brokers-settings-keeps.md) What belongs to one network is that broker's: Settings keeps the appliance's alone
- [526](0526-settings-system-reads-as-paperclips-settings-cards-of-rows.md) Settings → System reads as Paperclip's settings: cards of rows, one save bar
- [527](0527-the-proxy-is-installed-by-hash-reached-by-address.md) The proxy is installed by hash, reached by address and explained in one line
- [528](0528-found-by-people-using-it-the-rate-limit-is-each-callers.md) Found by people using it: the rate limit is each caller's; an unsaved section is not left unnoticed
- [529](0529-a-recording-runs-on-the-streams-clock-a-stalled-process-does.md) A recording runs on the stream's clock: a stalled process does not swap its probe
- [530](0530-the-suite-runs-as-the-appliances-own-role-a-revoked.md) The suite runs as the appliance's own role: a revoked privilege can no longer hide
- [531](0531-found-in-the-deployed-shape-qa-a-failure-said-nothing-a-wake.md) Found in the deployed-shape QA: a failure said nothing, a wake crossed customers, a host became one element
- [532](0532-postgresql-18-and-python-3-14-the-database-image-without.md) PostgreSQL 18 and Python 3.14; the database image without `gosu`; a critical finding fails CI
- [533](0533-the-owners-second-round-agents-woken-at-their-tier-routines.md) The owner's second round: agents woken at their tier, routines as tools in a tree, a person's profile
- [534](0534-a-review-round-cis-time-a-gemini-agent-that-could-not-write.md) A review round: CI's time, a Gemini agent that could not write a routine, the database and the routes
- [535](0535-the-schema-asks-for-an-identity-the-server-names-nothing.md) The schema asks for an identity, the server names nothing, and the catalog describes itself
- [536](0536-api-is-split-into-its-domains-and-tests-api-mirrors-them.md) `api/` is split into its domains, and `tests/api/` mirrors them
- [537](0537-an-agents-run-spends-its-tokens-on-the-case.md) An agent's run spends its tokens on the case, not on its prompt
- [538](0538-the-consoles-javascript-and-css-travel-gzipped-its-modules.md) The console's JavaScript and CSS travel gzipped, its modules are preloaded, and no API answer is compressed
- [539](0539-a-routines-draft-is-kept-on-the-server-a-check-sends-what.md) A routine's draft is kept on the server: a check sends what changes, a write names the draft
- [540](0540-availability-watched-from-outside-backed-up-to-a-moment.md) Availability: watched from outside, backed up to a moment, and a database pair the appliance follows
- [541](0541-the-pruning-before-kubernetes-python-3-14-postgresql-17-one.md) The pruning before Kubernetes: Python 3.14, PostgreSQL 17+, one Compose file, no legacy
- [542](0542-kubernetes-a-leader-and-a-standby-a-chart-and-traps-taken.md) Kubernetes: a leader and a standby, a chart, and traps taken in the order they happened
- [543](0543-kubernetes-the-default-the-signal-flow-kept-whole-through.md) Kubernetes the default; the signal flow kept whole through a pod, a node or the database going
- [544](0544-key-rotation-previous-keys-read-only-admin-rekey-re-seals.md) Key rotation: previous keys read only, `admin rekey` re-seals, the audit chain checkpointed
- [545](0545-the-retention-sweep-a-batch-at-a-time-each-under-a-statement.md) The retention sweep, a batch at a time, each under a statement timeout
- [546](0546-where-a-trap-came-from-a-relays-device-the-platforms-own.md) Where a trap came from: a relay's device, the platform's own addresses, a state named in words
- [547](0547-one-command-to-install-gateway-api-on-every-path-port-80.md) One command to install; Gateway API on every path, port 80 a redirect; k3s
- [548](0548-deleting-a-person-takes-a-step-up.md) Deleting a person takes a step-up
- [549](0549-replies-read-by-uid-read-or-not-and-from-settings-emails-own.md) Replies read by UID, read or not — and from Settings → Email's own inbox
- [550](0550-a-local-ollama-why-it-does-not-answer-said-a-bridge-named.md) A local Ollama: why it does not answer, said; a bridge named for the firewall
- [551](0551-the-admins-own-recovery-address-asked-at-the-first-sign.md) The admin's own recovery address, asked at the first sign-in
- [552](0552-the-installer-checks-the-host-first-becomes-root-once.md) The installer checks the host first, becomes root once, and speaks each distribution
- [553](0553-one-k3s-node-installs-at-the-first-try-and-a-failed-attempt.md) One k3s node installs at the first try, and a failed attempt is picked up by the next
- [554](0554-the-installer-says-what-it-does-why-it-stopped-and-what.md) The installer says what it does, why it stopped, and what comes next; it sizes the host for two years
- [555](0555-two-kubernetes-nodes-ride-out-the-loss-of-the-worker.md) Two Kubernetes nodes ride out the loss of the worker; the installer shapes the release to the cluster it finds
- [556](0556-settings-availability-draws-where-it-runs-and-each-check.md) Settings → Availability draws where it runs, and each check carries the button that fixes it
- [557](0557-three-k3s-servers-from-one-command-each-the-clusters-first.md) Three k3s servers from one command each; the cluster's first server says what to run on the others
- [558](0558-on-kubernetes-the-site-search-runs-as-a-job-in-a-pod.md) On Kubernetes the site search runs as a Job, in a pod of its own
- [559](0559-every-layer-in-folders-by-subject-every-screen-in-a-folder.md) Every layer in folders by subject, every screen in a folder of its own
- [560](0560-one-set-of-versions-tested-and-shipped-uv-lock-and-the-trap.md) One set of versions, tested and shipped: `uv.lock`, and the trap decoder declared
- [561](0561-signing-in-is-one-card-that-never-scrolls-asking-one-thing.md) Signing in is one card that never scrolls, asking one thing at a time
- [562](0562-the-proxy-is-one-command-with-its-token-in-it-and-one-script.md) The proxy is one command with its token in it, and one script of its own
- [563](0563-a-stop-loses-no-trap-and-a-lone-replica-stops-at-once.md) A stop loses no trap, and a lone replica stops at once
- [564](0564-a-screen-asks-only-what-it-cannot-guess.md) A screen asks only what it cannot guess
- [565](0565-the-readme-shows-the-product-working-for-five-minutes.md) The README shows the product working, for five minutes, on the page itself
- [566](0566-one-file-per-decision-and-one-changelog-file-per-release.md) One file per decision, and one changelog file per minor version
- [567](0567-an-agents-lease-is-a-short-name.md) An agent's lease is a short name, not a signed token
- [568](0568-a-cases-owner-follows-its-agent-and-a-typed-name-is-a-mention.md) A case's owner follows its agent, and a name typed by hand is a mention
- [569](0569-a-release-publishes-signed-images-and-installs-them-by-digest.md) A release publishes signed images and a chart, and the installer pulls them by digest

## v0.30.0

- [443](0443-the-admin-role-is-never-narrowed-an-admin-token-still.md) The admin role is never narrowed; an admin token still is
- [444](0444-settings-snmp-versions-communities-and-snmpv3-users-live.md) Settings → SNMP: versions, communities and SNMPv3 users, live
- [445](0445-recovery-by-email-through-an-smtp-server-an-admin-configures.md) Recovery by email, through an SMTP server an admin configures
- [446](0446-a-sign-in-screen-over-the-network-one-bar-height-and-an-api.md) A sign-in screen over the network, one bar height, and an API reference

## v0.29.0

- [436](0436-a-move-of-several-alarms-is-one-gesture-moving-every-member.md) A move of several alarms is one gesture; moving every member is a merge
- [437](0437-the-overview-reads-steadily-fixed-buckets-the-peak-per.md) The Overview reads steadily: fixed buckets, the peak per bucket, the work beside the host
- [438](0438-xgboost-and-k-nearest-neighbours-join-the-league-written.md) XGBoost and k-nearest neighbours join the league, written here
- [439](0439-the-training-data-has-bad-days-and-the-judge-a-sixth-suite.md) The training data has bad days, and the judge a sixth suite
- [440](0440-a-window-over-six-hours-can-be-confirmed-as-it-is-created.md) A window over six hours can be confirmed as it is created; a refused confirm says why
- [441](0441-the-judge-screen-in-three-questions-and-a-brief-judge.md) The Judge screen in three questions, and a brief judge for the Overview
- [442](0442-alarms-of-one-incident-minutes-apart-recall-by-name-time.md) Alarms of one incident minutes apart: recall by name, time-spread data, `cross_ref` kept

## v0.28.0

- [431](0431-a-repeated-raise-is-a-new-occurrence-when-its-situation.md) A repeated raise is a new occurrence when its situation is gone or it went silent
- [432](0432-x-733-cleared-is-a-clear-and-a-severity-word-is-never.md) X.733 `cleared` is a clear, and a severity word is never an instance
- [433](0433-notifications-with-no-clear-end-on-silence-an-intermittent.md) Notifications with no clear end on silence; an intermittent fault is held
- [434](0434-the-perimeter-bounds-what-an-unauthenticated-client-can-make.md) The perimeter bounds what an unauthenticated client can make it hold
- [435](0435-the-host-recovers-an-account-and-takes-a-backup-the-server.md) The host recovers an account and takes a backup; the server refuses arguments

## v0.27.0

- [423](0423-two-loops-a-fast-one-that-groups-a-slow-one-that-judges.md) Two loops: a fast one that groups, a slow one that judges
- [424](0424-the-league-five-model-families-over-one-feature-vector-all.md) The league: five model families over one feature vector, all data
- [425](0425-the-judge-decides-from-day-0-the-labelling-floors.md) The judge decides from day 0; the labelling floors and the formula are retired
- [426](0426-the-training-data-covers-the-corpuss-storms-the-bar-becomes.md) The training data covers the corpus's storms; the bar becomes a scorecard
- [427](0427-the-judge-screen-ten-charts-per-model-and-every-model-on-one.md) The Judge screen: ten charts per model, and every model on one axis
- [428](0428-pending-a-model-never-grows-a-situation-an-operator.md) Pending: a model never grows a situation an operator confirmed
- [429](0429-the-corpus-suite-weighs-every-scenario-the-same-the-leagues.md) The corpus suite weighs every scenario the same; the league's first training
- [430](0430-a-models-link-is-explained-on-the-wire-names-once.md) A model's link is explained on the wire: names once, contributions per link

## v0.26.0

- [405](0405-what-decides-links-a-shipped-model-by-default-the-additive.md) What decides links: a shipped model by default; the additive formula is opt-in
- [406](0406-a-closed-situation-teaches-nothing-a-learning-epoch.md) A closed situation teaches nothing; a learning epoch is an hour of stream time
- [407](0407-the-model-family-a-boosted-generalised-additive-model.md) The model family: a boosted generalised additive model, in pure Python
- [408](0408-the-generated-training-set-families-held-out-families-what.md) The generated training set: families, held-out families, what it cannot produce
- [409](0409-features-are-ablated-grouping-is-chosen-on-operator-effort.md) Features are ablated; grouping is chosen on operator effort; the bar is fixed before the test
- [410](0410-a-cleared-situation-is-held-open-for-a-bounce.md) A cleared situation is held open for a bounce
- [411](0411-site-adaptation-is-a-paired-comparison-its-floors-replace.md) Site adaptation is a paired comparison; its floors replace `operators ≥ 3`
- [412](0412-autonomy-four-grades-attributed-explained-self-suspending.md) Autonomy: four grades, attributed, explained, self-suspending, with a kill switch
- [413](0413-hyperparameter-search-in-the-product-without-a-library.md) Hyperparameter search in the product, without a library
- [414](0414-settings-absorbs-the-link-scorer-judge-promotion-is-chart.md) Settings absorbs the Link scorer; Judge & promotion is chart-first
- [415](0415-superseding-do-not-replace-the-formula-with-ml.md) Superseding "do not replace the formula with ML"
- [416](0416-superseding-synthetic-truth-never-enters-the-promotion-path.md) Superseding "synthetic truth never enters the promotion path"
- [417](0417-superseding-insufficient-evidence-is-terminal-within.md) Superseding "`INSUFFICIENT_EVIDENCE` is terminal within a release"
- [418](0418-candidate-recall-episode-memory-and-grouping.md) Candidate recall, episode memory and grouping
- [419](0419-the-artifact-is-data-versioned-hashed-reproducible.md) The artifact is data, versioned, hashed, reproducible and bounded
- [420](0420-the-first-test-reading-missed-the-bar-grouping-is-now-chosen.md) The first test reading missed the bar; grouping is now chosen under the bar; the test streams were redrawn
- [421](0421-the-second-reading-missed-on-the-one-regime-validation.md) The second reading missed on the one regime validation lacked; validation now covers every regime the bar checks; the third reading is the last
- [422](0422-v0-26-0-ships-no-model.md) v0.26.0 ships no model

## v0.25.0

- [401](0401-a-person-has-a-display-name-and-a-new-account-chooses.md) A person has a display name, and a new account chooses its own password
- [402](0402-profile-photos-re-encoded-in-the-browser-re-checked.md) Profile photos: re-encoded in the browser, re-checked on the server, cached by digest
- [403](0403-people-access-users-service-tokens-and-governance-on-one.md) People & access: Users, Service tokens and Governance on one screen
- [404](0404-service-tokens-say-what-they.md) Service tokens say what they are for

## v0.24.0

- [397](0397-a-maintenance-window-discards-what-it-covers-reporting-what.md) A maintenance window discards what it covers; reporting what outlived it is opt-in
- [398](0398-the-overviews-charts-tightened.md) The Overview's charts, tightened
- [399](0399-the-network-graph-pans-freely.md) The network graph pans freely
- [400](0400-a-built-in-trap-pack-the-vendors-names-and-a-default.md) A built-in trap pack: the vendors' names, and a default severity

## v0.23.0

- [391](0391-severity-is-a-level-not-a-shape-and-the-consoles-files.md) Severity is a level, not a shape; and the console's files are revalidated
- [392](0392-the-timeline-narrows-by-organization-element-trap.md) The Timeline narrows by organization, element, trap and situation, in SQL
- [393](0393-what-is-happening-counts-active-alarms-over-time-a-top-10.md) "What is happening" counts ACTIVE alarms over time; a Top 10 ranks the assets
- [394](0394-the-network-graph-zooms-pans-and-finds-the-element-panel.md) The network graph zooms, pans and finds; the element panel is a panel
- [395](0395-entities-is-an-inventory.md) Entities is an inventory
- [396](0396-a-situations-sequence-of-events-for-the-rfo.md) A situation's sequence of events, for the RFO

## v0.22.0

- [380](0380-host-readings-are-persisted-and-the-overviews-range-reaches.md) Host readings are persisted, and the Overview's range reaches SQL
- [381](0381-the-timeline-is-bounded-by-its-window-never-by-a-row-count.md) The Timeline is bounded by its window, never by a row count
- [382](0382-the-situation-lifecycle-is-a-table-and-only-attention.md) The situation lifecycle is a table, and only attention promotes
- [383](0383-the-graph-is-hand-written-and-deterministic-and-d3-leaves.md) The graph is hand-written and deterministic, and d3 leaves the tree
- [384](0384-oid-matching-is-on-arc-boundaries-in-one-place.md) OID matching is on arc boundaries, in one place
- [385](0385-the-trap-catalogue-rules-on-an-oid-or-a-branch-resolved.md) The Trap catalogue: rules on an OID or a branch, resolved at read time
- [386](0386-severity-is-a-shape-a-colour-and-a-word-on-the-x-733-scale.md) Severity is a shape, a colour and a word, on the X.733 scale
- [387](0387-dismissing-a-warning-is-a-per-user-snooze-and-security.md) Dismissing a warning is a per-user snooze, and security posture is never silently invisible
- [388](0388-the-outlived-a-maintenance-window-marker-stays-scoped.md) The "outlived a maintenance window" marker stays, scoped, and can be acknowledged
- [389](0389-a-running-maintenance-window-can-be-ended-extended.md) A running maintenance window can be ended, extended and shortened, never rewritten
- [390](0390-the-regional-heat-map-is-a-schematic-site-map.md) The regional heat map is a schematic site map, and it is its own release

## v0.21.1

- [376](0376-the-scope-filter-for-the-window-list-moves-into-the-query.md) The scope filter for the window list moves into the query, and the total is built from the same clause
- [377](0377-the-idempotency-replay-answers-with-the-public-half.md) The idempotency replay answers with the public half, not a 404 and not a refusal
- [378](0378-a-scope-denial-names-the-action-the-caller-attempted.md) A scope denial names the action the caller attempted
- [379](0379-the-overview-gets-a-planned-work-card-and-it-is-built-so.md) The Overview gets a planned-work card, and it is built so that it cannot take the dashboard down

## v0.21.0

- [362](0362-a-window-stores-both-instants-and-its-iana-zone-a-city-label.md) A window stores both instants and its IANA zone; a city label is never stored
- [363](0363-tzdata-is-an-operating-system-package-not-a-python-runtime.md) `tzdata` is an operating-system package, not a Python runtime dependency
- [364](0364-d5-ships-in-the-same-release-as-d4-because-a-severity-rule.md) D5 ships in the same release as D4, because a severity rule cannot precede a severity
- [365](0365-severity-is-read-from-the-standard-column-first-learned.md) Severity is read from the standard column first, learned second, and unplaced is a value
- [366](0366-an-organization-is-attribution-and-the-schema-says.md) An organization is attribution, and the schema says it is not isolation
- [367](0367-organization-and-scope-stay-two-mechanisms-and-f35-is-why.md) Organization and scope stay two mechanisms, and F35 is why
- [368](0368-rules-of-different-kinds-are-anded-rules-of-the-same-kind.md) Rules of different kinds are ANDed; rules of the same kind are ORed
- [369](0369-an-oid-rule-matches-on-arc-boundaries-and-says-where.md) An OID rule matches on arc boundaries and says where it looks
- [370](0370-who-confirms-a-long-window-and-why-mw-confirm-is-its-own.md) Who confirms a long window, and why `mw.confirm` is its own capability
- [371](0371-the-ledger-and-the-poll-compose-and-the-ledger-is-the-load.md) The ledger and the poll compose, and the ledger is the load-bearing half
- [372](0372-a-trap-collected-under-a-window-forms-situations-and-teaches.md) A trap collected under a window forms situations and teaches nothing
- [373](0373-d3-slips-to-v0-21-1-rather-than-shipping-below-ii-6s-bar.md) D3 slips to v0.21.1 rather than shipping below II.6's bar
- [374](0374-models-py-splits-mechanically-and-re-exports-by-identity.md) `models.py` splits mechanically and re-exports by identity
- [375](0375-the-release-table-is-brought-current-and-maintenance-windows.md) The release table is brought current, and maintenance windows move from v0.16.8 to v0.21.0

## v0.20.0

- [357](0357-the-value-is-the-control-a-declaration-opens-by-clicking.md) The value is the control: a declaration opens by clicking the thing it declares
- [358](0358-restructure-asks-for-a-selection-then-a-destination.md) Restructure asks for a selection, then a destination — and the typed id is gone
- [359](0359-split-wrong-grouping-is-renamed-and-not-removed.md) `Split (wrong grouping)` is renamed and not removed
- [360](0360-the-grouping-section-is-one-disclosure-and-its-closed-state.md) The grouping section is one disclosure, and its closed state is the verdict
- [361](0361-three-preferences-three-cookies-and-no-first-carve-out.md) Three preferences, three cookies, and no first carve-out

## v0.19.0

- [353](0353-class-affinity-may-not-link-two-elements-the-appliance-knows.md) Class affinity may not link two elements the appliance knows nothing about
- [354](0354-the-console-may-register-a-fit-this-appliance-made-it-still.md) The console may register a fit this appliance made; it still may not assert a model
- [355](0355-the-loss-curve-is-recorded-so-the-screen-that-said-it-could.md) The loss curve is recorded, so the screen that said it could not be drawn goes
- [356](0356-the-evidence-bars-are-counted-live-behind-a-marker-not-read.md) The evidence bars are counted live, behind a marker, not read off the last training run

## v0.18.0

- [349](0349-a-class-holds-one-raise-clear-role-for-good.md) A class holds one raise/clear role for good
- [350](0350-learned-cross-element-affinity-is-withheld-across-enterprise.md) Learned cross-element affinity is withheld across enterprise subtrees
- [351](0351-the-champion-is-measured-and-the-measurement-is-not-evidence.md) The champion is measured, and the measurement is not evidence
- [352](0352-the-trap-paths-bytes-are-unpinned-its-behaviour-is-asserted.md) The trap path's bytes are unpinned; its behaviour is asserted instead

## v0.17.1

- [337](0337-the-standard-read-is-value-driven-because-the-oid-registries.md) The standard read is value-driven, because the OID registries are unreachable
- [338](0338-precedence-declared-standard-learned-vendor.md) Precedence: declared > standard > learned > vendor
- [339](0339-the-vendor-table-is-refused-for-this-release-with-the-reason.md) The vendor table is refused for this release, with the reason
- [340](0340-the-standard-read-resolves-at-read-time-not-at-ingest.md) The standard read resolves at READ time, not at ingest
- [341](0341-provenance-is-a-first-class-field-and-vendor-scaled.md) Provenance is a first-class field, and `vendor_scaled` is not reused
- [342](0342-f123-is-recorded-and-not-fixed-here.md) F123 is recorded and NOT fixed here
- [343](0343-renaming-an-alarm-class-is-refused-and-named-as-its-own.md) Renaming an alarm class is refused, and named as its own feature
- [344](0344-every-bundled-table-cites-its-source-and-a-derived-guard.md) Every bundled table cites its source, and a derived guard enforces it
- [345](0345-the-lab-raises-one-alarm-that-carries-no-severity-at-all.md) The lab raises one alarm that carries no severity at all
- [346](0346-the-alarm-mib-column-number-is-used-and-not-named.md) The ALARM-MIB column number is used and not named
- [347](0347-no-vendor-mib-file-proved-by-what-files-contain.md) No vendor MIB file, proved by what files contain and not by what they are called
- [348](0348-the-console-names-the-source-of-every-placed-severity.md) The console names the source of every placed severity, derived from the payload

## v0.17.0

- [320](0320-the-package-tree-does-not-move-and-the-measurement.md) The package tree does not move, and the measurement is the argument
- [321](0321-the-81-test-files-keep-one-flat-directory-and-the-marker.md) The 81 test files keep one flat directory, and the marker stays at one
- [322](0322-eval-splits-by-what-a-thing-is-for-and-tools-states-who-runs.md) `eval/` splits by *what a thing is for*, and `tools/` states who runs it
- [323](0323-docs-gains-a-readers-first-page-and-keeps-the-process-record.md) `docs/` gains a reader's first page and keeps the process record where it is
- [324](0324-a-baseline-that-cannot-be-re-cut-is-a-baseline-that-forbids.md) A baseline that cannot be re-cut is a baseline that forbids a corpus
- [325](0325-what-the-corpus-is-a-baseline-of-and-what-the-behaviour.md) What the corpus is a baseline of, and what the behaviour record cannot see
- [326](0326-submodules-is-derived-because-the-rule-was-right.md) `SUBMODULES` is derived, because the rule was right and the list was 66 % of the tree
- [327](0327-the-corpus-is-pinned-by-digest-because-the-eval-hash.md) The corpus is pinned by digest, because the eval hash is not sensitive to it
- [328](0328-superseding-322-the-eval-move-is-withdrawn-because.md) Superseding #322 — the `eval/` move is withdrawn, because it removes no cost
- [329](0329-the-testbed-scenario-format-extends-the-corpus-shape.md) The testbed scenario format extends the corpus shape and cannot carry truth
- [330](0330-the-labs-live-state-is-a-file-and-it-carries-a-sequence.md) The lab's live state is a file, and it carries a sequence number
- [331](0331-one-container-per-ne-measured-against-the-alternative.md) One container per NE, measured against the alternative
- [332](0332-the-evidence-boundary-the-lab-cannot-cross-and-where.md) The evidence boundary the lab cannot cross, and where it is enforced
- [333](0333-the-lab-runs-without-docker-too-and-that-is-the-path-v0-17-0.md) The lab runs without Docker too, and that is the path v0.17.0 could execute
- [334](0334-what-the-lab-demonstrates-that-no-gate-could-the-appliance.md) What the lab demonstrates that no gate could: the appliance learning a vendor's clears
- [335](0335-what-ci-must-run-and-the-four-things-it-never-did.md) What CI must run, and the four things it never did
- [336](0336-renumbering-the-v0-17-block-because-the-table-disagreed.md) Renumbering the v0.17 block, because the table disagreed with the release again

## v0.16.7

- [312](0312-severity-is-five-bands-and-two-kinds-of-not-knowing.md) Severity is five bands and two kinds of not-knowing, and the unplaced band is the headline
- [313](0313-severity-over-time-cannot-be-drawn-and-what-a-later-release.md) Severity over time cannot be drawn, and what a later release needs is named
- [314](0314-why-no-shipped-scenario-can-produce-a-severity-nothing.md) Why no shipped scenario can produce a severity: nothing clears
- [315](0315-a-declaration-does-not-fill-alarm-severity-and-the-census.md) A declaration does not fill `alarm.severity`, and the census resolves it at read time
- [316](0316-the-census-is-one-more-query-on-api-stats-not-a-new-route.md) The census is one more query on `/api/stats`, not a new route
- [317](0317-hand-written-svg-again-and-the-overview-links-to-the-force.md) Hand-written SVG again, and the Overview links to the force graph rather than embedding it
- [318](0318-the-overviews-reading-order-with-severity-first-and-two.md) The Overview's reading order, with severity first and two prose blocks gone
- [319](0319-what-v0-16-7-refuses-and-what-became-drawable.md) What v0.16.7 refuses, and what became drawable

## v0.16.6

- [304](0304-the-overviews-reading-order-and-the-prose-the-charts.md) The Overview's reading order, and the prose the charts replaced
- [305](0305-three-chart-types-reused-everywhere-and-an-interval.md) Three chart types, reused everywhere, and an interval is not one of them
- [306](0306-a-series-comes-from-the-read-the-console-already-makes.md) A series comes from the read the console already makes, at a limit the route already accepts
- [307](0307-hand-written-svg-for-every-chart-this-release-adds-d3-stays.md) Hand-written SVG for every chart this release adds; d3 stays exactly where it is
- [308](0308-evidence-records-the-gap-and-draws-what-exists.md) Evidence records the gap and draws what exists
- [309](0309-urgency-is-animated-in-css-and-motion-is-never-the-only.md) Urgency is animated in CSS, and motion is never the only encoding
- [310](0310-the-second-projection-is-a-deterministic-estate-map-because.md) The second projection is a deterministic estate map, because the force graph cannot compare two elements
- [311](0311-the-timelines-configuration-lives-in-the-url-and-the-scope.md) The timeline's configuration lives in the URL, and the scope-bearing half stays in SQL

## v0.16.5

- [300](0300-cpu-memory-and-storage-are-three-stdlib-reads.md) CPU, memory and storage are three stdlib reads, not a dependency
- [301](0301-the-bulk-clear-names-its-set-by-situation-and-stays.md) The bulk clear names its set by situation, and stays in the alarm namespace
- [302](0302-the-tick-and-the-target-are-separate-sizes.md) The tick and the target are separate sizes
- [303](0303-the-health-control-opens-on-hover-the-bell-does.md) The health control opens on hover; the bell does not

## v0.16.4

- [288](0288-the-bell-holds-the-warnings-the-banner-already-carries.md) The bell holds the warnings the banner already carries, and its link is derived
- [289](0289-the-health-control-shows-the-four-numbers-something-measures.md) The health control shows the four numbers something measures, and invents none
- [290](0290-the-sidebars-state-is-a-cookie-because-the-themes-already.md) The sidebar's state is a cookie, because the theme's already is
- [291](0291-every-gesture-stays-in-every-status-what-moves-is-prominence.md) Every gesture stays in every status; what moves is prominence, keyed on JUDGED
- [292](0292-f105-the-vendor-column-is-deleted-because-deriving-one.md) F105: the vendor column is deleted, because deriving one is a different question
- [293](0293-one-actions-cell-and-the-columns-an-operator-scans-stay.md) One actions cell, and the columns an operator scans stay columns
- [294](0294-one-timestamp-format-the-browsers-zone-and-the-offset-always.md) One timestamp format, the browser's zone, and the offset always visible
- [295](0295-the-replay-surface-is-a-make-target-and-one-documented-line.md) The replay surface is a make target and one documented line
- [296](0296-the-allowlist-warning-names-how-many-entries-not-which.md) The allowlist warning names how many entries, not which
- [297](0297-the-situations-screen-re-reads-its-route-using.md) The Situations screen re-reads its route, using the comparison that already exists
- [298](0298-two-limits-that-fail-in-opposite-ways-and-the-compose-file.md) Two limits that fail in opposite ways, and the compose file says which
- [299](0299-bug-2-is-a-family-and-the-guard-is-narrow-on-purpose.md) Bug 2 is a family, and the guard is narrow on purpose

## v0.16.3

- [280](0280-the-class-name-has-one-home-and-the-loser-is-settled.md) The class name has one home, and the loser is settled by `0008`'s own rule
- [281](0281-kind-ne-because-device-id-ne-id-is-a-coincidence.md) `kind='ne'`, because `device.id == ne.id` is a coincidence and not a contract
- [282](0282-a-vendor-is-not-a-name-so-it-does-not-enter-the-name-chain.md) A vendor is not a name, so it does not enter the name chain
- [283](0283-severity-is-declared-per-class-with-the-key-already-wide.md) Severity is declared per class, with the key already wide enough for the refinement
- [284](0284-the-declared-wins-both-are-kept-and-it-can-be-taken-back.md) The declared wins, both are kept, and it can be taken back
- [285](0285-the-disagreement-prompt-interrupts-on-two-steps-and-a-cancel.md) The disagreement prompt interrupts on two steps, and a cancel does not write
- [286](0286-a-declaration-asserts-nothing-about-a-grouping.md) A declaration asserts nothing about a grouping
- [287](0287-declared-text-is-shaped-because-a-name-an-operator-chose-can.md) Declared text is shaped, because a name an operator chose can carry an address

## v0.16.2

- [272](0272-the-release-chain-lives-in-the-table-and-five-rows-join.md) The release chain lives in the table, and five rows join it without one moving
- [273](0273-six-of-the-seven-promotions-survive-the-moves-destination.md) Six of the seven promotions survive; the move's DESTINATION is the one that goes
- [274](0274-the-idle-but-active-situation-is-derived-and-a-stored-flag.md) The idle-but-active situation is DERIVED, and a stored flag would be a cached clock
- [275](0275-the-sweep-raises-the-warning-it-already-has-a-channel.md) The sweep raises the warning it already has a channel for, and writes no audit row
- [276](0276-warning-is-low-indeterminate-is-unknown-and-medium.md) `warning` is LOW, `indeterminate` is UNKNOWN, and MEDIUM is not invented
- [277](0277-filled-pills-ordered-by-luminosity-and-the-glyphs-stop.md) Filled pills, ordered by luminosity, and the glyphs stop repeating
- [278](0278-api-routes-derived-from-the-import-graph-and-the-guard.md) `api/routes/`, derived from the import graph, and the guard that would have gone quiet
- [279](0279-a-hypothesis-profile-because-the-coverage-figure-was.md) A Hypothesis profile, because the coverage figure was a property of the search

## v0.16.1

- [261](0261-a-bags-identity-is-its-member-set-its-order-is-the-record.md) A bag's identity is its member SET; its order is the record
- [262](0262-the-bag-key-is-derived-by-the-store-and-a-test-is-what-makes.md) The bag key is derived by the store, and a test is what makes that safe
- [263](0263-a-schema-probe-at-open-not-an-operationalerror-per-write.md) A schema probe at `open()`, not an `OperationalError` per write
- [264](0264-the-promotion-path-is-derived-from-the-import-graph-bounded.md) The promotion path is derived from the import graph, bounded by one package
- [265](0265-the-situation-card-is-a-views-parts-module-the-screen.md) The situation card is a `views/parts/` module; the screen is the list
- [266](0266-the-search-is-a-parameter-on-the-route-that-already-lists.md) The search is a parameter on the route that already lists situations
- [267](0267-the-tab-does-not-follow-the-card-the-card-stays-while.md) The tab does not follow the card; the card stays while it is open
- [268](0268-the-timeline-gains-two-filters-and-no-gesture.md) The timeline gains two filters and no gesture
- [269](0269-by-user-2-becomes-by-alice-and-field-rules-decides-who.md) `by user:2` becomes `by alice`, and `FIELD_RULES` decides who is told
- [270](0270-the-graphs-analytics-were-already-on-the-wire.md) The graph's analytics were already on the wire
- [271](0271-entities-and-alarm-classes-both-survive-and-one-of-them-was.md) Entities and alarm classes both survive, and one of them was missing its verb

## v0.16.0

- [253](0253-an-unattributable-historical-closed-becomes-resolved.md) An unattributable historical `closed` becomes `resolved` / `unattributed`
- [254](0254-the-correlator-creates-new-the-first-operator-gesture-makes.md) The correlator creates `new`; the first operator gesture makes it `open`
- [255](0255-four-routes-one-per-gesture-rather-than-one-overloaded.md) Four routes, one per gesture, rather than one overloaded restructure route
- [256](0256-each-restructuring-gesture-gets-its-own-capability.md) Each restructuring gesture gets its own capability
- [259](0259-engine-py-is-byte-identical-the-close-derives-its-own-reason.md) `engine.py` is byte-identical; the close derives its own reason
- [260](0260-a-rename-is-a-label-so-it-reuses-label-write.md) A rename is a label, so it reuses `label.write`

## v0.15.5

- [252](0252-the-theme-control-is-a-toggle-and-a-card-styles-only-its-own.md) The theme control is a toggle, and a card styles only its own controls

## v0.15.4

- [251](0251-one-recursive-package-data-glob-and-a-guard-that-builds.md) One recursive package-data glob, and a guard that builds the artefact

## v0.15.3

- [233](0233-the-last-enabled-admin-is-an-invariant-of-the-store-refused.md) The last enabled admin is an invariant of the store, refused at the route
- [234](0234-bootstrap-admin-re-bootstraps-when-there-is-no-admin-rather.md) `bootstrap_admin` re-bootstraps when there is no admin, rather than when there are no users
- [235](0235-density-is-removed-with-its-mechanism-not-just-its-button.md) Density is removed with its mechanism, not just its button
- [236](0236-icons-are-generated-inline-svg-in-one-module-and-the-set.md) Icons are generated inline SVG in one module, and the set is exactly what renders
- [237](0237-three-widths-and-dense-tables-scroll-with-the-first-column.md) Three widths, and dense tables scroll with the first column frozen
- [238](0238-two-factor-and-recovery-are-declarations-with-a-release.md) Two-factor and recovery are declarations with a release named, and no mechanism
- [239](0239-views-holds-views-the-four-modules-in-it-that-are-not-views.md) `views/` holds views; the four modules in it that are not views move to `views/parts/`
- [240](0240-the-password-policy-is-served-not-restated-in-javascript.md) The password policy is served, not restated in JavaScript
- [241](0241-get-api-users-says-which-account-is-the-sole-admin.md) `GET /api/users` says which account is the sole admin; the console never works it out
- [242](0242-administration-py-who-may-administer-this-appliance-in-one.md) `administration.py` — who may administer this appliance, in one module
- [243](0243-a-1-2-type-scale-from-a-13-px-body-and-a-4-px-spacing-grid.md) A 1.2 type scale from a 13 px body, and a 4 px spacing grid
- [244](0244-the-prose-that-left-the-console-is-the-prose-that-was.md) The prose that left the console is the prose that was documentation
- [245](0245-why-these-were-grouped-answers-the-storm-question-first.md) "Why these were grouped" answers the storm question first
- [246](0246-the-timelines-y-axis-had-30-px-for-a-device-name.md) The timeline's y axis had 30 px for a device name
- [247](0247-the-situation-detail-carries-the-threshold-its-links-had.md) The situation detail carries the threshold its links had to clear
- [248](0248-dockers-enable-watch-is-answered-in-documentation.md) Docker's "Enable Watch" is answered in documentation, not with four lines of compose
- [249](0249-v0-16-0-is-the-situation-lifecycle-the-cartridge.md) v0.16.0 is the situation lifecycle; the cartridge and archetypes each slip one
- [250](0250-two-factor-is-a-roadmap-item-and-the-console-names.md) Two-factor is a roadmap item, and the console names the roadmap rather than a version

## v0.15.2

- [219](0219-the-detail-panel-is-removed-because-no-view-populates.md) The detail panel is removed, because no view populates it
- [220](0220-below-760-px-the-repair-is-the-link-row-not-the-panel.md) Below 760 px the repair is the link row, not the panel
- [221](0221-there-is-no-icon-system-in-this-release-and-the-glyph-set.md) There is no icon system in this release, and the glyph set is stated rather than replaced
- [222](0222-system-health-renders-what-api-stats-already-serves.md) System health renders what `/api/stats` already serves, and the route does not change
- [223](0223-v0-15-3-chooses-what-the-product-looks-like-this-release.md) v0.15.3 chooses what the product looks like; this release only fixes what is broken
- [224](0224-an-operation-test-boots-a-real-appliance-and-it-lives.md) An operation test boots a real appliance, and it lives in `tests/`
- [225](0225-a-failed-startup-exits-the-store-is-closed-on-every-path.md) A failed startup exits; the store is closed on every path
- [226](0226-an-unreadable-environment-variable-names-itself.md) An unreadable environment variable names itself
- [227](0227-a-denied-trap-reaches-the-operator-as-a-counter.md) A denied trap reaches the operator as a counter and a warning, never as a log line
- [228](0228-d3-loads-when-the-graph-does.md) d3 loads when the graph does
- [229](0229-f65-gets-a-reading-rule-not-a-guard.md) F65 gets a reading rule, not a guard
- [230](0230-flake-nix-joins-the-version-check.md) `flake.nix` joins the version check
- [231](0231-what-counts-as-broken-presentation-and-what-waits-for-v0-15.md) What counts as broken presentation, and what waits for v0.15.3
- [232](0232-drive-http-py-and-measure-py-are-removed-not-completed.md) `drive_http.py` and `measure.py` are removed, not completed

## v0.15.1

- [207](0207-layer-at-the-top-domains-inside-engine.md) Layer at the top, domains inside `engine/`
- [208](0208-the-six-domains-are-derived-from-the-import-graph.md) The six domains are derived from the import graph, and the derivation is what chose them
- [209](0209-what-is-a-layer-directory-what-stays-at-the-package-root.md) What is a layer directory, what stays at the package root, and what keeps its name
- [210](0210-two-levels-of-nesting-and-the-guard-says-two-rather-than-one.md) Two levels of nesting, and the guard says two rather than one
- [211](0211-the-behaviour-identity-harness-records-90-routes-against.md) The behaviour-identity harness records 90 routes against four principals, and pins the bytes
- [212](0212-test-layers-py-becomes-a-directory-check-and-it-changes-last.md) `test_layers.py` becomes a directory check, and it changes last
- [213](0213-the-import-paths-break-and-nothing-re-exports-the-old-ones.md) The import paths break, and nothing re-exports the old ones
- [214](0214-the-src-byte-pin-is-recomputed-in-every-move-commit.md) The `src/` byte-pin is recomputed in every move commit, and is renamed to stop naming v0.14.0
- [215](0215-the-citation-reader-is-widened-to-f-strings-and-176.md) The citation reader is widened to f-strings, and #176 is restored (F64)
- [216](0216-the-smallest-agent-is-nine-modules-and-eight-of-them-are-one.md) The smallest agent is nine modules, and eight of them are one subtree
- [217](0217-engine-py-moves-in-the-first-engine-commit-so-the-trap-path.md) `engine.py` moves in the first `engine/` commit, so the trap path cannot be last
- [218](0218-the-module-size-guard-counts-a-modules-body-not-its-imports.md) The module-size guard counts a module's body, not its imports
- [257](0257-the-derived-name-is-a-projection-of-membership-alone.md) The derived name is a projection of MEMBERSHIP alone, refreshed where membership changes
- [258](0258-a-card-that-self-cleared-while-held-shows-the-change-does.md) A card that self-cleared while held shows the change, does not apply it, and records the

## v0.15.0

- [197](0197-a-release-writes-no-gate-document-no-scope-document-no-build.md) A release writes no gate document, no scope document, no build report and no security review
- [198](0198-docs-is-organised-by-what-the-reader-is-doing-not-by-which.md) `docs/` is organised by what the reader is doing, not by which release produced it
- [199](0199-the-historical-document-taxonomy-is-retired-and-the-guard.md) The historical-document taxonomy is retired, and the guard that pinned it is rewritten
- [200](0200-principle-8-is-replaced-the-instrument-precedes-the-change.md) Principle 8 is replaced: the instrument precedes the change it measures
- [201](0201-the-decision-log-drops-the-entries-no-shipped-code-cites.md) The decision log drops the entries no shipped code cites, and renumbers nothing
- [202](0202-the-chain-is-resequenced-v0-15-0-is-the-repository.md) The chain is resequenced: v0.15.0 is the repository
- [203](0203-forward-specifications-move-to-docs-plans.md) Forward specifications move to `docs/plans/`
- [204](0204-the-pre-registration-hashes-second-home-moves-to-docs-record.md) The pre-registration hashes' second home moves to `docs/record.md`
- [205](0205-the-four-derived-fixtures-become-a-loader.md) The four derived fixtures become a loader
- [206](0206-tags-are-kept-completed-and-gate-nothing.md) Tags are kept, completed, and gate nothing

## v0.14.0

- [183](0183-tree-ensembles-run-in-process-the-onnx-door-sentence.md) Tree ensembles run in process; the ONNX-door sentence is superseded, not edited
- [184](0184-the-chain-is-resequenced-the-model-family-first.md) The chain is resequenced: the model family first, the cartridge after
- [185](0185-three-model-kinds-ship-in-process-in-pure-python-linear.md) Three model kinds ship in process, in pure Python; linear regression is refused
- [186](0186-linkscore-gains-basis-and-base-value-a-minor-contract-bump.md) `LinkScore` gains `basis` and `base_value`: a minor contract bump
- [187](0187-every-kind-owns-its-degeneracy-rules-the-dispatch-module.md) Every kind owns its degeneracy rules; the dispatch module owns the bounds
- [188](0188-forest-carries-a-seed-and-the-seed-is-inside-params-document.md) `forest` carries a seed, and the seed is inside `params_document`
- [189](0189-the-boosted-kind-is-named-gradient-boosting-never-xgboost.md) The boosted kind is named `gradient_boosting`, never `xgboost`
- [190](0190-attribution-is-exact-marginal-shapley-tabulated-per-cell.md) Attribution is exact marginal Shapley, tabulated per cell at registration
- [191](0191-scoring-py-splits-the-contract-moves-to-scorer-contract-py.md) `scoring.py` splits: the contract moves to `scorer_contract.py`
- [192](0192-the-feature-vocabulary-moves-out-of-challenger-py-into.md) The feature vocabulary moves out of `challenger.py` into the contract
- [193](0193-the-lower-bound-of-the-admission-band-is-discrimination.md) The lower bound of the admission band is discrimination, not the clock
- [195](0195-the-promotion-gate-measures-the-candidate-not-whatever.md) The promotion gate measures the candidate, not whatever is in shadow
- [196](0196-the-console-reports-what-is-deciding-not-what-is-configured.md) The console reports what is DECIDING, not what is configured

## v0.13.0

- [173](0173-the-situation-card-keeps-the-held-card-behaviour.md) The situation card keeps the held-card behaviour; the reconciler is a roadmap line
- [174](0174-the-framework-is-vendored-as-two-assets-not-one.md) The framework is vendored as two assets, not one
- [175](0175-the-ui-becomes-an-es-module-graph-and-the-static-allowlist.md) The UI becomes an ES module graph, and the static allowlist enumerates every module
- [176](0176-routing-resolves-capability-before-construction-which.md) Routing resolves capability before construction, which is F53's structural repair
- [178](0178-the-hardening-only-class-is-enforced-where-a-write-path.md) The hardening-only class is enforced where a write path exists, and named where none does
- [179](0179-runtimeconfig-does-not-grow-the-config-route-reports.md) `RuntimeConfig` does not grow; the config route reports precedence instead
- [180](0180-the-accessibility-floor-is-met-and-the-graph-is-explicitly.md) The accessibility floor is met and the graph is explicitly excluded
- [182](0182-a-ui-release-gets-one-pass-with-eyes-on-it-and-that-pass.md) A UI release gets one pass with eyes on it, and that pass is not automated

## v0.12.0

- [166](0166-the-harnesss-node-requirement-is-a-rule-not-a-pinned-version.md) The harness's Node requirement is a rule, not a pinned version
- [167](0167-a-javascript-runtime-enters-the-test-tree-and-it-brings-no.md) A JavaScript runtime enters the test tree, and it brings no npm — superseding #99
- [168](0168-the-characterisation-boundary-invariants-only-and-the-text.md) The characterisation boundary: invariants only, and the text guard is kept beside the behavioural one
- [170](0170-archetypes-are-deferred-and-the-draft-is-retagged.md) Archetypes are deferred and the draft is retagged, not deleted
- [171](0171-the-ui-release-vendors-one-esm-micro-framework.md) The UI release vendors one ESM micro-framework, and the recommendation is Preact + htm
- [172](0172-theme-persistence-goes-to-a-cookie-not-localstorage.md) Theme persistence goes to a cookie, not `localStorage`

## v0.11.0

- [160](0160-three-tables-three-responsibilities-the-artefact-the-event.md) Three tables, three responsibilities: the artefact, the event, and the retune
- [161](0161-the-parameters-are-a-canonical-json-document-with-a-per-kind.md) The parameters are a canonical JSON document with a per-kind validator, not typed columns
- [162](0162-the-audit-catalog-reopens-for-exactly-the-actions-this.md) The audit catalog reopens for exactly the actions this release makes possible
- [163](0163-no-ui-in-v0-11-0-and-the-reason-is-a-measured-defect-rather.md) No UI in v0.11.0, and the reason is a measured defect rather than a preference
- [164](0164-the-magnitude-bound-is-25-0-and-here-is-the-arithmetic.md) The magnitude bound is 25.0, and here is the arithmetic that chose it
- [165](0165-evaluation-folds-py-is-split-out-by-size-onto-a-real-seam.md) `evaluation_folds.py` is split out, by size, onto a real seam

## v0.10.1

- [154](0154-the-detection-threshold-was-pessimistic-not-the-plan.md) The detection threshold was pessimistic, not the plan optimistic — superseding #142
- [155](0155-agreement-py-is-split-rather-than-exempted-and-the-seam.md) `agreement.py` is split rather than exempted, and the seam a finding created
- [158](0158-the-cycle-walk-is-bounded-and-the-mutation-ledger-found.md) The cycle walk is bounded, and the mutation ledger found it by hanging
- [159](0159-the-coverage-figure-has-a-band-and-it-is-reported-rather.md) The coverage figure has a band, and it is reported rather than removed

## v0.10.0

- [140](0140-f48-is-issued-without-a-corrective-release-and-the-argument.md) F48 is issued without a corrective release, and the argument is written down
- [142](0142-the-plans-detection-threshold-is-not-reproduced-and-neither.md) The plan's detection threshold is not reproduced, and neither side is adjusted
- [145](0145-the-seal-is-designed-before-the-estimator.md) The seal is designed before the estimator, and its unreadability is structural
- [147](0147-the-seal-refuses-a-second-construction-at-the-schema.md) The seal refuses a second construction at the schema, not at the caller
- [148](0148-the-seals-access-log-is-not-the-audit-log.md) The seal's access log is not the audit log
- [149](0149-the-isolation-guard-forbids-reaching-the-membership.md) The isolation guard forbids reaching the membership, not importing the module
- [150](0150-shadow-eval-py-is-split-on-the-admission-seam.md) `shadow_eval.py` is split on the admission seam, not at the line counter

## v0.9.2

- [131](0131-three-tiers-and-the-sentence-that-decides-which-one.md) Three tiers, and the sentence that decides which one a consumer may read
- [132](0132-both-quantities-are-computed-at-write-time-and-stored.md) Both quantities are computed at write time and stored
- [133](0133-what-may-be-backfilled-and-what-is-null-forever.md) What may be backfilled, and what is `NULL` forever
- [134](0134-the-drift-check-reports-it-does-not-correct.md) The drift check reports; it does not correct
- [135](0135-a-truncated-assertion-is-its-own-population.md) A truncated assertion is its own population, not a denominator
- [136](0136-the-identity-test-becomes-a-property-test-because-the-old.md) The identity test becomes a property test, because the old one could not fail
- [137](0137-redacted-member-count-becomes-hidden-member-ids-one-read-one.md) `redacted_member_count` becomes `hidden_member_ids` — one read, one answer
- [138](0138-the-drift-check-reports-through-the-warning-channel.md) The drift check reports through the warning channel, and writes no audit row
- [139](0139-two-modules-split-at-the-400-line-guard-rather-than.md) Two modules split at the 400-line guard, rather than the guard raised

## v0.9.1

- [123](0123-the-operator-marks-which-members-do-not-belong-the-exclusion.md) The operator marks *which* members do not belong: the exclusion set
- [124](0124-a-partial-split-asserts-marked-rest-and-nothing-else.md) A partial split asserts `marked × rest` and **nothing else**
- [125](0125-penalize-acts-on-the-assertion-when-there-is-one.md) `penalize` acts on the assertion when there is one
- [126](0126-a-verdict-recorded-through-close-is-a-second-acquisition.md) A verdict recorded through `close` is a **second acquisition channel**
- [127](0127-the-gesture-ships-the-remainder-assertion-does.md) The gesture ships; the remainder assertion does not
- [128](0128-the-label-rows-children-move-to-store-feedback-py.md) The label row's children move to `store/feedback.py`
- [129](0129-labelcontext-and-the-bag-resolution-leaves-the-engine.md) `LabelContext`, and the bag resolution leaves the engine
- [130](0130-the-close-gesture-is-deferred-the-contract-and-the-channel.md) The close gesture is deferred; the contract and the channel ship

## v0.9.0

- [114](0114-the-evidentiary-standard-has-a-floor-a-deployment-may-raise.md) The evidentiary standard has a floor a deployment may raise and can never lower
- [115](0115-the-champion-agreement-report-is-a-sibling-subcommand.md) The champion-agreement report is a sibling subcommand, not a section of the bias report
- [116](0116-the-challenger-satisfies-linkscorer-structurally-and-lives.md) The challenger satisfies `LinkScorer` structurally, and lives in its own module
- [118](0118-training-runs-in-the-maintenance-loop-because-no-unlocked.md) Training runs in the maintenance loop, because no unlocked slow-loop point existed
- [119](0119-both-shadow-mechanisms-ship-because-their-disagreement.md) Both shadow mechanisms ship, because their disagreement is the measurement
- [120](0120-the-per-operator-cut-is-anonymised-and-the-identity-never.md) The per-operator cut is anonymised, and the identity never leaves the module
- [121](0121-maintenance-loop-moves-out-of-the-engine-the-base-gains-one.md) `maintenance_loop` moves out of the engine; the base gains one declaration
- [122](0122-the-partition-metrics-move-into-the-package-the-harness-re.md) The partition metrics move into the package; the harness re-exports them

## v0.8.1

- [109](0109-the-f44-fix-retains-the-labelled-situation-row-because.md) The F44 fix retains the labelled `situation` row, because the foreign key is restricting
- [110](0110-the-training-tier-selects-it-does-not-delete.md) The training tier selects; it does not delete
- [111](0111-retention-is-persisted-as-one-json-value-not-four-keys.md) Retention is persisted as one JSON value, not four keys
- [112](0112-the-coverage-denominator-is-the-population-the-report-can.md) The coverage denominator is the population the report can see evidence of
- [113](0113-retentionpolicy-moves-to-its-own-module-because-the-size.md) `RetentionPolicy` moves to its own module, because the size guard required it

## v0.8.0

- [103](0103-the-imitation-trap-invariant-is-expressed-structurally.md) The imitation-trap invariant is expressed structurally, not only in prose
- [104](0104-the-server-side-membership-record-is-a-child-table-written.md) The server-side membership record is a child table, written from the server's own state
- [105](0105-the-alarm-observation-row-is-written-per-activation-not-per.md) The alarm-observation row is written per activation, not per trap
- [106](0106-an-empty-method-set-is-refused-not-defaulted-and-not-skipped.md) An empty method set is refused, not defaulted and not skipped
- [107](0107-one-pair-table-with-a-lifecycle-column-not-two-tables-chosen.md) One pair table with a lifecycle column, not two tables — chosen against the measurement
- [108](0108-the-engines-cohesion-ceiling-rises-542-580-and-a-new-guard.md) The engine's cohesion ceiling rises 542 → 580, and a new guard pays for it

## v0.7.5

- [98](0098-the-declaration-gate-refuses-unknown-route-shapes-it-does.md) The declaration gate refuses unknown route shapes; it does not learn to walk them
- [99](0099-the-ui-changes-are-verified-by-source-inspection-plus.md) The UI changes are verified by source inspection plus a written manual protocol
- [100](0100-the-documentation-guards-inline-code-strip-is-dropped.md) The documentation guard's inline-code strip is dropped, not narrowed
- [101](0101-the-framework-is-not-pinned-to-an-upper-bound.md) The framework is not pinned to an upper bound; the representation change is detected instead

## v0.7.4

- [93](0093-v0-8-0-is-the-operator-feedback-dataset-customer-models-move.md) v0.8.0 is the operator-feedback dataset; customer models move down the chain
- [94](0094-the-documentation-consistency-guard-a-claim-form-and-a-line.md) The documentation-consistency guard: a claim form, and a line between live docs and records
- [95](0095-shaping-py-is-three-parts-not-two-the-binding-document.md) `shaping.py` is three parts, not two — the binding document is corrected in place
- [96](0096-rbac-re-exports-by-identity-not-by-equality.md) `rbac/` re-exports by identity, not by equality
- [97](0097-varbind-accum-py-is-engine-layer-and-the-shared-constants.md) `varbind_accum.py` is engine layer, and the shared constants move with the classes

## v0.7.3

- [88](0088-mixins-over-a-thin-annotated-base-with-sibling-inheritance.md) Mixins over a thin annotated base, with sibling inheritance where a mixin calls a sibling
- [89](0089-main-py-stays-a-module-the-engine-gets-the-same-mechanism.md) `main.py` stays a module; the engine gets the same mechanism
- [90](0090-maintenance-does-not-leave-the-engine-against-both-documents.md) `maintenance()` does not leave the engine, against both documents' module tables
- [91](0091-cohesion-exempt-cohesive-by-design-is-not-unfinished.md) `COHESION_EXEMPT` — "cohesive by design" is not "unfinished"
- [92](0092-the-layer-rule-gets-a-test-seven-releases-after-it-got.md) The layer rule gets a test, seven releases after it got a paragraph

## v0.7.2

- [76](0076-the-perimeter-boundary-is-may-this-request-proceed-not-which.md) The perimeter boundary is "may this request proceed?", not "which file is it in?"
- [77](0077-perimeter-is-a-class-because-the-alternative-would-edit.md) `Perimeter` is a class, because the alternative would edit the handlers
- [78](0078-a-context-object-plus-a-mandatory-local-rebinding-block-so.md) A context object plus a mandatory local-rebinding block, so handler text never changes
- [79](0079-the-package-is-api-one-level-deep-prefer-flat-is-superseded.md) The package is `api/`, one level deep — "prefer flat" is superseded for this subtree only
- [80](0080-route-scope-is-descriptive-now-and-enforcing-later.md) `ROUTE_SCOPE` is descriptive now and enforcing later
- [81](0081-the-module-size-guard-ships-with-a-shrink-only-debt.md) The module-size guard ships with a shrink-only debt allowlist, installed before the move
- [84](0084-the-four-source-reading-tests-get-a-new-source-not-new.md) The four source-reading tests get a new source, not new assertions
- [85](0085-sixteen-modules-not-fourteen-the-400-line-guard-outranks.md) Sixteen modules, not fourteen: the 400-line guard outranks the planned module list
- [86](0086-audit-row-is-reached-through-the-context-to-keep-mypy-strict.md) `audit_row` is reached through the context, to keep `mypy --strict` checking it
- [87](0087-rbac-py-joins-the-debt-allowlist-rather-than-losing.md) `rbac.py` joins the debt allowlist rather than losing the table or the prose

## v0.7.1

- [65](0065-a-write-is-inside-the-perimeter-or-it-is-a-defect.md) A write is inside the perimeter or it is a defect, and it denies through the *existing* 404
- [66](0066-scope-selectors-resolve-against-element-identity-and-address.md) Scope selectors resolve against element identity and address only, never operator-writable data
- [67](0067-the-timeline-filters-on-element-identity-not-on-a-rendered.md) The timeline filters on element identity, not on a rendered display string
- [68](0068-feedback-is-idempotent-per-situation-verdict.md) Feedback is idempotent per `(situation, verdict)`
- [69](0069-the-learning-epoch-belongs-to-a-closed-situation.md) The learning epoch belongs to a closed situation, not to feedback
- [70](0070-a-label-write-to-a-nonexistent-target-is-a-404.md) A label write to a nonexistent target is a 404, and the affected tests are repaired, not weakened
- [71](0071-no-foreign-key-on-label-in-a-patch-release.md) No foreign key on `label` in a patch release
- [72](0072-truncation-applies-to-the-filtered-set-the-scope-predicate.md) Truncation applies to the filtered set: the scope predicate moves into the SQL
- [73](0073-one-transaction-discipline-implemented-once.md) One transaction discipline, implemented once
- [74](0074-the-perimeter-extraction-is-the-next-releases-theme-this-one.md) The perimeter extraction is the next release's theme; this one records its shape and builds none

## v0.7.0

- [53](0053-the-stored-capability-policy-is-an-intersection.md) The stored capability policy is an **intersection** with the ceiling, not a grant table
- [54](0054-an-unset-policy-means-the-whole-ceiling-a-set-but-empty.md) An unset policy means the whole ceiling; a set-but-empty policy means nothing
- [55](0055-a-malformed-capability-policy-falls-back-to-the-ceiling.md) A malformed **capability** policy falls back to the ceiling; a malformed **scope** policy denies
- [56](0056-the-three-roles-stay-compiled-in-only-their-restriction.md) The three roles stay compiled in; only their *restriction* is data-driven
- [57](0057-scope-selectors-resolve-to-element-ids-at-read-time.md) Scope selectors resolve to element ids at read time, and the scope is a union of two layers
- [58](0058-admin-is-never-scoped.md) Admin is never scoped
- [59](0059-an-out-of-scope-situation-member-is-redacted-to-a-count.md) An out-of-scope situation member is redacted to a count and a type, never omitted silently
- [60](0060-out-of-scope-resources-return-404-produced-by-the-same.md) Out-of-scope resources return **404**, produced by the same lookup that would find them
- [61](0061-one-shared-candidate-selection-helper-and-preview-keeps.md) One shared candidate-selection helper, and preview keeps its bounds as arguments
- [62](0062-per-principal-policy-is-keyed-on-the-principals-identity.md) Per-principal policy is keyed on the principal's identity, not its display name
- [63](0063-an-unset-scope-layer-expresses-no-opinion-the-visible-set.md) An unset scope layer expresses no opinion; the visible set is the union of the layers that do
- [64](0064-the-admins-recovery-capabilities-are-unremovable.md) The admin's recovery capabilities are unremovable — structurally, not by validation

## v0.6.0

- [43](0043-the-three-configurability-surfaces-are-resequenced-across.md) The three configurability surfaces are resequenced across three releases
- [44](0044-the-external-api-scoring-criterion-is-rejected.md) The external-API scoring criterion is rejected on the correlation hot path
- [45](0045-the-legacy-opticorr-environment-aliases-are-removed.md) The legacy `OPTICORR_*` environment aliases are removed
- [46](0046-parameter-bounds-reject-the-degenerate-not-merely-the-out.md) Parameter bounds reject the degenerate, not merely the out-of-range
- [47](0047-provenance-by-reference-situation-scorer-config-id.md) Provenance by reference: `situation.scorer_config_id`, not a copy of the parameters
- [48](0048-preview-is-a-bounded-in-memory-re-partition-of-recent-alarms.md) Preview is a bounded in-memory re-partition of recent alarms, not an `eval/` run
- [49](0049-linkfeatures-reserves-optional-slots-now-so-later-features.md) `LinkFeatures` reserves optional slots now, so later features are a minor bump
- [50](0050-explainability-becomes-contractual-linkscore-terms-not-three.md) Explainability becomes contractual: `LinkScore.terms`, not three fixed columns
- [51](0051-the-ingest-latency-envelope-is-skipped-under-a-tracer.md) The ingest-latency envelope is skipped under a tracer, not widened
- [52](0052-the-scoring-contract-types-are-namedtuples-not-frozen.md) The scoring contract types are `NamedTuple`s, not frozen dataclasses

## v0.5.0

- [39](0039-extend-the-legacy-env-alias-deprecation-window-by-one.md) Extend the legacy env-alias deprecation window by one release

## v0.1.0 – v0.4.0

- [3](0003-alarm-instance-heuristic.md) Alarm instance heuristic
- [15](0015-auth-throttle-and-login-lockout-are-in-memory-single-process.md) Auth throttle and login lockout are in-memory, single process
- [21](0021-snmpv1-ne-ip-is-the-udp-source-not-the-traps-agent-address.md) SNMPv1 `ne.ip` is the UDP source, not the trap's agent-address
- [22](0022-migration-0003-is-additive-the-v0-2-0-alarm-unique-is-kept.md) Migration `0003` is additive; the v0.2.0 alarm UNIQUE is kept for one version
- [29](0029-opticorr-api-token-is-removed-and-its-tests-move-to-service.md) `OPTICORR_API_TOKEN` is removed, and its tests move to service tokens
- [34](0034-rebrand-to-netcorenoc-a-gated-rename.md) Rebrand to NetCoreNOC — a gated rename
- [35](0035-re-defer-the-device-id-entity-id-ne-id-cutover.md) Re-defer the `device_id` → `entity_id`/`ne_id` cutover
- [36](0036-re-defer-typed-relations-and-device-archetype-clustering.md) Re-defer typed relations and device-archetype clustering
- [37](0037-new-fault-and-abuse-scenarios-are-engine-driven-tests.md) New fault and abuse scenarios are engine-driven tests, not scored corpus additions
- [38](0038-role-aware-ui-admin-screens-are-pruned-from-the-dom-gating.md) Role-aware UI: admin screens are pruned from the DOM, gating verified statically
