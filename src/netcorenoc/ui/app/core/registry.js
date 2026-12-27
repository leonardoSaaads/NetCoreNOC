/* **The view table.** One list, read by the router (to authorise) and by the sidebar (to offer).
 *
 * ## Why one table and not two
 *
 * v0.12.0 had `TABS` for navigation and `prunePanels` for the DOM, and their agreeing was a
 * convention nothing enforced. `tests/ui/test_security_ui.py` guarded it by parsing the source text
 * of `TABS`, which v0.12.0's Phase 0 measured as unable to fail for the thing it guarded. Here
 * the sidebar renders `reachableViews(capabilities)` and the router calls `resolve()`, and both
 * read the `capability` field on the same object. There is nothing for them to disagree about.
 *
 * ## Every `capability` here names a capability the SERVER enforces
 *
 * Not a role, not a rank, not a UI-local notion of "admin screen". `tests/ui/test_ui_invariants.py`
 * checks each entry against `rbac.PERMISSIONS`, and checks by EXECUTION that a view which reads a
 * route does not declare a weaker capability than the route requires. A view gated on something
 * `rbac` has never heard of is a bug this table cannot hide.
 *
 * ## Nothing here is a placeholder
 *
 * Every entry renders a screen backed by a route that exists today. There is no *Diagnose*, no
 * *Escalate*, no greyed-out *Troubleshooting* (draft §2, §11.7). Adding Phase 2's group was
 * adding entries to this list and a heading to `sidebar.GROUPS` — which is precisely the
 * obligation §2 said v0.13.0 owed the future, and precisely the whole of it.
 *
 * ## Three planes: the Broker, the NOC and Config (ADRs #454, #590)
 *
 * `plane` says which part of the product a screen belongs to. The **Broker** (every screen without
 * a `plane`) receives traps, correlates them and keeps the inventory. The **NOC** works the
 * situations that reach the operations centre. **Config** is what is set, for both: people, the
 * vault's custody, the appliance, the AI providers, and the records of what was done. The top bar
 * switches between them (`plane.js`) and the sidebar shows one at a time; the router and the
 * sidebar read this one table, so a plane cannot offer what the router would refuse. A screen that
 * is nobody's in particular — your account, a colleague's profile — is `"any"`: it opens in the
 * plane you were in.
 */

import { Overview } from "../views/broker/overview/overview.js";
import { Situations } from "../views/broker/situations/situations.js";
import { Classes } from "../views/broker/network/classes.js";
import { Maintenance } from "../views/broker/maintenance/maintenance.js";
import { Access } from "../views/admin/people/access.js";
import { html } from "./dom.js";
import { Settings } from "../views/admin/settings/settings.js";
import { settingHeading } from "../views/admin/settings/sections.js";
import { Quarantine } from "../views/broker/network/quarantine.js";
import { Audit } from "../views/admin/audit/audit.js";
import { Account } from "../views/admin/account/account.js";
import { Profile } from "../views/admin/account/profile.js";
import { Secrets } from "../views/noc/secrets/secrets.js";
import { Cases } from "../views/noc/cases/cases.js";
import { NocOverview } from "../views/noc/overview/nocoverview.js";
import { NocKpis } from "../views/noc/overview/nockpis.js";
import { Routines, PlaybooksAlias } from "../views/noc/routines/routines.js";
import { Agents } from "../views/noc/agents/agents.js";
import { Providers } from "../views/noc/agents/providers.js";
import { Org } from "../views/noc/agents/org.js";
import { Customers } from "../views/noc/customers/customers.js";
import { GraphView } from "../views/broker/network/graph.js";
import { Timeline } from "../views/broker/network/timeline.js";
import { Entities } from "../views/broker/network/entities.js";
import { Promotion } from "../views/broker/learning/promotion.js";
import { Brokers, brokerAlias, brokerHeading } from "../views/broker/brokers/brokers.js";
import { OverviewBroker } from "../views/broker/brokers/brokerpick.js";

/**
 * `id`         the URL fragment and the DOM's `data-view`
 * `capability` what the server requires for the route this view reads; a list when several
 * `group`      which sidebar group, or null for the item above the first heading
 * `navLabel`   what the sidebar calls it, when not its `label` (the heading keeps `label`)
 * `hidden`     reachable by address but not offered in navigation (the account screen)
 * `plane`      "noc", "config" or "any"; absent is the Broker (see `PLANES`)
 * `icon`       the name of a mark in `icons.js`, drawn beside the label. Never the only signal:
 *              every call site renders it `aria-hidden` next to the text label
 * `heading`    `(params) => {title, summary}` when a screen's heading depends on its address
 * `record`     one of the things it lists has a page with a head of its own (`#/cases/12`): there the
 *              screen's heading is kept for screen readers and not drawn twice (ADR #591)
 * `aside`      a control drawn at the heading's right (the Overview's broker, ADR #496)
 *
 * **ADR #494: the screens that show one network live inside its broker** (`#/brokers/{id}/...`).
 * Their old addresses stay, hidden, and open the same screen inside the broker they belong to.
 */
export const VIEWS = [
  {
    id: "overview", label: "Overview", icon: "overview", group: null,
    capability: "stats.read", component: Overview, aside: OverviewBroker,
    summary: "What is happening now, shaped by what your role can act on.",
  },

  /* ---------- Operations: what is broken now ---------- */
  {
    id: "situations", label: "Situations", icon: "situations", group: "operations",
    capability: "situations.read", component: Situations, countNoun: "open situations",
    summary: "Correlated groups of alarms, and why each alarm was grouped.",
  },
  {
    id: "graph", label: "Network graph", icon: "graph", group: null, hidden: true,
    capability: "graph.read", component: brokerAlias(GraphView, "graph"),
    summary: "Learned affinity between network elements.",
  },
  {
    id: "timeline", label: "Timeline", icon: "timeline", group: null, hidden: true,
    capability: "timeline.read", component: brokerAlias(Timeline, "timeline"),
    summary: "Raises and clears over time, per device.",
  },
  {
    id: "entities", label: "Entities", icon: "entities", group: null, hidden: true,
    capability: "entities.read", component: brokerAlias(Entities, "entities"),
    summary: "Every network element: its alarms, its components, and where it stands.",
  },
  {
    // v0.22.0 (item 16): named for what it holds — trap OIDs, their names and severities, whole
    // vendor branches and imported lists — not "Alarm classes". The address stays `#/classes`.
    id: "classes", label: "Trap catalogue", icon: "classes", group: "operations",
    capability: "classes.read", component: Classes,
    summary: "Trap OIDs by name and severity.",
  },
  {
    // v0.21.0. `mw.read` is `viewer` and that is prime directive 4 rather than a convenience: a
    // viewer who cannot see that planned work exists reads a quiet estate as a healthy one. The
    // screen offers the form only where `mw.write` is held, which `can()` decides on the control.
    id: "maintenance", label: "Maintenance", icon: "maintenance", group: "operations",
    capability: "mw.read", component: Maintenance,
    summary: "Planned work: what is scheduled, what is running, and what it still collects.",
  },

  /* ---------- Brokers: each monitored network, on its own (ADR #494) ---------- */
  {
    // The sidebar lists each broker below this entry and, under the one open, its five screens.
    id: "brokers", label: "Brokers", icon: "network", group: "brokers", navLabel: "All brokers",
    capability: "brokers.read", component: Brokers, heading: brokerHeading,
    summary: "The networks this appliance monitors — each correlates, maps and learns on its own.",
  },
  {
    // ADR #484: Labelling and Corpus are one screen; ADR #495: it is each broker's own now, and
    // these addresses open it inside the broker they belong to.
    id: "learning", label: "Learning", icon: "labelling", group: null, hidden: true,
    capability: ["situations.read", "feedback.write"], component: brokerAlias(null, "learning", {}, true),
    summary: "What waits for your judgement, and what the models learn from it.",
  },
  {
    id: "labelling", label: "Learning", icon: "labelling", group: null, hidden: true,
    capability: ["situations.read", "feedback.write"],
    component: brokerAlias(null, "learning", {}, true),
    summary: "What waits for your judgement, and what the models learn from it.",
  },
  {
    id: "corpus", label: "Learning", icon: "corpus", group: null, hidden: true,
    capability: ["situations.read", "config.read"], component: brokerAlias(null, "learning", { view: "corpus" }, true),
    summary: "What waits for your judgement, and what the models learn from it.",
  },
  {
    id: "promotion", label: "Judge & promotion", icon: "promotion", group: null, hidden: true,
    // Both reads, because the screen issues both on mount — the rule the Governance entry states.
    capability: ["promotion.read", "correlation.read", "model.read"],
    component: brokerAlias(Promotion, "learning", { view: "league" }),
    summary: "How good the model deciding links is, measured, and what the site's labels say.",
  },

  /* ---------- Config: what is set, for the Broker and the NOC alike (ADR #590) ---------- */
  {
    // v0.25.0 (ADR #403): Users, Service tokens and Governance, as the tabs of one screen. Mounting
    // reads the accounts; every other tab reads only when opened, and only if the session may.
    id: "access", label: "People & access", icon: "users", group: "who", plane: "config",
    capability: "users.manage", component: Access,
    summary: "Who can sign in, what each person and program may do, and what they see.",
  },
  {
    // ADRs #454-#458. `secrets.read` is editor, and the screen still opens the vault only for a
    // custodian — an admin, or an editor an admin named; anyone else is told why, and offered
    // nothing. Every write below it is gated in the screen on its own capability.
    id: "secrets", label: "Vault access", icon: "vault", group: "who", plane: "config",
    capability: "secrets.read", component: Secrets,
    summary: "Who holds the vault, and the credentials no customer owns yet.",
  },
  {
    // The sidebar lists its other sections below this entry (`settings/sections.js`).
    id: "settings", label: "Settings", icon: "settings", group: "appliance", plane: "config",
    navLabel: "General", capability: "config.read", component: Settings, heading: settingHeading,
  },
  {
    // ADRs #471, #590: what the agents think with. The screen opens for the vault's custodians.
    id: "providers", label: "AI providers", icon: "sparkle", group: "ai", plane: "config",
    capability: ["agents.read", "secrets.read"], component: Providers,
    summary: "The keys the NOC's agents think with.",
  },
  {
    id: "audit", label: "Audit log", icon: "audit", group: "records", plane: "config",
    capability: "audit.read", component: Audit,
    summary: "The hash-chained record of every change, and its verification state.",
  },
  {
    id: "quarantine", label: "Quarantine", icon: "quarantine", group: "records", plane: "config",
    capability: "quarantine.read", component: Quarantine,
    summary: "Datagrams the parser refused. Reading this list is audited.",
  },

  /* ---------- NOC (phase 2): the work, the agents, and the NOC itself (ADR #468) ---------- */
  {
    // ADR #470: the NOC at a glance — queue, working and pending, by tier and priority. First in
    // the NOC plane: it is where the switch lands, as the Broker's Overview is the Broker's.
    id: "noc", label: "Overview", icon: "dashboard", group: "work", plane: "noc",
    capability: "cases.read", component: NocOverview,
    summary: "The NOC now: what waits, what is worked and what is pending — by tier and priority.",
  },
  {
    // ADRs #459-#461. Every principal who may read a situation may read its case and post on its
    // feed; taking and working one is `cases.work`, offered in the screen from the server's
    // `actions`.
    id: "cases", label: "Cases", icon: "cases", group: "work", plane: "noc",
    capability: "cases.read", component: Cases, record: true,
    summary: "The NOC queue: situations to take, work, wait on, and resolve — with their clocks.",
  },
  {
    id: "kpis", label: "KPIs", icon: "kpi", group: "work", plane: "noc",
    capability: "cases.read", component: NocKpis,
    summary: "How fast the NOC takes a case, documents it and restores service, against targets.",
  },
  {
    // ADRs #463, #492: each customer's troubleshooting, by tier; agents run one in a single call.
    id: "routines", label: "Routines", icon: "playbook", group: "work", plane: "noc",
    capability: "playbooks.read", component: Routines,
    summary: "Each customer's troubleshooting, by tier: agents run one in a single call.",
  },
  {
    // `#/playbooks`, the screen's old name, kept for links and bookmarks.
    id: "playbooks", label: "Routines", icon: "playbook", group: null, hidden: true, plane: "noc",
    capability: "playbooks.read", component: PlaybooksAlias,
  },
  {
    // ADR #473: the customers the NOC serves. The sidebar lists each one below this entry and,
    // under the one open, the four parts of its book; `#/customers/{id}/{part}` opens a part.
    id: "customers", label: "Customers", icon: "building", group: "customers", plane: "noc",
    navLabel: "All customers", capability: "cases.read", component: Customers, record: true,
    summary: "Each customer's instructions, work contacts, documents and circuits — what agents read first.",
  },
  {
    // ADRs #465, #468: Paperclip's agents page. The sidebar lists each agent below this entry;
    // `#/agents/{id}` is one agent's page — its runs, cases, instructions and settings.
    id: "agents", label: "Agents", icon: "bot", group: "agents", plane: "noc", navLabel: "All agents",
    capability: "agents.read", component: Agents, record: true,
    summary: "The NOC's AI agents: what each is doing, what it costs, and how it is set up.",
  },
  {
    // ADRs #465, #468: Paperclip's company is the NOC — who reports to whom, under the people.
    id: "org", label: "Organization", icon: "org", group: "noc", plane: "noc",
    capability: "agents.read", component: Org,
    summary: "Who reports to whom: the NOC team at the top, then each agent and its tier.",
  },

  /* ---------- reachable by address, not offered in navigation ---------- */
  {
    id: "account", label: "Your account", icon: "account", group: null, hidden: true, plane: "any",
    capability: "self.read", component: Account,
    summary: "Your name, photo, password and what you can do.",
  },
  // A colleague's profile, read-only, from their photo or name on a case or a situation.
  {
    id: "people", label: "Profile", icon: "account", group: null, hidden: true, plane: "any",
    capability: "self.read", component: Profile,
    summary: "Who they are here: their name, photo, role and Brief Summary.",
  },
  // v0.25.0's Link scorer address, kept so links and bookmarks still land (v0.26.0).
  {
    id: "scorer", label: "Link scorer", icon: "scorer", group: null, hidden: true,
    capability: ["scorer.read", "scorer.write"],
    // ADR #495: who decides links is each broker's own, so this opens a broker's Models.
    component: brokerAlias(null, "learning", { view: "models" }, true),
    summary: "The formula that decides which alarms group, when the formula is chosen.",
  },
  // The three addresses v0.24.0 had, kept so links and bookmarks still land (v0.25.0).
  {
    id: "users", label: "People", icon: "users", group: null, hidden: true, plane: "config",
    capability: "users.manage", component: (p) => html`<${Access} ...${p} tab="people" />`,
    summary: "Who can sign in, what each person and program may do, and what they see.",
  },
  {
    id: "tokens", label: "Service tokens", icon: "tokens", group: null, hidden: true, plane: "config",
    capability: "tokens.manage", component: (p) => html`<${Access} ...${p} tab="tokens" />`,
    summary: "Credentials for programs, shown once.",
  },
  {
    id: "governance", label: "Roles", icon: "governance", group: null, hidden: true, plane: "config",
    capability: ["rbac.read", "scope.read"], component: (p) => html`<${Access} ...${p} tab="roles" />`,
    summary: "What each role holds, and what it sees.",
  },
];

export const DEFAULT_VIEW = "overview";

/** Which plane a view belongs to; `"any"` is whichever is on screen. */
export function planeOf(view) { return view.plane || "broker"; }
