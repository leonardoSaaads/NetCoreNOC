# Security

Two audiences. If you are **deploying** NetCoreNOC, read this page. If you have **found a
vulnerability**, do not use this page — follow the coordinated disclosure policy in
[`SECURITY.md`](../SECURITY.md). Do not open a public issue.

## The posture, in one paragraph

Deny-by-default authorization from a single compiled map; `scrypt` passwords with per-username and
per-IP throttling and no user enumeration; server-side sessions with SHA-256-stored ids, an
`HttpOnly; SameSite=Strict` cookie, sliding idle **and** absolute timeouts, and CSRF checked on
origin as well; revocable per-identity service tokens; optional built-in TLS with an automatic
`Secure` cookie; a strict CSP over a locally vendored console with no CDN; an append-only,
hash-chained audit log over every mutating action and sensitive read. The SNMPv2c community string
is **never persisted or logged** — it is kept only as an HMAC grouping tag.

## Trust boundaries

```
                        │ UDP 162 — v1/v2c unauthenticated by protocol; v3 USM if configured
   network-adjacent ────┼─▶ receiver ─▶ queue ─▶ engine ─▶ store
                        │
   browser / API client ┼─▶ TLS? ─▶ headers ─▶ origin/CSRF ─▶ session|token ─▶ RBAC ─▶ handler
                        │                                                          │
   holder of DB password┼──────────────────────────────────────────────────────▶ store
                        │
   the managed network ◀┼── engine, or a proxy: is it there? (ICMP, TCP) · its cables (SNMP, if asked for)
```

**The datagram side is unauthenticated by default and that is deliberate**: SNMPv2c has no
authentication and zero-config means accepting traps from equipment that was never told about us.
The defences there are shape-based — defensive parsing into quarantine, a bounded queue that counts
overflow rather than awaiting, and a source-IP allowlist you should set. Since v0.30.0 you can also
switch v1/v2c off and accept only **SNMPv3** traps from configured users, authenticated (HMAC) and
optionally encrypted, with RFC 3414 replay protection (the broker → Traps, decision #444). Syslog, off
until an admin turns it on for a broker, enters by the same port and has no authentication either:
its level and its quota are applied at the socket, and it never takes a trap's place (ADR #606). **The HTTP
side is the security perimeter** and is where the controls live.

If you are auditing that perimeter, the file to read is `src/netcorenoc/api/core/perimeter.py` — all of
it, and nothing else.

## What the appliance sends to your network

Until v0.34.0 it only listened, except when a person or a routine asked for something. Now, by itself:

| What | To whom | When | Switched off |
|---|---|---|---|
| *Is it there?*: an ICMP echo, then a TCP connection to 22, 443, 23 or 80, closed at once (ADR #605) | Every element of the broker | Every minute; **on from the start** | The broker → *Who answers*, or one element |
| SNMP reads of the interfaces and of LLDP (ADR #608) | Elements the broker has an access for | Every six hours; **off** until an admin turns it on | The broker → *Wiring* |
| SNMP reads of the ports in alarm (ADR #614) | The devices that said a port went down, up to 500 ports | Every minute until the port is up; only where the broker has an SNMP access | The broker → *Access* |
| SNMP reads of the ports that circuits pass (ADR #614) | The devices those circuits name | Every minute; **off** until the broker's admin and a custodian both say so | The broker → *Access*, or the customer's |
| HTTPS reads of a customer's inventory (ADR #608) | The address in a plugin that customer's admin trusted | As the plugin says | The plugin |

The question carries no credential and no data. The appliance asks only addresses that already sent
it a trap; behind a remote proxy, the proxy asks. What SNMP signs in with is the broker's own
(ADR #612), and nothing the appliance sends can change a device. An intrusion detector may note the connections: name
the appliance's address there, or switch it off for that broker.

## Deploy it like this

1. **Bind to the management interface and set an allowlist** (`NETCORENOC_ALLOWLIST`,
   `NETCORENOC_TRAP_HOST`, `NETCORENOC_HTTP_HOST` — see [`configure.md`](configure.md)). With no
   allowlist **every source is accepted**, and admins see a persistent banner until you set one.
   Denied datagrams are counted, never silently dropped.
2. **Terminate TLS**, either built in (the cookie gains `Secure` automatically) or at a reverse
   proxy. If you proxy, **preserve the `Host` header and forward the browser `Origin`**: the cookie
   is `SameSite=Strict` and CSRF also checks origin against host, so a proxy that rewrites either
   breaks logins in a way that looks like a bug in the appliance. **Do not let the proxy compress
   `/api` answers** (no `gzip on` for JSON, no Caddy `encode` over `/api`): a compressed answer
   that holds a secret beside text a person typed is what BREACH reads back from its size. The
   appliance already sends the console's JavaScript and CSS gzipped, and nothing else (ADR #538);
   a proxy that speaks **HTTP/2** to browsers loads the console faster, since it fetches all of its
   preloaded modules at once.
3. **Complete the bootstrap** — see [`operate.md`](operate.md). You are forced to change the printed
   password.
4. **Issue service tokens, not shared secrets.** Per-identity, revocable, minimum role, shown once.
5. **Run the container hardened** — [`install.md`](install.md) has the flags; the shipped compose
   file already applies them.
6. **Keep the database private** — no published port, its password in a file, a role that holds
   only its own database. [The database](#the-database) below; the shipped compose file does all
   three.

## Roles and what narrows them

| Role | Can do |
|---|---|
| **viewer** | Read situations, graph, timeline, stats, classes; receive the live stream |
| **editor** | viewer + confirm/split feedback, rename devices and classes, close or acknowledge situations |
| **admin** | editor + manage users and tokens, change runtime config, read quarantine, read/export/prune the audit log |

The NOC's vault adds a narrower gate on top of the roles: **custodians** (every admin, and the
editors an admin names) and **agents** (service tokens an admin names). See
[the credential vault](#the-credential-vault-noc--each-customers-access).

Governance is **optional and off by default**. With no policy stored, the built-in permissions and
full visibility are what you get.

* **Capabilities** can be taken away from a role or from one principal. The built-in map is a
  **ceiling**, not a starting point: the resolved set is `ceiling ∩ policy`, so a policy can only
  ever *narrow*. There is no configuration that gives a viewer an admin capability. **The admin role
  is never narrowed** (v0.30.0, decision #443): a person with it always holds every capability, so
  the appliance can always be administered; to give someone less, give them the editor role. A
  service token of any role — admin included — can be narrowed, which is how a program gets least
  privilege.
* **Visibility scoping** limits which network elements a viewer or editor sees, by element id,
  address, CIDR or address glob. Out-of-scope elements are absent from every list; a
  directly-requested one returns **404, not 403** — existence is not disclosed — and a *write* to
  one returns the same 404. A selector never resolves against the operator label, because that label
  is written by the very role being scoped. **Admins are never scoped.**
* Every change is audited with before and after; the policy history is immutable and append-only;
  rollback and clearing are one click.
* If a policy becomes unreadable, capabilities fall back to the built-in map (nobody gains anything)
  and scoping shows nothing to viewers and editors (nobody sees anything new) — with a warning and
  an audit row, never a silent change.

### ⚠ Visibility scoping is a presentation control and is **not** tenant isolation

Since ADR #495 correlation learns **per broker**: no situation spans two brokers, and one broker's
labels never rank another's models. Within a broker, correlation still learns across every element,
and a situation may still *form* across a boundary a principal cannot see. Its members are then shown to them as a redacted count and alarm
class, never as identifiers — deliberately, because a scoped operator seeing a partial picture
should know it is partial rather than have members silently vanish.

Since v0.34.0 each customer has its own retention and its own part of the audit log (ADR #611), and
the database keeps their rows apart too ([below](#rows-kept-apart-by-the-database-adr-610)). What
would make it tenant isolation, learning and situations of its own for each customer **inside one
broker**, is not there and not planned: give each customer its own brokers.
**NetCoreNOC does not claim tenant isolation today.**

### ⚠ An organization is attribution, and it is **not** tenant isolation either (v0.21.0)

Every network element belongs to an organization, every maintenance window belongs to one, and
lists filter by it. The column answers one question — *"whose equipment is this?"* — and

* **no authorization decision about an element reads it.** It is not an RBAC subject and not a
  scope input. One read narrows by it: a scoped person sees a NOC customer's book only when one of
  that customer's elements is in their scope (ADR #473) — which narrows, never widens, and decides
  nothing about any element;
* **within a broker, correlation still learns across every element**, and a situation may still
  form across an organization boundary there, exactly as the scoping warning above says (a broker
  belongs to one customer, so separating customers is what brokers are for — ADR #494);
* it is **admin-written**, which is why it is deliberately *not* folded into the visibility-scope
  resolver: F35's rule is that no resolver input may be writable by a scopable role, and admitting
  a second admin-writable axis would widen that guarantee for a feature that is not a security
  control.

`GET /api/organizations` says so in its own response body (`"isolation": false`, with a sentence
naming what still crosses the boundary), because an agent reading a field called `organization_id`
is otherwise entitled to read it as a boundary.

### A person limited to some customers sees their networks alone (ADR #522)

A visibility policy that names brokers (`broker:<id>`) or customers (`org:<id>`) limits more than
elements. Such a person is told nothing about another customer's network on any screen:

| Read | What a limited person gets |
|---|---|
| `/api/brokers`, `/api/brokers/{id}` | Their brokers; another is the 404 of one that does not exist |
| `/api/decider`, `/api/judge`, `/api/search`, `/api/autonomy?broker_id=` | Their brokers' models and autonomy; another broker is a 404 |
| `/api/autonomy`, the top bar, the kill switch | Autonomy over their brokers; the kill switch stops theirs alone |
| `/api/organizations` | Their customers, with counts over the elements they see |
| `/api/noc/people`, a case's `@` list | People who share a customer with them; who can open the case |
| `/api/stats`, `/api/events` | Their counters; `appliance: false` and no receiver, host, pipeline or warnings |
| `/api/resources`, `/api/notices` | An empty host series (`withheld: true`); no warnings |

The appliance's own health — the receiver, the host, the trap pipeline, its warnings — carries
every customer's traffic at once, so it is for whoever sees every broker.

### Maintenance windows suppress collection, and the suppression is visible (v0.21.0)

A window can stop an element's traps being recorded, which makes it a way to hide an outage. Three
things bound that:

* **Every role sees the marker.** A device or situation under planned work is badged on every
  screen, for a viewer as much as an admin, with when it ends. What the window *is* — its name, its
  owner, its rules — follows its visibility; **that it exists does not**, because a host that goes
  quiet with no marker reads as a healthy host.
* **A fault that outlives the window surfaces anyway.** The state ledger records, per fingerprint,
  a raise seen and a clear seen — six scalars, no payload — and anything raised inside a window
  that never cleared becomes an alarm when the window closes.
* **Every write is audited**, under six actions of its own rather than one carrying a verb, with
  the actor and whether they authenticated with a session or a service token. A window over six
  hours suppresses nothing until a human editor or admin confirms it, and an agent may never
  confirm one it created.

## The model file is data, and can be replaced (v0.26.0)

The shipped link model is two JSON files inside the package — `engine/model/linkmodel.json` and its
manifest — and **nothing in either is ever executed**: no `pickle`, no `eval`, no import, no field
that names code. Loading one is a validation: exact keys, finite numbers within stated bounds,
strictly increasing bin edges, only features this build computes, a size cap, and the manifest's
SHA-256 of the document (integrity, so the console can never describe one model while the engine
runs another — **not** an authenticity check). A file that fails is refused with its reason and the
appliance runs the additive formula as configured. Anyone who can write the package directory can
change what groups alarms, so treat it like the rest of the installed code (#419).

**Autonomy** acts as the model, never as a person: every act is written to the audit log under
`model:<ref>`, and the kill switch (`POST /api/autonomy/stop`) is deliberately **below** admin so
that an editor can always stop it. Turning a grade on is admin-only (#412).

## Sessions, passwords, throttling

* `scrypt` (n = 2¹⁷) over the password **keyed with the secret key** (`scrypt-p2`, ADRs #453 and
  #544: the hash names the key it was made with), so a copy of the database alone cannot test a
  single guess. Policy is **length only**: 12–128
  characters, no composition rules, no forced expiry — NIST SP 800-63B.
* **No one reads a password — an administrator included.** No route returns a password or its
  hash. An admin **resets**: People & access → *Reset password…* issues a random one-time password,
  shown once, which the person must replace at the next sign-in; their sessions and any reset link
  already emailed end. Not for the admin's own account, and not for an account with more access
  than the caller holds (a narrowed admin token cannot take over an admin).
* Login throttling is per-username **and** per-IP, with no user enumeration: a wrong username and a
  wrong password are the same response and the same timing. Its memory is bounded without ever
  forgetting an active lockout first, so a flood of throwaway usernames from many addresses cannot
  reset the backoff on the account under attack (v0.28.0).
* **Each caller has its own rate limit** (ADR #528): a token bucket per signed-in user or service
  token, not per address — a NOC behind one NAT, VPN or reverse proxy is many people at one
  address, and one busy console must not answer the others with *429*. A caller is resolved
  first, so an unauthenticated request is refused (401) before it costs anything else.
* No request body over **1 MiB** is read, on any route, authenticated or not (v0.28.0) — a few
  oversized posts could otherwise exhaust the container's memory and lose traps in flight.
* A forgotten password is reset from the host (`python -m netcorenoc admin reset-password`), which
  needs the database's credentials — the same trust boundary as the first-run password. It is
  audited and ends every session of that account.
* **Recovery by email** (v0.30.0, decision #445) is off until an admin configures **Config →
  Email** and a person has a recovery address. The request answers the same sentence whatever it
  is given and sends from a background task, so it reveals neither an account nor an address by its
  answer or its timing. The link carries 256 random bits, stored only as SHA-256; it lives 30
  minutes, works once and is superseded by the next request. Its host is the configured console
  address, **never the request's `Host` header** (reset poisoning). Requests are bounded per client
  address and per account, every one is audited, and a reset ends every session of the account.
  A mailbox is now a way into the account: protect it as you protect the account. **Changing your
  own recovery address takes your current password**, so a stolen session cannot point the next
  link at another mailbox, and a new address withdraws the links sent to the old one (ADR #453).
* Sessions are stored server-side by SHA-256 of the id, with a sliding idle timeout **and** an
  absolute one. A stolen cookie expires on the absolute clock whatever the holder does.

### Two-factor sign-in (ADR #482)

* **Required for every person.** A right password opens **no session**: it answers with a
  challenge (256 random bits, stored as SHA-256, ten minutes, five wrong codes), and only
  `POST /api/login/code` with a right code opens the session. Service tokens have no second factor;
  they are not people.
* **TOTP** (RFC 6238: HMAC-SHA1, six digits, 30 seconds, one step either side), so any
  authenticator app works. **A code is accepted once**: the step it was accepted for is recorded in
  the statement that checks it, and a replayed code is refused, at sign-in and at the vault's
  step-up alike.
* **The secret** is made by the appliance, shown once while the person enrols (a QR code drawn by
  the appliance as inline SVG, and the key as text on request), and stored **sealed** under the
  secret key. It becomes the person's only when the first code from the app is right. No route
  returns it after enrolment.
* **Recovery codes**: ten per enrolment, single-use, stored as keyed digests (HMAC under the secret
  key). New codes, and moving to a new phone, each take the password **and** a current code.
* **Wrong codes have their own throttle** (per username and per address, exponential to fifteen
  minutes) that a right password does not reset: knowing the password buys no extra guesses.
* **Resets**: an admin can reset someone else's authenticator (never their own); the only admin uses
  `python -m netcorenoc admin reset-two-factor <user>`. Both end every session of the account and
  are audited (`twofactor.reset`). The migration that introduced two-factor ended every session
  open at the time, since each had been opened by a password alone.
* Service tokens are per-identity and revocable. The value is shown once and stored hashed.

### Single sign-on and provisioning (ADRs #570-#574)

* **One provider, OpenID Connect, code flow with PKCE.** `state`, `nonce`, the issuer (RFC 9207) and the
  signature are checked; the algorithms accepted are asymmetric ones, chosen here and not by the token. The
  redirect address is the configured one, never the request's `Host`.
* **What the database holds cannot finish a sign-in**: digests of the state and of a cookie the provider's
  redirect alone reads. The client secret is sealed; the provisioning token is a SHA-256.
* **The provider says who is in a group; only an admin here says what a group gives.** No rule, no access.
  A provider that is taken over can move people between the listed groups — an admin group among them, if
  you list one. Ask for a second factor there, and list as few as you can.
* **Never tied by name** to an account with a password, and those accounts do not exist for SCIM.
* **A second factor is proved or trusted, by choice**; a confirmation is a fresh sign-in there, for this
  session, used once, within two minutes.
* **The super admin's password always works** and is never used quietly. It is the one account an outage or a
  compromise of the provider does not decide.
* The requests to the provider follow no redirect, verify its certificate, and are bounded in size and time.

## NOC cases: who reads, who works, what a customer is shown (ADRs #459-#461)

* **Reading a case is reading its situation**: `cases.read` (viewer) and the same scope predicate,
  so a case outside the caller's scope is the same 404 as one that does not exist. Posting is
  `cases.post` (viewer); working — taking, editing, setting pending, resolving — is `cases.work`
  (editor), and every act but taking is the owner's; `cases.manage` (admin) acts on any case.
* **Each post carries its visibility**: `internal` to whoever holds `cases.work`, `specified` to its
  author, the people it names and `cases.manage`, `all` to every reader. Someone who cannot read
  `internal` cannot write it. Posts are append-only in the database.
* **Below editor**, every text of a case — its fields and its posts — shows device addresses as
  their network, by pattern rather than by word, and people as "NOC engineer", "NOC agent" or
  "Operator"; a scoped reader is not shown the situation's derived name, built from every member's
  address, and is told its probable root only when the device is one of theirs (ADR #622).
* **Resolving clears alarms only when the resolver states they were verified clear on the device**,
  as the broker's own `manual_clear` gestures, and only the members the resolver can see.
* Six audit actions (`noc.case.*`), under the actor's name, person or agent; the case loop's moves
  are events in the feed.

## Acting on a device: the executor and playbooks (ADRs #462, #463)

* **The secret never leaves the process.** An agent sends its lease and a command
  (`POST /api/noc/exec`); the appliance checks the lease (the same function introspection uses),
  opens the seal, connects, and answers with the device's text — never a field of the credential.
  A playbook uses the vault the same way, and only credentials whose agent access a custodian
  switched on.
* **Read only, enforced twice.** A command must start with a read verb for the lease's access level
  (`show`, `display`, `get`; `ping`, `traceroute` and an OTDR scan need `diagnostic`) and may contain no
  separator, redirection, substitution or control character, and no word that writes or escalates
  (`configure`, `commit`, `reload`, `clear`, `set`, `delete`, `enable`…); a playbook's SSH steps are
  checked when it is stored and again before each run. The only values put into a command, a branch
  test or a leaf's text are the element's address and the root alarm's entity, refused unless plain;
  a test that cannot be filled decides nothing, and the case goes to the NOC queue. **MikroTik
  RouterOS** has no read verb in front (ADR #469): a line beginning with `/` is read as RouterOS
  and may run only when its command is `print`, `monitor … once` or (diagnostic) `ping`, with no
  write word anywhere — each part of a hyphenated word counted, so `reset-counters` is refused —
  and no `[ ]` or `{ }`, which RouterOS evaluates as a nested command.
* **What a device says is untrusted.** Its answer is bounded (64 KiB), marked `untrusted`, and in a
  feed post introduced as the device's text, not instructions — SNMPv1/v2c data is
  attacker-controllable and must never steer an agent. A playbook branches on fixed tests of that
  text (contains, a number above or below), never on an evaluated expression.
* **Secrets are hidden where a text enters** (ADR #603): the answer of a command or of a plugin, a file a routine
  brings, one a person attaches. Passwords and their hashes, SNMP communities, routing and private keys and tokens
  become `<hidden>` before anything is stored, so neither an agent, an AI provider, an export nor a backup has them. It
  knows the ways of the common vendors and is **not a proof**: name your own under `hide`, and treat a case's files as
  internal. What is not text (a capture, a binary backup) cannot be cleaned: the screen says so, and no agent reads it.
* **A case keeps any file but a program** (ADR #602), of at most 12 MiB, 60 files and 96 MiB a case. What it is comes
  from its bytes, not from what its name says. A picture aside, it is served as a download, always with
  `nosniff` and a closed CSP, and nothing in it is run. Two readers are in the appliance, the OTDR trace's and the RADIUS file's: in
  Python, bounded, with a ceiling on every count. A capture's reader is the customer's own service (ADR #604).
* **A file is read by whoever reads the post it came with**, in the case's scope; to anybody else, a plugin and an
  agent included, it does not exist. A configuration is compared only with the same customer's.
* Attaching and taking out are audited (`noc.case.file.add`, `noc.case.file.remove`), with the file's SHA-256. Taking
  one out erases its bytes, and the feed never quoted them.
* **A measurement is not a change**: `otdr-start` and `start-otdr-trace` send light on the supervisory side of the
  fibre. They need the *Diagnostic* level and are refused with `force`, which would take the OTDR from its user.
* **A routine acts on the case's customer alone** (ADR #600): in a situation with equipment of two customers it is
  taken to an element of the one the case is of, and never to the other's.
* **SSH host keys are pinned on first use**; a different key later is refused, so a credential is
  never offered to an impostor. Moving the credential, or a custodian's *Forget…* with a step-up,
  clears the pin.
* **A person wins over automation**: a playbook applies its leaf only while the case is still
  `auto`; it resolves the case and clears alarms only when the tree verified them clear on the
  device; anything else, a timeout or a failure, goes to the NOC queue.
* **Who writes playbooks** (ADR #465): `playbooks.read` and `playbooks.write` are an editor's, and
  writing one is further gated on being one of the NOC's agents, or a person who may name the vault's
  custodians (`secrets.grants`): one acts on every matching case in every scope.
* Audit: `noc.exec` for every act on a device (actor, credential, kind, duration, size and a digest
  of the command — never its output), `noc.playbook.create`, `.update` and `.run`.

## The NOC's AI agents and the MCP server (ADRs #465-#467, #469)

* **An agent's identity is a key, never a password.** Each agent is hired with a service token
  named as the agent (editor role, granted agent use of the vault). An agent run elsewhere is shown
  its key once, in the answer to the hire; the appliance keeps a hash. An agent the appliance runs
  itself (`claude`) is never shown one: its key is sealed in the vault and opened in process for
  each run. A new key revokes the old one and ends its leases; retiring an agent revokes it for good.
  **A paused agent's key opens nothing** — every request it makes is refused as unauthenticated.
* **Every MCP tool is a route** (`POST /api/mcp`), called in process with the agent's own key:
  the perimeter, RBAC, scope, the write transaction and the audit row are the route's, and a tool
  can do exactly what the key could do with `curl`. `tools/list` shows only the tools the key's
  capabilities reach; an agent acts on other agents only below it in the organization. A browser
  request from another site (`Origin`) is refused; a batch is refused.
* **One request, one turn of the rate limit.** A tool call is counted once, as the MCP request
  carrying it: the in-process call to the route is marked in its ASGI scope — a key no HTTP client
  can set — and not counted again (ADR #469).
* **What an agent did is recorded, without its secrets.** Each tool call is a step of the agent's
  run, its arguments shown with leases, tokens, keys and passwords removed, and how the route
  answered; a device's output is marked as data, not instructions.
* **Waking an agent never sends a credential.** A webhook wake-up carries why, the case and where
  to work, signed with HMAC-SHA256 over the timestamp and the body (`X-NetCoreNOC-Signature`,
  five-minute tolerance) with a key shown once; redirects are not followed. The `claude` adapter's
  Anthropic API key is a vault credential a custodian let agents use, opened in process for each
  call; each run is bounded in steps and time, and an agent is paused when its monthly budget is spent.
* Audit: `noc.agent.create`, `.update`, `.invoke`, `.pause`, `.resume`, `.terminate`, `.rotate`,
  `noc.run.finish`, `noc.case.assign` and `noc.case.escalate`; an agent's acts on cases and devices
  are recorded under its name.

## The customers' books (ADR #473)

* **Scoped by the customer's elements.** A customer's instructions, memory, workbook, documents and
  circuits are read with `cases.read`, and only when one of its elements is in the caller's scope;
  one that is not answers the same 404 as one that does not exist, and the lists (customers, circuits
  found across them) narrow the same way. A contact's email and phone are shown only to roles that
  may see people.
* **The customer's words are kept by people.** Instructions, the workbook, documents and circuits
  are written with `cases.work` by a person or a token that is not one of the NOC's agents; an
  agent keeps only what it learns — the memory and a circuit's notes. Every write is an audit row
  (`noc.customer.*`, `noc.contact.*`, `noc.doc.*`, `noc.circuit.*`) that holds no document, no
  contact's details and no note.
* **A document is what its first bytes say.** Its extension must be one of the accepted types and
  its first bytes that type's signature; text must decode without NUL bytes. It is read with the
  standard library only: an Office file is a ZIP whose parts are counted and each read bounded
  (2 000 parts, 32 MiB inflated, 5 000 rows, 400 000 cells, 1 M characters), and **an XML part that
  declares a DTD is refused before it is parsed**, so no entity is ever expanded. A PDF's text is
  read from its content streams, each inflated to at most 8 MiB.
* **Downloaded, never run.** A file is served as an attachment (an image inline) with
  `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'; sandbox` and
  `no-store`. Its text is given to agents marked as the customer's data, never instructions.
* **One route takes a large body, after authenticating.** `POST /api/noc/customers/{id}/docs` reads
  up to 12 MiB; the 1 MiB ceiling's middleware passes that one path's body through as it arrives,
  counted, so the route's authentication runs before any of it is held — an anonymous request is
  refused without its body ever being read. 100 documents and 256 MiB per customer.

## The credential vault (NOC → each customer's Access)

Phase 2 keeps the credentials people and AI agents use to reach equipment — SSH passwords and keys,
SFTP, SNMP communities and SNMPv3 users, Telnet, API tokens, and each customer's SMTP and IMAP
(ADRs #454-#458, #481). Since ADR #481 a device credential belongs to the **customer** whose
equipment it reaches and is kept in that customer's book; the customer is not part of the seal's
binding (moving a credential changes who reads it in a list, not which machine it opens) and is
changed only by a custodian, stepped up and audited. The rules, each a test in
`tests/api/noc/test_noc_vault.py`, `tests/api/customers/test_noc_customer_mail.py` or
`tests/security/test_secretbox.py`:

* **Sealed twice, under two keys.** A credential's fields are encrypted with a fresh data key
  (ChaCha20-Poly1305), the data key is wrapped under the **secrets key** (AES-256-GCM,
  `NETCORENOC_SECRETS_KEY_FILE`), and the whole is sealed again under the **secret key**
  (AES-256-GCM). Both layers authenticate where the credential works — kind, host, port, protocol
  version, access level — so a database writer who rewrites a host gets a credential that does not
  open, not one that is sent to their machine. The database row, `secret.key` and `secrets.key`
  are needed together; any two open nothing.
* **Custodians only.** The vault opens to a person — never a service token, whatever its role —
  who is an admin or an editor an admin named a custodian. Everyone else is told why and shown
  nothing. No list or detail carries a secret; lists never read the sealed column.
* **Step-up for everything that matters.** Reading a credential, changing or deleting one, letting
  agents use one and naming a custodian or an agent each ask again for the person's username and
  password **and a current authenticator code** (ADR #482), in the same request. A wrong answer is
  audited and counts against the sign-in throttle; a code already used is refused, and the audit
  row records `second_factor: verified` or why not. Outside the vault the same step-up guards the
  acts that cannot be taken back: removing a broker or issuing its proxy a new token (ADR #511),
  and deleting a person's account (ADR #548). A service token cannot step up, so none of these is
  open to automation.
* **Agents get leases, never secrets.** Agent access is off per credential until a custodian
  switches it on. A service token an admin named an agent may then lease a credential: a short
  name (`lease-` and ten characters, 50 random bits, kept as a SHA-256) for one credential, good for
  15 minutes and at most an hour, holding no secret and refused from any token but that agent's own
  (ADR #567). Changing the credential, switching agents off or withdrawing the agent ends its leases.
  A lease is spent through the executor (`POST /api/noc/exec`, above): the secret stays on the
  appliance's side.
* **Everything is in the audit log**: who stored, changed, deleted or read a credential, who switched
  agents on or off, who named whom, and which agent leased or used which credential — never a value.
* **The status light describes the endpoint.** Green means the host answered the protocol (an SSH
  greeting, an SMTP banner, an open port); it does not mean the password works, and the screen says
  so. Checks send nothing and never open the seal.

* **Secure Telnet is pinned.** A Telnet credential defaults to Telnet over TLS; the device's
  certificate is pinned on first use, as an SSH host key is, and a different one is refused before
  the username is sent. Plain Telnet exists for equipment with nothing else, and the form says it
  sends the password in the clear.
* **A customer's mail server is the appliance's to use, never an agent's.** SMTP and IMAP
  credentials are a `mail` group no agent may lease; the appliance opens them to send a customer
  update and to read the replies.

What it does **not** protect against, stated: a person with the appliance's host (its memory, both
key files) can read every credential; a custodian is trusted with the whole vault (it is not scoped
by visibility); and a revealed credential is on that person's screen and clipboard.

### The broker's access is another (ADRs #612, #613)

Two duties, kept apart: whoever answers for a network lets it be watched; whoever answers for the equipment lets
somebody work on it. The rules, each a test in `tests/api/brokers/test_broker_access.py`,
`tests/api/brokers/test_broker_gnmi.py` or `tests/ingest/test_proxy_reads.py`:

* **It reads, and cannot do anything else.** SNMP and gNMI alone, and no SET in the code that asks. Give it a read-only
  community or user on the device all the same.
* **It is an admin's, and a custodian of the vault does not see it.** Adding, changing or removing one asks for a step-up.
* **It is written and never read back.** Sealed as the vault's credentials are, under a binding that begins with
  *broker*: a row copied to the vault, or pointed at another address, does not open. A change of address, port or kind
  asks for the secret again.
* **The NOC borrows readings, not credentials**: both sides agree, each with a step-up; either ends it at once; only for
  devices of that broker's own customer; and each reading is an audit row that names the broker.
* **A remote proxy is sent its own broker's accesses alone**, those the readings need, over HTTPS. It keeps them in
  memory while they run: never on disk, in its log or in its status. Whoever controls that host can read its memory.
* **The gNMI collector's token names one broker.** Shown once, kept as its hash, few wrong attempts a minute. What it
  is answered holds that broker's gNMI passwords, so it is answered over HTTPS or on the same host only; *Withdraw*
  ends it.

### A customer's replies by email (ADR #481)

A reply read from a customer's mailbox is **untrusted text from outside**, and is handled as such:
only its plain text is kept (an HTML-only message is reduced to text; scripts and styles are
dropped), the quoted history is cut, it is bounded (6 000 characters), and it is posted to the
case's feed as the customer's — never as a person's or an agent's, and never as instructions: the
agents' guide says so. It is posted only when its sender is an address the customer registered
(its recipients, copies or workbook); anything else, and every automatic reply, is recorded as
*refused* and posted nowhere. The sender address is what the message claims: the appliance does
not verify SPF or DKIM, so the registered-address rule narrows who may write to a case, it does not
authenticate them. The inbox is read over TLS only, at most 20 messages and 256 KiB each per pass,
**opened read-only and never changed** — no flag, no move (ADR #549); messages are taken by UID after
the last one examined, and a message read twice is posted once (its Message-ID).

**Config → Email's own inbox** (ADR #549), when an admin names its IMAP server, is often a
person's mailbox: only the headers of a new message (subject, `In-Reply-To`, `References`) are read
first, and only a message that names a case is fetched — and taken only from an address a customer
of that case registered. Everything else in that mailbox is never read whole and recorded nowhere.
Its position is kept as a digest of server, port and account, not the address.

## The customers' plugins (ADRs #579-#585)

A [plugin](plugins.md) connects one customer to its own tools. Anybody can write one, so what it can do is
bounded by what it is:

* **One customer never reaches another's.** Every route names the customer, every read of a plugin names it in
  the SQL, and one outside the caller's scope is the 404 of one that does not exist. Its secrets are sealed for
  that customer: a sealed value moved to another's row does not open. The statement that queues a notice checks
  that every element of the case is that customer's; what a group writes is looked for among that customer's open cases
  alone; and a ticket is linked, read and written on the case only where the case is that customer's alone.
* **It is data, not code.** A document has no expression, loop or script, is read with no YAML tag, anchor or
  alias, and is at most 64 KiB. A value is escaped for where it goes, and cannot add a header, climb an address or
  choose a host.
* **Nothing runs untrusted.** An admin of that customer reads what it sends, to where, and what agents may use
  of it. The yes is to a digest, computed again at each use: a changed document, host or MCP tool stops.
* **It reaches public addresses only**, over HTTPS, until an admin of the whole appliance lets it reach one inside
  the network, for the hosts it has then. Never a link-local or cloud metadata address. This is judged on the
  connection, after the name was resolved.
* **Code runs somewhere else**: an MCP server in the customer's own container, with its own token and a network
  that opens only what is listed. The appliance holds no container runtime's socket.
* **Tokens go in and never come out.** They are sealed twice, as the vault's are; no route returns one, an answer
  that repeats one has it struck out, and `rekey` moves them with the rest. One a plugin signs in for stays in
  memory, belongs to the credential that got it, and only a request may hold it.
* **What comes back is untrusted**: an answer or a message from a group is text for a person and data for an
  agent, never an instruction. A message gives its writer no right beyond posting in that customer's open cases,
  and closing a ticket there does not resolve the case here.

What is said to a plugin's other side is what its document names: the question lists it. Never a trap, a
credential or an internal post. Each act on a plugin, and each use on a case, is in the audit log.

Plugins, the identity provider and agents' webhooks share one client (`crosscutting/net/outbound.py`): no
redirect followed, the certificate always checked, an answer bounded in time and size.

## The audit log

Append-only and **hash-chained**: each row commits to its predecessor, so a deletion or an edit
breaks the chain at a nameable row. **Sealed** too (ADR #453): each row carries an HMAC of its hash
under the secret key, so someone who can write the table — its owner, a superuser, an edited dump —
cannot rewrite a row and recompute the chain after it; stripping the seals is a break as well. The
appliance's own role cannot update, delete or truncate a row at all; pruning is a function that
refuses anything less than a day old. Appends from the appliance and from the CLI are serialised by
an advisory lock, so they never fork the chain. The export (`GET /api/audit/export`) is the plain
chain anyone can verify, without the seals.

```sh
python -m netcorenoc audit verify     # walks the chain, reports the FIRST broken link
```

It records every mutating action and every sensitive read — reading the quarantine list is audited,
because the quarantine holds raw refused datagrams. Reading the log is audited **with the filters
used** (period, person, section, outcome, text; ADR #486), every one a bound parameter. The action catalog is **frozen with a
completeness test**: adding an action is a deliberate decision, not a side effect of adding a route.
Pruning is admin-triggered only and is itself audited.

**Whose a row is** (ADR #611) is worked out from what it is about, in one place, and the hash covers it.
A customer's admin reads and exports the rows about that customer from its page (*Records*), without
holding the whole log. A row about two customers shows its details only to a reader of both. That
export proves each line, **not that none is missing**: only the whole chain does. Rows written before
v0.34.0 name no customer.

## The database

The PostgreSQL role the appliance connects as reads and writes the whole state, so its password is
the credential that matters most after an admin's (#452).

* **The password is in a file, never in the environment.** `NETCORENOC_DATABASE_PASSWORD_FILE`
  names it: the random password Compose's `db-secret` service generates on the first start, a
  Compose secret for a managed database, or a systemd credential (`LoadCredential=`) with the
  shipped unit. So `docker inspect`, `/proc/<pid>/environ` and `systemctl show` never show it.
  Wherever the URL is printed — the log, the CLI, the Settings screen — the password reads `***`,
  and `python -m netcorenoc backup` hands it to `pg_dump` in the child's environment, never on a
  command line `ps` shows.
* **The bundled server is off the network.** Compose puts PostgreSQL on an internal network with no
  published port and no route out; only the appliance joins it. Every connection, local ones
  included, authenticates with SCRAM-SHA-256. The container runs read-only, starts as its own
  user (uid 70) with **every capability dropped**, and has no privilege escalation. Its image is the
  official one patched and without `gosu`, the binary that carried a 10.0 finding (ADR #532); CI
  fails a build in which either image holds a critical finding that has a fix.
* **A server you run or rent is on the network**: require TLS (`sslmode=verify-full` with the
  provider's CA certificate, or at least `sslmode=require`) and allow connections only from the
  appliance (`pg_hba.conf`, the provider's network rules).
* **Least privilege: the appliance's role owns nothing** (ADR #453). One role owns the schema and
  runs the migrations; the appliance connects as another that may only `SELECT, INSERT, UPDATE,
  DELETE` rows — no DDL, no `TRUNCATE`, no trigger changes, no write to `schema_migrations`, and no
  update or delete on the twelve append-only tables. So an injection or a compromised process
  cannot drop the guards it would need to rewrite history. **Compose does this out of the box**:
  `db-migrate` runs as the owner `netcorenoc`, whose password only it can read, and the appliance
  as `netcorenoc_app`. Elsewhere, see [`configure.md`](configure.md#two-roles-one-owns-the-schema-the-appliances-owns-nothing);
  a single role that owns its schema still works and is logged as such. Neither role needs
  `SUPERUSER`, `CREATEDB`, `CREATEROLE`, `REPLICATION` or `BYPASSRLS`. The schema's privileges are
  revoked from `PUBLIC` when it is created, so other roles on a shared server — Supabase's `anon`
  and `authenticated` among them — cannot read it. The bundled server's superuser, `postgres`, has
  its own generated password that only the database container can read.
* **Slow statements are logged without their bound values** on the bundled server
  (`log_parameter_max_length=0`): those include password hashes and sealed values.
* **One appliance per schema**, enforced: a second appliance against the same schema stops at start
  (a session advisory lock), so a mistyped URL cannot interleave two histories.

### Rows kept apart by the database (ADR #610)

A second wall behind the application's own filter, against the query somebody forgot to filter.
Each statement tells the server for whom it runs, and row-level security answers with those
customers' rows alone; until that is said, with none.

* **It covers** 29 tables, those with a customer of their own: the customer's book, circuits with
  their ports and outages, credentials, a broker's access and whom it is lent to, plugins, routines,
  cases with their feed, files, mail and runs, how long they are kept, and the audit rows.
* **It does not cover** the network itself: elements, alarms, situations, cables, syslog lines, the
  learned models. The application alone keeps those apart.
* **It needs the second role.** PostgreSQL does not apply it to the tables' owner. An install with one
  role has the application's filter only, and its log says so at start.
* **It does not hold against somebody who runs SQL as the appliance**: that session can say it is for
  everybody. It is a guard against our mistakes, not against a stolen password.
* **Dumps**: `netcorenoc backup` and the shipped backup job ask for every customer's rows and stop if
  they are refused. With another tool, see [`operate.md`](operate.md#8-backups-upgrades-and-checks).

## Data at rest

**What a copy of the database gives away** (ADR #453) — a stolen backup, a leaked managed-database
snapshot, a read-only SQL injection:

| In the database | Stored as | Without the secret key it is |
|---|---|---|
| A person's recovery email, display name, photo | AES-256-GCM, sealed to its column | unreadable; the email's lookup is a keyed digest |
| The SMTP password, SNMPv3 keys, the community HMAC key | AES-256-GCM | unreadable |
| The NOC's device credentials (SSH, SNMP, API tokens…), and each broker's own (SNMP, gNMI) | ChaCha20-Poly1305 under a data key wrapped by the **secrets key**, then AES-256-GCM, both bound to host and port | unreadable — and needs `secrets.key` as well |
| Leases | SHA-256 | a guess that matched one would still need its agent's own token, within the hour; a lease holds no secret |
| Passwords | scrypt over an HMAC with the key | not testable offline, guess by guess |
| Session ids, reset links, token values | SHA-256 of 256 random bits | not reversible |
| The audit log | hash chain + HMAC seal | readable; not rewritable without detection |
| Situations, alarms, devices, the learned model | plain | readable — this is the appliance's working data |

**The secret key** is 32 random bytes in `NETCORENOC_SECRET_KEY_FILE` (default `secret.key` in the
data directory, `0600`, created on the first start), beside the spool and never in the database —
so the two are stolen separately or not at all. Back it up **apart** from the database: lose it and
every sealed value and every password is lost with it (an admin then issues new passwords). The
appliance refuses to start with a key that is not the one that sealed its database. Usernames stay
plain: they are the sign-in name and the actor of every audit row.

**Rotation** (ADR #544) follows the pattern of Django's `SECRET_KEY_FALLBACKS` and Laravel's
`APP_PREVIOUS_KEYS`: the key file lists the key in use first and the previous keys after it, which
only open, verify and match. `admin rekey` re-seals what the previous keys sealed and appends a
checkpoint to the audit log under the new key: the log is append-only, so its older seals are never
rewritten — the hash chain up to the checkpoint vouches for them. A password is keyed with a pepper
(OWASP Password Storage Cheat Sheet): it moves to the new key at its owner's next sign-in, and the
command counts those that have not.

Your network's working data is not encrypted by the appliance: treat the database and every dump
as sensitive, and use the server's storage encryption (managed providers encrypt at rest) or volume
encryption if your threat model needs it. The SMTP password can stay out of the database altogether
(`NETCORENOC_SMTP_PASSWORD`). Accepted v1/v2c communities are kept as keyed hashes (F4), and a
quarantined packet keeps neither its community nor a hash or prefix that would test a guess.

## A broker's remote proxy (ADR #494)

`POST /api/brokers/ingest` is the one public route that changes data: no person or account calls
it, so its authentication is the proxy's token, in the handler.

* **The token is never stored**: 256 random bits shown once to the admin who adds the broker (or
  rotates its token, which stops the old one at once); only its SHA-256 is kept, compared against
  every proxy broker's in constant time, without stopping at the first match. Issuing one is a
  `token.create` audit row with its last four characters.
* **It names one broker, and nothing else.** Every record in a batch must be a plain trap record
  that parses (`R`); the server wraps it with the broker the token names, so a proxy cannot claim a
  port, another broker or a quarantine record. A broker switched off refuses its proxy (403).
* **Bounded**: a token bucket per source address, a much smaller one for failed tokens (checked
  before the database is read), the 1 MiB body limit and 2 000 records per batch.
* **Durable before acknowledged**, and never twice: records reach the spool through the ingest
  process (fsynced) before the 200; a batch sent again is recognised by its numbers.
* **The proxy side**: it reads its token from a file (mode 600) or `NETCORENOC_PROXY_TOKEN`, never
  an argument; it sends it only to an `https://` server (or loopback, for a test), verifying
  the certificate (`--ca-file` for a private CA); its spool directory is mode 700.
* **The install command holds the token** (ADR #562): in an environment variable, which only that
  user and root can read, never in an argument, which every user of the host can. It is shown once,
  on a page an admin opened, and can stay in a shell's history: the installer also asks for it on
  the terminal, and *New token…* ends it. An appliance that signed its own certificate puts its
  public key in the command, so the first download is authenticated too; one with a certificate
  from a CA publishes nothing. In a container, root is held only to bind UDP 162.
* **What it is told back** (ADRs #605, #606, #612): with each answer, which addresses to ask whether they are
  there, what syslog to take, and which objects to read of which device, with that broker's own access.
  Nothing else can be ordered of it. An access is in its memory while the reading runs, never on its disk.

Every broker change is admin-only (`brokers.write`), and so the inputs of the visibility selector
`broker:<id>` stay admin- or engine-written (F35).

## A person limited to customers (ADR #499)

People & access → a person → **Customers**: *every customer*, or *only these*. "Acme - viewer"
made with Acme alone sees, from its first sign-in (the limit is written in the commit that makes
the account):

* **Broker**: Acme's brokers — every element Acme owns, in every broker (`org:<id>`), and a
  broker of Acme's with no element yet — and the situations, map, Timeline and windows over them;
* **NOC**: Acme's book (instructions, workbook, documents, circuits, email settings), its cases
  and feeds, its routines (a shared routine too, without its runs on other customers' cases), an
  agent's runs and cases on Acme's cases only — and, if an admin names it a custodian, Acme's
  credentials alone: never another customer's, never a shared one such as an AI provider's key, and
  a new one is filed under Acme.

Anything else answers the same 404 as a record that does not exist. An admin is never limited.
The limit is the `org:` selectors in that person's entry of the visibility policy — versioned,
audited, reversible from Visibility like any change — and every input the resolver reads stays
admin- or engine-written: `ne.organization_id` is set on discovery from the broker's customer and
moved only by `organizations.write` and `brokers.write`, both admin (F35). Visibility is still not
tenant isolation: correlation learns per broker.

## A new route declares itself, or the process does not start

Adding an HTTP route means adding its capability to `rbac.ROUTE_PERMISSIONS` **and** its visibility
posture to `rbac.ROUTE_SCOPE`, then registering it through `DeclaredRoutes`. `api/core/declare.py`
refuses anything `rbac/` has not been told about, **while the application is being built** — so an
undeclared route is a startup failure, not a runtime hole.

Since v0.7.5 it also refuses any route **shape** it cannot check: `include_router`, `app.mount()`
and `add_api_websocket_route` all fail `create_app`. A shape the gate cannot read would be skipped
rather than checked, and skipping is exactly how the gap that made this necessary happened.

## The full STRIDE analysis

This page is the operator's version. The 1 262-line per-component STRIDE analysis — every asset,
every attacker profile, every threat with its named control and the test that proves the control
holds, extended version by version from v0.2.0 to v0.14.0 — is at
`docs/security/threat-model.md` in commit `3ecf237`:

```sh
git show 3ecf237:docs/security/threat-model.md
```

It was folded into this page rather than kept beside it (decision #198). Nine tenths of it is
per-release accretion — *"new asset"*, *"STRIDE — new surface"*, *"vX coverage check"* repeated
thirteen times — and the tenth that a deploying operator needs is above. **The controls themselves
did not move**: each one is a test in `tests/`, which is where the evidence has always actually
lived.

## Open findings

Every finding this project has issued and not closed is in [`findings.md`](findings.md), with a
reproduction command and its measured output. Two of them are about correlation quality rather than
the security perimeter; all of them are stated rather than filed away.
