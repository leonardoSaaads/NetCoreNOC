/* The appliance's own settings, one address each (ADR #590): what the Config area lists.
 *
 * `#/settings` is General and `#/settings/{key}` the others. The sidebar draws them from this table
 * (`settingEntries`) and so does the screen's heading, so a section is named in one place. The
 * addresses they had as tabs (`?tab=system&section=availability`, `?tab=email`) still open them.
 */

import { can } from "../../../core/session.js";

/** key, name, mark, what it is for, the capability beyond `config.read`, the sidebar's group. */
const SECTIONS = [
  ["general", "General", "settings", "Which sources may send traps, how long history is kept, and how fast a trap is classified."],
  ["availability", "Availability", "pulse", "Where it runs, and what to fix so it can be recovered."],
  ["retention", "Data retention", "corpus", "How long the labelled corpus is kept.", "config.write"],
  ["sso", "Single sign-on", "shield", "Your organization's identity provider."],
  ["email", "Email", "mail", "The mailbox recovery links and case messages are sent from."],
  ["environment", "Environment", "bolt", "What is read at start-up: every variable and where it came from."],
  ["guarantees", "Guarantees", "lock", "What is enforced, and cannot be loosened."],
  ["networks", "Brokers", "network", "What is each broker's own: access, traps, availability and models.", "brokers.read", "broker"],
];

/** Names a section had before it had its own address. */
const WAS = { system: "general", restart: "environment" };

const offered = () => SECTIONS.filter(([, , , , cap]) => !cap || can(cap));

/** The section an address names, old or new; General when it names none this person has. */
export function sectionOf(params = [], query = null) {
  const named = params[0] || (query && (query.get("section") || query.get("tab"))) || "general";
  const key = WAS[named] || named;
  return offered().some(([k]) => k === key) ? key : "general";
}

/** An address in the form it had as a tab, to be written anew; null when it is already one. */
export function currentAddress(params = [], query = null) {
  if (!query || params[0] || !(query.get("tab") || query.get("section"))) return null;
  const key = sectionOf(params, query);
  const rest = new URLSearchParams(String(query));
  rest.delete("tab");
  rest.delete("section");
  return `${addressOf(key)}${String(rest) ? `?${rest}` : ""}`;
}

export const addressOf = (key) => (key === "general" ? "#/settings" : `#/settings/${key}`);

export function settingHeading(params) {
  const [, title, , summary] = SECTIONS.find(([k]) => k === sectionOf(params));
  return { title, summary };
}

/** The sidebar's entries after General, by the group each sits in. */
export function settingEntries() {
  const groups = { appliance: [], broker: [] };
  if (!can("config.read")) return groups;
  for (const [key, label, icon, , , group = "appliance"] of offered().slice(1)) {
    groups[group].push({ key: `set-${key}`, href: addressOf(key), label, icon, flat: true });
  }
  return groups;
}
