"""The API reference: one sentence and one group per route, for people writing programs (v0.30.0).

`DeclaredRoutes` puts each entry into the OpenAPI schema as the operation's `summary` and `tags`,
beside two extensions read from the authorization tables — `x-capability` and `x-scope` — so the
schema says what every route does **and** what a token needs to call it. People & access → Service
tokens draws its reference from that schema, through `GET /api/reference` (`tokens.manage`): one
source, the running appliance, and `tests/api/web/test_reference.py` fails when a route has no entry
here or an entry has no route.

Written for the reader of the reference, not of the code: what the call returns or changes, in the
console's words.
"""

from __future__ import annotations

from typing import NamedTuple

from netcorenoc.api.core.reference_circuits import CIRCUIT_REFERENCE
from netcorenoc.api.core.reference_plugins import PLUGIN_REFERENCE
from netcorenoc.api.core.reference_sso import SSO_REFERENCE


class Entry(NamedTuple):
    """A summary ending "(leads)": beyond its capability, the route answers only an admin, a person
    named a NOC lead and an agent (ADR #470); a role that holds the capability alone gets 403."""

    group: str
    summary: str


ACCOUNT, SITUATIONS, ALARMS, MONITOR = "Account", "Situations", "Alarms", "Monitoring"
ELEMENTS, CATALOGUE, MAINT, MODELS = "Network elements", "Trap catalogue", "Maintenance", "Models"
ADMIN, ACCESS, AUDIT, SETTINGS = "People", "Access policy", "Audit", "Settings"
PUBLIC = "Sign-in and recovery"
VAULT, AGENTS = "NOC — Secrets", "NOC — Agents and leases"
CASES = "NOC — Cases"
AUTOMATION = "NOC — Executor and routines"
ORG, MCP = "NOC — Organization", "NOC — MCP"
CUSTOMERS = "NOC — Customers"
BROKERS = "Brokers"

REFERENCE: dict[tuple[str, str], Entry] = {
    **{route: Entry(*said) for route, said in SSO_REFERENCE.items()},
    **{route: Entry(*said) for route, said in PLUGIN_REFERENCE.items()},
    **{route: Entry(*said) for route, said in CIRCUIT_REFERENCE.items()},
    ("POST", "/api/login"): Entry(PUBLIC, "Sign in: the password step (answers with a challenge)"),
    ("POST", "/api/login/code"): Entry(
        PUBLIC, "Second step of signing in: the authenticator code (sets a cookie)"
    ),
    ("GET", "/api/login/options"): Entry(PUBLIC, "What the sign-in screen may offer"),
    ("POST", "/api/password-reset"): Entry(PUBLIC, "Ask for a password-reset link by email"),
    ("POST", "/api/password-reset/confirm"): Entry(PUBLIC, "Set a new password from a reset link"),
    ("POST", "/api/logout"): Entry(ACCOUNT, "Sign out of this session"),
    ("GET", "/api/me"): Entry(ACCOUNT, "Who is calling: role, capabilities and visibility"),
    ("POST", "/api/password"): Entry(ACCOUNT, "Change your own password"),
    ("GET", "/api/avatars/{uid}"): Entry(ACCOUNT, "A person's photo"),
    ("GET", "/api/people/{uid}"): Entry(ACCOUNT, "A person's profile, read-only"),
    ("POST", "/api/me/avatar"): Entry(ACCOUNT, "Upload your photo (PNG, WebP or JPEG)"),
    ("DELETE", "/api/me/avatar"): Entry(ACCOUNT, "Remove your photo"),
    ("POST", "/api/me/profile"): Entry(
        ACCOUNT, "Set your display name, recovery address and Brief Summary"
    ),
    ("POST", "/api/me/recovery-codes"): Entry(ACCOUNT, "New recovery codes for your authenticator"),
    ("POST", "/api/me/two-factor/reset"): Entry(ACCOUNT, "Forget your authenticator (new phone)"),
    ("GET", "/api/stats"): Entry(MONITOR, "Counters, health and warnings for the Overview"),
    ("GET", "/api/graph"): Entry(MONITOR, "The learned network graph: elements and links"),
    ("GET", "/api/classes"): Entry(CATALOGUE, "Alarm classes seen so far"),
    ("GET", "/api/situations"): Entry(SITUATIONS, "List situations (filter by status, element)"),
    ("GET", "/api/situations/{sid}"): Entry(SITUATIONS, "One situation with its alarms"),
    ("GET", "/api/situations/{sid}/related"): Entry(
        SITUATIONS, "The situations of one status this one most likely belongs with"
    ),
    ("GET", "/api/timeline"): Entry(MONITOR, "Raises and clears over time"),
    ("GET", "/api/events"): Entry(MONITOR, "Live updates as server-sent events"),
    ("GET", "/api/entities"): Entry(ELEMENTS, "Network elements and their learned identity"),
    ("GET", "/api/entities/{ne_id}"): Entry(ELEMENTS, "One network element's learned identity"),
    ("GET", "/api/state-clears"): Entry(ELEMENTS, "Learned clear rules per alarm class"),
    ("POST", "/api/entities/{ne_id}/reset"): Entry(ELEMENTS, "Forget an element's learned key"),
    ("POST", "/api/profiles/{ne_id}/reset"): Entry(ELEMENTS, "Wipe an element's varbind evidence"),
    ("POST", "/api/situations/{sid}/feedback"): Entry(SITUATIONS, "Confirm or reject a grouping"),
    ("POST", "/api/labels"): Entry(SITUATIONS, "Name or grade an element or alarm class"),
    ("DELETE", "/api/labels/{kind}/{target_id}"): Entry(SITUATIONS, "Withdraw a name or grade"),
    ("POST", "/api/situations/{sid}/close"): Entry(SITUATIONS, "Close a situation"),
    ("POST", "/api/situations/{sid}/move"): Entry(SITUATIONS, "Move alarms to another situation"),
    ("POST", "/api/situations/{sid}/merge"): Entry(SITUATIONS, "Merge two situations"),
    ("POST", "/api/situations/{sid}/proposal"): Entry(SITUATIONS, "Accept or reject a proposal"),
    ("POST", "/api/situations/{sid}/split"): Entry(SITUATIONS, "Split alarms into a new situation"),
    ("POST", "/api/situations/{sid}/name"): Entry(SITUATIONS, "Rename a situation"),
    ("POST", "/api/situations/{sid}/promote"): Entry(SITUATIONS, "Pick up a new situation (Open)"),
    ("POST", "/api/situations/{sid}/severity"): Entry(SITUATIONS, "Set a situation's severity"),
    ("POST", "/api/alarms/{aid}/clear"): Entry(ALARMS, "Clear one alarm"),
    ("POST", "/api/alarms/clear"): Entry(ALARMS, "Clear every alarm of a situation"),
    ("POST", "/api/alarms/{aid}/outlived/ack"): Entry(ALARMS, "Acknowledge an outlived alarm"),
    ("GET", "/api/users"): Entry(ADMIN, "List accounts"),
    ("POST", "/api/users"): Entry(ADMIN, "Create an account"),
    ("POST", "/api/users/{uid}/delete"): Entry(ADMIN, "Delete an account (step-up)"),
    ("POST", "/api/users/{uid}/role"): Entry(ADMIN, "Change an account's role"),
    ("POST", "/api/users/{uid}/profile"): Entry(ADMIN, "Set a person's name and recovery address"),
    ("POST", "/api/users/{uid}/password-reset"): Entry(
        ADMIN, "Replace a person's password with a one-time one"
    ),
    ("POST", "/api/users/{uid}/two-factor/reset"): Entry(
        ADMIN, "Forget a person's authenticator; they enrol again"
    ),
    ("POST", "/api/users/{uid}/avatar"): Entry(ADMIN, "Upload a person's photo"),
    ("DELETE", "/api/users/{uid}/avatar"): Entry(ADMIN, "Remove a person's photo"),
    ("GET", "/api/tokens"): Entry(ADMIN, "List service tokens"),
    ("GET", "/api/reference"): Entry(ADMIN, "This reference: the schema, with capabilities"),
    ("GET", "/api/openapi.json"): Entry(ACCOUNT, "The OpenAPI schema, for code generators"),
    ("POST", "/api/tokens"): Entry(ADMIN, "Create a service token (the value is shown once)"),
    ("DELETE", "/api/tokens/{tid}"): Entry(ADMIN, "Revoke a service token"),
    ("GET", "/api/rbac"): Entry(ACCESS, "The capability policy and what each role holds"),
    ("POST", "/api/rbac"): Entry(ACCESS, "Apply, restore or clear the capability policy"),
    ("POST", "/api/rbac/subject"): Entry(ACCESS, "Narrow one role, person or token"),
    ("GET", "/api/scope"): Entry(ACCESS, "The visibility policy and what each role sees"),
    ("POST", "/api/scope"): Entry(ACCESS, "Apply, restore or clear the visibility policy"),
    ("POST", "/api/scope/subject"): Entry(ACCESS, "Set which customers one person serves"),
    ("GET", "/api/config"): Entry(SETTINGS, "Live configuration and where each value comes from"),
    ("POST", "/api/config"): Entry(SETTINGS, "Set the trap allowlist and operational retention"),
    ("GET", "/api/dataset/retention"): Entry(SETTINGS, "The feedback dataset's retention tiers"),
    ("POST", "/api/dataset/retention"): Entry(SETTINGS, "Preview or apply a retention change"),
    ("GET", "/api/snmp"): Entry(SETTINGS, "What the trap receiver accepts: versions, users"),
    ("POST", "/api/snmp"): Entry(SETTINGS, "Set SNMP versions, communities and SNMPv3 users"),
    ("GET", "/api/email"): Entry(SETTINGS, "The SMTP server used for recovery email"),
    ("POST", "/api/email"): Entry(SETTINGS, "Configure the SMTP server"),
    ("POST", "/api/email/test"): Entry(SETTINGS, "Send a test email"),
    ("GET", "/api/availability"): Entry(
        SETTINGS, "Availability checks, failover, backups, drills and outside probes"
    ),
    ("POST", "/api/availability/act"): Entry(
        SETTINGS, "Take a backup now, or rehearse a restore (a check's fix button)"
    ),
    ("POST", "/api/availability/thresholds"): Entry(SETTINGS, "Set the availability thresholds"),
    ("POST", "/api/availability/records"): Entry(
        SETTINGS, "Record a backup, restore drill or key check run outside"
    ),
    ("POST", "/api/availability/handover"): Entry(
        SETTINGS, "Stop this leader so that its waiting standby leads (step-up)"
    ),
    ("POST", "/api/availability/resources"): Entry(
        SETTINGS, "Save the size every appliance pod is resized to in place (step-up)"
    ),
    ("GET", "/api/scorer"): Entry(MODELS, "The link scorer's parameters and history"),
    ("GET", "/api/correlation"): Entry(MODELS, "How the running scorer is behaving"),
    ("GET", "/api/models"): Entry(MODELS, "Model learning progress and evidence floors"),
    ("POST", "/api/models/register"): Entry(MODELS, "Register one of this appliance's fits"),
    ("POST", "/api/scorer/preview"): Entry(MODELS, "Preview a scorer change on recent alarms"),
    ("POST", "/api/scorer"): Entry(MODELS, "Change the scorer's parameters"),
    ("POST", "/api/scorer/rollback"): Entry(MODELS, "Roll the scorer back to a version"),
    ("GET", "/api/promotion"): Entry(MODELS, "Proposed and refused promotions"),
    ("POST", "/api/promotion"): Entry(MODELS, "Propose a promotion"),
    ("GET", "/api/decider"): Entry(MODELS, "Which model decides links, and why"),
    ("POST", "/api/decider"): Entry(MODELS, "Pin a model, or hand the choice to the judge"),
    ("GET", "/api/autonomy"): Entry(MODELS, "Autonomy's grades and state"),
    ("GET", "/api/autonomy/decisions"): Entry(MODELS, "What autonomy did, act by act"),
    ("POST", "/api/autonomy"): Entry(MODELS, "Switch autonomy grades on or off"),
    ("POST", "/api/autonomy/stop"): Entry(MODELS, "Stop autonomy now (the kill switch)"),
    ("GET", "/api/search"): Entry(MODELS, "The site-training search and its trials"),
    ("POST", "/api/search"): Entry(MODELS, "Start a site-training search"),
    ("POST", "/api/search/stop"): Entry(MODELS, "Stop the running search"),
    ("GET", "/api/judge"): Entry(MODELS, "The judge: the league, ranked on this site's labels"),
    ("GET", "/api/quarantine"): Entry(AUDIT, "Datagrams the receiver refused, and why"),
    ("GET", "/api/quarantine/summary"): Entry(AUDIT, "Refused datagrams by source and reason"),
    ("GET", "/api/audit"): Entry(AUDIT, "The audit log, by period, person, section and outcome"),
    ("GET", "/api/audit/facets"): Entry(AUDIT, "Who and what the audit log holds, as counts"),
    ("GET", "/api/audit/export"): Entry(AUDIT, "Export the audit log as JSON lines"),
    ("POST", "/api/audit/prune"): Entry(AUDIT, "Prune audit rows past retention"),
    ("GET", "/api/maintenance-windows"): Entry(MAINT, "List maintenance windows"),
    ("POST", "/api/maintenance-windows/preview"): Entry(MAINT, "Dry-run a window: what it covers"),
    ("POST", "/api/maintenance-windows"): Entry(MAINT, "Plan a maintenance window"),
    ("GET", "/api/maintenance-windows/{wid}"): Entry(MAINT, "One maintenance window"),
    ("POST", "/api/maintenance-windows/{wid}"): Entry(MAINT, "Edit a maintenance window"),
    ("POST", "/api/maintenance-windows/{wid}/confirm"): Entry(MAINT, "Confirm a long window"),
    ("POST", "/api/maintenance-windows/{wid}/cancel"): Entry(MAINT, "Cancel a planned window"),
    ("POST", "/api/maintenance-windows/{wid}/end"): Entry(MAINT, "End a running window now"),
    ("POST", "/api/maintenance-windows/{wid}/extend"): Entry(MAINT, "Extend a running window"),
    ("GET", "/api/organizations"): Entry(MAINT, "List organizations (providers)"),
    ("POST", "/api/organizations"): Entry(MAINT, "Create an organization"),
    ("POST", "/api/organizations/{organization_id}/name"): Entry(MAINT, "Rename a customer"),
    ("POST", "/api/mail/oauth/start"): Entry(SETTINGS, "Start a Microsoft sign-in for a mailbox"),
    ("POST", "/api/mail/oauth/poll"): Entry(
        SETTINGS, "Ask whether a Microsoft sign-in was approved"
    ),
    ("POST", "/api/entities/{ne_id}/organization"): Entry(MAINT, "Assign an element's provider"),
    ("GET", "/api/brokers"): Entry(BROKERS, "List the brokers (monitored networks) you can see"),
    ("GET", "/api/brokers/{broker_id}"): Entry(BROKERS, "One broker and how its traps arrive"),
    ("POST", "/api/brokers"): Entry(BROKERS, "Add a broker: own port, remote proxy or ranges"),
    ("POST", "/api/brokers/{broker_id}"): Entry(BROKERS, "Change a broker or switch it off"),
    ("POST", "/api/brokers/{broker_id}/token"): Entry(BROKERS, "Issue a new proxy token (once)"),
    ("POST", "/api/brokers/{broker_id}/delete"): Entry(
        BROKERS, "Remove a broker that received nothing (step-up)"
    ),
    ("GET", "/api/brokers/{broker_id}/snmp"): Entry(
        BROKERS, "A broker's SNMP policy, or the default"
    ),
    ("POST", "/api/brokers/{broker_id}/snmp"): Entry(BROKERS, "Give a broker its own SNMP policy"),
    ("POST", "/api/brokers/{broker_id}/snmp/follow"): Entry(
        BROKERS, "A broker follows the default SNMP policy again"
    ),
    ("GET", "/api/brokers/{broker_id}/availability"): Entry(
        BROKERS, "A broker's intake, silence alert and the appliance's checks"
    ),
    ("POST", "/api/brokers/{broker_id}/availability"): Entry(
        BROKERS, "Set when a broker's silence raises a warning"
    ),
    ("POST", "/api/elements/{ne_id}/broker"): Entry(BROKERS, "Move an element to another broker"),
    ("POST", "/api/brokers/ingest"): Entry(BROKERS, "A remote proxy's batch of traps"),
    ("GET", "/api/timezones"): Entry(MAINT, "Time zones this appliance can resolve"),
    ("GET", "/api/resources"): Entry(MONITOR, "Host CPU, memory, storage and queue over time"),
    ("GET", "/api/metrics"): Entry(
        MONITOR, "Prometheus metrics: pipeline, spool, database, checks"
    ),
    ("GET", "/api/activity/severity"): Entry(MONITOR, "Alarm activity by severity over time"),
    ("GET", "/api/activity/lanes"): Entry(MONITOR, "Alarm activity per element over time"),
    ("GET", "/api/activity/groups"): Entry(MONITOR, "Raises and clears grouped by class"),
    ("GET", "/api/activity/active"): Entry(MONITOR, "Active alarms over time"),
    ("GET", "/api/activity/top"): Entry(MONITOR, "The busiest elements over time"),
    ("GET", "/api/inventory"): Entry(ELEMENTS, "The inventory: every element and its state"),
    ("GET", "/api/elements/{ne_id}/components"): Entry(ELEMENTS, "An element's learned components"),
    ("GET", "/api/elements/{ne_id}"): Entry(ELEMENTS, "One element, for the graph's panel"),
    ("GET", "/api/notices"): Entry(MONITOR, "Warnings, with your snoozes"),
    ("POST", "/api/notices/snooze"): Entry(MONITOR, "Snooze a warning for yourself"),
    ("DELETE", "/api/notices/snooze/{digest}"): Entry(MONITOR, "Remove a snooze"),
    ("GET", "/api/me/mentions"): Entry(MONITOR, "Where you were mentioned on a case"),
    ("POST", "/api/me/mentions/read"): Entry(MONITOR, "Mark your mentions read"),
    ("GET", "/api/catalogue"): Entry(CATALOGUE, "Trap OIDs by name and severity"),
    ("GET", "/api/catalogue/tree"): Entry(CATALOGUE, "The OID tree under a node"),
    ("GET", "/api/catalogue/rules"): Entry(CATALOGUE, "Declared and imported trap rules"),
    ("POST", "/api/catalogue/rules"): Entry(CATALOGUE, "Name or grade a trap OID or branch"),
    ("DELETE", "/api/catalogue/rules/{rule_id}"): Entry(CATALOGUE, "Withdraw a trap rule"),
    ("POST", "/api/catalogue/import"): Entry(CATALOGUE, "Import a trap list"),
    ("DELETE", "/api/catalogue/imported"): Entry(CATALOGUE, "Undo every imported rule"),
    ("GET", "/api/noc/secrets"): Entry(VAULT, "The credential vault: metadata and status lights"),
    ("POST", "/api/noc/secrets"): Entry(VAULT, "Store a device credential (custodians)"),
    ("GET", "/api/noc/secrets/{secret_id}"): Entry(VAULT, "One credential, its checks and history"),
    ("POST", "/api/noc/secrets/{secret_id}"): Entry(VAULT, "Change a credential (step-up)"),
    ("POST", "/api/noc/secrets/{secret_id}/delete"): Entry(VAULT, "Delete a credential (step-up)"),
    ("POST", "/api/noc/secrets/{secret_id}/reveal"): Entry(VAULT, "Show a credential (step-up)"),
    ("POST", "/api/noc/secrets/{secret_id}/agents"): Entry(VAULT, "Switch agent access on or off"),
    ("POST", "/api/noc/secrets/{secret_id}/check"): Entry(VAULT, "Check a credential's endpoint"),
    ("POST", "/api/noc/secrets/{secret_id}/models"): Entry(VAULT, "Models an AI key may use"),
    ("POST", "/api/noc/secrets/{secret_id}/try"): Entry(VAULT, "Try a model: answers, calls tools"),
    ("GET", "/api/noc/providers/ollama/detect"): Entry(VAULT, "Find a local Ollama"),
    ("GET", "/api/noc/grants"): Entry(VAULT, "Custodians, leads and agents"),
    ("POST", "/api/noc/grants"): Entry(VAULT, "Name or withdraw a custodian, a lead or an agent"),
    ("GET", "/api/noc/access"): Entry(VAULT, "What you hold in the NOC: custodian, lead, agent"),
    ("GET", "/api/noc/agent"): Entry(AGENTS, "For an agent: credentials it may lease, its leases"),
    ("POST", "/api/noc/secrets/{secret_id}/lease"): Entry(AGENTS, "Lease a credential (agents)"),
    ("POST", "/api/noc/leases/introspect"): Entry(AGENTS, "Is a lease active, and for what"),
    ("POST", "/api/noc/leases/{lease_id}/revoke"): Entry(AGENTS, "End a lease"),
    ("GET", "/api/noc/cases"): Entry(CASES, "The NOC queue and the cases in each status"),
    ("GET", "/api/noc/cases/kpis"): Entry(CASES, "Take and documentation times (leads)"),
    ("GET", "/api/noc/overview"): Entry(CASES, "The NOC now: queue, working, pending by tier"),
    ("GET", "/api/noc/cases/{sid}"): Entry(CASES, "One case: customer update, clocks, cycles"),
    ("POST", "/api/noc/cases/{sid}"): Entry(CASES, "Edit a case's customer update"),
    ("GET", "/api/noc/customers/{customer_id}/mail"): Entry(
        CUSTOMERS, "A customer's email: recipients, mailbox, messages"
    ),
    ("POST", "/api/noc/customers/{customer_id}/mail"): Entry(
        CUSTOMERS, "Set whom the customer update is emailed to"
    ),
    ("POST", "/api/noc/customers/{customer_id}/mail/test"): Entry(
        CUSTOMERS, "Send a test email to a customer's recipients"
    ),
    ("POST", "/api/noc/customers/{customer_id}/mail/try"): Entry(
        CUSTOMERS, "Try a customer's mailbox before saving it"
    ),
    ("POST", "/api/noc/customers/{customer_id}/mail/account"): Entry(
        CUSTOMERS, "Keep a customer's mailbox: its login in the vault"
    ),
    ("POST", "/api/noc/cases/{sid}/open"): Entry(
        CASES, "Start working an open situation: open its case"
    ),
    ("POST", "/api/noc/cases/{sid}/take"): Entry(CASES, "Take a case: it becomes yours, Working"),
    ("POST", "/api/noc/cases/{sid}/release"): Entry(CASES, "Put your case back in the NOC queue"),
    ("POST", "/api/noc/cases/{sid}/status"): Entry(CASES, "Set your case pending until its update"),
    ("POST", "/api/noc/cases/{sid}/resolve"): Entry(
        CASES, "Resolve your case; closes its situation"
    ),
    ("GET", "/api/noc/cases/{sid}/feed"): Entry(CASES, "A case's feed, as far as you may read it"),
    ("POST", "/api/noc/cases/{sid}/feed"): Entry(CASES, "Post on a case's feed"),
    ("GET", "/api/noc/cases/{sid}/files"): Entry(CASES, "A case's files, without their bytes"),
    ("POST", "/api/noc/cases/{sid}/files"): Entry(CASES, "Attach a file: the body is the file"),
    ("GET", "/api/noc/cases/{sid}/files/{file_id}"): Entry(CASES, "Download a file of the case"),
    ("GET", "/api/noc/cases/{sid}/files/{file_id}/text"): Entry(
        CASES, "Some lines of a text, or those that hold a phrase"
    ),
    ("GET", "/api/noc/cases/{sid}/files/{file_id}/changes"): Entry(
        CASES, "What changed since the same file came last"
    ),
    ("POST", "/api/noc/cases/{sid}/files/{file_id}/remove"): Entry(
        CASES, "Take a file out; its bytes are erased"
    ),
    ("GET", "/api/noc/cases/{sid}/files/{file_id}/trace"): Entry(
        CASES, "An OTDR trace as its curve and events"
    ),
    ("GET", "/api/noc/cases/{sid}/readings"): Entry(
        CASES, "The newest of each number read, with its limits"
    ),
    ("POST", "/api/noc/cases/{sid}/customer-update"): Entry(
        CASES, "Send the customer update to the customer"
    ),
    ("POST", "/api/noc/cases/{sid}/email"): Entry(CASES, "Email the customer, or reply"),
    ("GET", "/api/noc/cases/{sid}/email/draft"): Entry(CASES, "What a reply or an email starts as"),
    ("GET", "/api/noc/people"): Entry(CASES, "People a specified post may name"),
    ("GET", "/api/noc/cases/{sid}/mentionable"): Entry(CASES, "Who a post may mention"),
    ("POST", "/api/noc/exec"): Entry(AUTOMATION, "Act on a device with a lease (read only)"),
    ("POST", "/api/noc/secrets/{secret_id}/hostkey"): Entry(VAULT, "Forget a pinned host key"),
    ("GET", "/api/noc/playbooks"): Entry(
        AUTOMATION, "Routines: customer, tier, match, runs (leads)"
    ),
    ("POST", "/api/noc/playbooks"): Entry(AUTOMATION, "Store a routine (read-only steps)"),
    ("GET", "/api/noc/playbooks/{playbook_id}"): Entry(
        AUTOMATION, "One routine, tree and runs (leads)"
    ),
    ("GET", "/api/noc/playbooks/{playbook_id}/versions/{version}"): Entry(
        AUTOMATION, "An earlier version of a routine"
    ),
    ("POST", "/api/noc/playbooks/{playbook_id}"): Entry(AUTOMATION, "Replace a routine's tree"),
    ("POST", "/api/noc/playbooks/{playbook_id}/enabled"): Entry(AUTOMATION, "Switch it on or off"),
    ("POST", "/api/noc/playbooks/{playbook_id}/run"): Entry(
        AUTOMATION, "Run a routine, on a case or with its inputs, and report"
    ),
    ("GET", "/api/noc/playbooks/guide"): Entry(
        AUTOMATION, "How to write a routine, with examples (leads)"
    ),
    ("POST", "/api/noc/playbooks/check"): Entry(AUTOMATION, "Check a routine; nothing stored"),
    # ADRs #465-#467: the NOC's agents, their runs, routing a case, and the MCP endpoint.
    ("GET", "/api/noc/agents"): Entry(ORG, "The NOC's agents and who reports to whom"),
    ("POST", "/api/noc/agents"): Entry(ORG, "Hire an agent (its key is shown once)"),
    ("GET", "/api/noc/agents/me"): Entry(ORG, "Who you are as an agent: instructions, cases, run"),
    ("GET", "/api/noc/agents/{agent_id}"): Entry(ORG, "One agent: settings, runs, cases, activity"),
    ("POST", "/api/noc/agents/{agent_id}"): Entry(ORG, "Change an agent's settings"),
    ("POST", "/api/noc/agents/{agent_id}/invoke"): Entry(ORG, "Wake an agent now"),
    ("POST", "/api/noc/agents/{agent_id}/pause"): Entry(
        ORG, "Pause an agent (its key opens nothing)"
    ),
    ("POST", "/api/noc/agents/{agent_id}/resume"): Entry(ORG, "Let a paused agent work again"),
    ("POST", "/api/noc/agents/{agent_id}/terminate"): Entry(ORG, "Retire an agent for good"),
    ("POST", "/api/noc/agents/{agent_id}/key"): Entry(ORG, "Give an agent a new key"),
    ("GET", "/api/noc/runs/{run_id}"): Entry(ORG, "One run of an agent, step by step"),
    ("POST", "/api/noc/runs/{run_id}/finish"): Entry(ORG, "Report your run finished"),
    ("POST", "/api/noc/cases/{sid}/assign"): Entry(CASES, "Route a case to an agent or the people"),
    ("POST", "/api/noc/cases/{sid}/escalate"): Entry(CASES, "Escalate a case to the next tier"),
    ("POST", "/api/mcp"): Entry(MCP, "The MCP endpoint: tools for AI agents (JSON-RPC)"),
    # ADR #473: the customers' books.
    ("GET", "/api/noc/customers"): Entry(
        CUSTOMERS, "The customers the NOC serves, and their books"
    ),
    ("GET", "/api/noc/customers/{customer_id}"): Entry(
        CUSTOMERS, "A customer's instructions, memory, workbook, docs"
    ),
    ("POST", "/api/noc/customers/{customer_id}"): Entry(
        CUSTOMERS, "Replace a customer's instructions (people)"
    ),
    ("POST", "/api/noc/customers/{customer_id}/memory"): Entry(
        CUSTOMERS, "Add to or condense the NOC's memory of it"
    ),
    ("POST", "/api/noc/customers/{customer_id}/release"): Entry(
        CUSTOMERS, "Open or close one contact, document or circuit to agents"
    ),
    ("POST", "/api/noc/customers/{customer_id}/contacts"): Entry(
        CUSTOMERS, "Add a contact to a customer's workbook"
    ),
    ("POST", "/api/noc/customers/{customer_id}/contacts/{contact_id}"): Entry(
        CUSTOMERS, "Replace a workbook contact"
    ),
    ("POST", "/api/noc/customers/{customer_id}/contacts/{contact_id}/delete"): Entry(
        CUSTOMERS, "Remove a workbook contact"
    ),
    ("POST", "/api/noc/customers/{customer_id}/end"): Entry(
        CUSTOMERS, "Stop serving a customer: delete its book, keep its history"
    ),
    ("POST", "/api/noc/customers/{customer_id}/docs"): Entry(
        CUSTOMERS, "Upload a customer's document (the body)"
    ),
    ("GET", "/api/noc/customers/{customer_id}/docs/{doc_id}"): Entry(
        CUSTOMERS, "A document and its text, page by page"
    ),
    ("GET", "/api/noc/customers/{customer_id}/docs/{doc_id}/file"): Entry(
        CUSTOMERS, "Download a document's file"
    ),
    ("POST", "/api/noc/customers/{customer_id}/docs/{doc_id}/delete"): Entry(
        CUSTOMERS, "Remove a customer's document"
    ),
}
