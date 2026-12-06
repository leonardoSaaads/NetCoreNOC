/* The two-region shell: sidebar and work area.
 *
 * ## It was three regions until v0.15.2, and the third was empty on every screen
 *
 * `#context` was a 320-pixel detail panel that **no view ever wrote to**: `setContext` was
 * imported by `situations.js` and never called, so all seventeen screens rendered
 * *"Select something to see its detail here."* permanently — measured in a browser as three
 * roles, and hidden outright below 760 px. `registry.js` states the rule it broke: nothing in
 * this console is a placeholder. Removal was chosen over completing it because the facts a
 * selection would show are already in the expanded card, in place (DECISIONS #219).
 *
 * ## The `#sidebar` collision, resolved (draft §1.1, §V.1)
 *
 * v0.12.0's `<div id="sidebar">` was the **work area** — the column holding the ten panels — and
 * naming it `sidebar` was already confusing before this release added actual sidebar navigation.
 * The rename is deliberate and total:
 *
 *   * `#nav`     — the navigation sidebar (new; `sidebar.js`)
 *   * `#work`    — the work area, which is what `#sidebar` used to be
 *
 * Nothing is called `sidebar` any more, so no guard can match the old id by accident and report
 * that it found navigation. `tests/support/domharness/selftest.mjs` and `tests/ui/test_ui_invariants.py`
 * were rewritten to the new selectors, and the rule draft §1.1 sets — that the assertion count
 * may not go down during a selector rename — is checked by `test_ui_invariants` itself.
 *
 * ## Focus management on route change (§12.6's floor)
 *
 * When the route changes, focus moves to the work area's heading. Without this a keyboard
 * operator activates a nav item and their focus is still in the nav, so the next Tab walks the
 * rest of the navigation rather than entering the screen they just asked for. The heading is
 * `tabindex="-1"` — focusable programmatically, never a tab stop — which is the standard way to
 * do this without adding a stop nobody wants.
 */

import { html, Component, cx } from "./dom.js";
import { Sidebar } from "./sidebar.js";
import { WorkHeading } from "./heading.js";
import { Refused, Unknown } from "./widgets.js";
import { Icon } from "./icons.js";
import { resolve, navigate, startRouting, currentFragment } from "./router.js";
import { planeOf } from "./registry.js";
import { PlaneSwitch, planeRedirect } from "./plane.js";
import { session, scopeSummary, onSessionChange, can } from "./session.js";
import { Avatar } from "./avatar.js";
import { theme, setTheme, nextTheme, navState, setNavState, nextNavState } from "./theme.js";
import { Bell } from "./notices.js";
import { Health } from "./health.js";
import { StopButton } from "./views/admin/parts/autonomy.js";
import * as store from "./store.js";
import { customerList, hiddenViews, onRoster, roster, watchRoster } from "./roster.js";
import { customerEntries, navEntries } from "./views/noc/parts/nocui.js";
import { brokerEntries, brokerList, followRoute, liveCount, onBrokers, partHref, watchBrokers }
  from "./brokers.js";
import { plural, utcOffset, TIMEZONE } from "./format.js";

export class Shell extends Component {
  constructor(props) {
    super(props);
    // The sidebar's state is held here rather than read from the cookie at each render, for F87's
    // reason one control over: a preference the framework cannot observe is a control that does
    // not repaint. The cookie is where it PERSISTS; this is where it lives (DECISIONS #290).
    this.state = { fragment: currentFragment(), live: store.get(), nav: navState(),
      agents: roster() };
    // ADR #454: the last screen seen in each plane, so the top bar's switch goes back to it.
    // Memory only — this console keeps nothing in browser storage (F2).
    this.lastByPlane = {};
    this.plane = "broker";
    this.headingRef = null;
    this.lastViewId = null;
  }

  toggleNav() {
    const next = nextNavState(this.state.nav);
    setNavState(next);
    this.setState({ nav: next });
  }

  componentDidMount() {
    this.stopRouting = startRouting((fragment) => this.setState({ fragment }));
    this.unsubscribe = store.subscribe((live) => this.setState({ live: { ...live } }));
    // v0.25.0: a name or photo changed on the account page reaches the top bar at once.
    this.stopSession = onSessionChange(() => this.setState({ person: Date.now() }));
    // ADR #468: the NOC's agents, listed in the sidebar while the NOC plane is shown.
    this.stopRoster = onRoster((agents) => this.setState({ agents }));
    watchRoster(this.plane === "noc");
    // ADR #494: the brokers, listed under *Brokers* while the Broker plane is shown.
    this.stopBrokers = onBrokers(() => this.setState({ brokersAt: Date.now() }));
    followRoute(this.state.fragment, this.plane === "broker");
  }

  componentWillUnmount() {
    watchRoster(false);
    watchBrokers(false);
    if (this.stopBrokers) this.stopBrokers();
    if (this.stopRoster) this.stopRoster();
    if (this.stopSession) this.stopSession();
    if (this.stopRouting) this.stopRouting();
    if (this.unsubscribe) this.unsubscribe();
  }

  componentDidUpdate() {
    watchRoster(this.plane === "noc");
    followRoute(this.state.fragment, this.plane === "broker");
    const decision = this.decision();
    const viewId = decision.kind === "view" ? decision.view.id : `!${decision.kind}`;
    if (viewId !== this.lastViewId) {
      this.lastViewId = viewId;
      if (this.headingRef && this.headingRef.focus) this.headingRef.focus();
    }
  }

  decision() {
    const active = session();
    return resolve(this.state.fragment, active ? active.capabilities : new Set());
  }

  render() {
    const active = session();
    const decision = this.decision();
    const live = this.state.live;
    const activeId = decision.kind === "view" ? decision.view.id : null;
    // The plane is the route's: a refused or unknown address keeps the plane the operator was in.
    if (decision.kind === "view") {
      this.plane = planeOf(decision.view);
      this.lastByPlane[this.plane] = this.state.fragment || `#/${decision.view.id}`;
      planeRedirect(active.capabilities, this.plane);
    }
    // The sidebar badge has always meant "situations that have not left", and it still does:
    // v0.16.0 split that population into `new` and `open`, so the filter names what it excludes
    // rather than what it includes (DECISIONS #254).
    const counts = { situations: liveCount(live) };

    const activeHref = (this.state.fragment || "").split("?")[0];
    const extras = this.plane === "noc" ? { agents: navEntries(this.state.agents), hide: hiddenViews(),
      customers: customerEntries(customerList(), activeHref) }
      : { brokers: brokerEntries(brokerList(), activeHref) };

    return html`<div id="app" class=${cx("shell", `nav-${this.state.nav}`)}>
      <${Sidebar} capabilities=${active.capabilities} activeId=${activeId} plane=${this.plane}
                  counts=${counts} collapsed=${this.state.nav === "collapsed"}
                  extras=${extras} activeHref=${activeHref} onNavigate=${navigate} />
      <div class="main">
        <${TopBar} live=${live} onSignOut=${this.props.onSignOut}
                   nav=${this.state.nav} onNav=${() => this.toggleNav()}
                   plane=${this.plane} lastByPlane=${this.lastByPlane} />
        <${Banners} stats=${live.stats} />
        <main id="work" class="work" tabindex="-1">
          <${WorkHeading} decision=${decision} navigate=${navigate}
                          headingRef=${(node) => { this.headingRef = node; }} />
          ${this.body(decision)}
        </main>
      </div>
    </div>`;
  }

  body(decision) {
    if (decision.kind === "unknown") return html`<${Unknown} viewId=${decision.viewId} />`;
    if (decision.kind === "refused") {
      return html`<${Refused} view=${decision.view} missing=${decision.missing} />`;
    }
    // THE ONE PLACE a decision becomes a mounted component. A second call site here would be a
    // second authorisation surface, which is the shape of F53 (see router.js).
    const View = decision.view.component;
    return html`<div class="view" data-view=${decision.view.id}>
      <${View} params=${decision.params} query=${decision.query} navigate=${navigate} />
    </div>`;
  }
}

/**
 * The session, and the two things an operator acts on from anywhere (v0.16.4, #288, #289).
 *
 * **The four counters are gone.** `devices`, `classes`, `active alarms` and `open situations` were
 * a strip of numbers nobody acts on from a chrome bar — every one is on the Overview, and the two
 * that matter during an incident are now cards on Situations, where the work is. Measured, they
 * cost the phone dearly: the top bar wrapped onto **four rows, 126 px**, and with the nav strip and
 * the banners **360 px of an 844 px viewport** were spent before the work area began.
 *
 * What arrives is a **bell** and a **health control**: two icons, each a disclosure, each holding
 * something an operator does something about. Neither is a new mechanism — the warnings already
 * interrupted and every health figure was already served — and that is the point.
 */
function TopBar({ live, onSignOut, nav, onNav, plane, lastByPlane }) {
  const active = session();
  const scope = scopeSummary();
  const connection = live.connection;
  const collapsed = nav === "collapsed";
  return html`<header class="topbar">
    <div class="topbar-live">
      <button type="button" class="icon nav-toggle"
              aria-expanded=${collapsed ? "false" : "true"} aria-controls="nav"
              title=${collapsed ? NAV_TITLE.expand : NAV_TITLE.collapse}
              aria-label=${collapsed ? NAV_TITLE.expand : NAV_TITLE.collapse}
              onClick=${onNav}>
        <${Icon} name="panel" />
      </button>
      <span class=${cx("conn", `conn-${connection}`)} role="status"
            title=${CONNECTION_TITLE[connection]}>
        <span class="conn-dot" aria-hidden="true"></span>${CONNECTION_LABEL[connection]}
      </span>
      ${/* **Which clock every time on every screen is in** (v0.16.4, DECISIONS #294). Each
            absolute stamp carries its own offset, so this is not the only place the zone is
            stated — it is where the operator learns the ZONE, whose name an offset does not give
            them. `America/Sao_Paulo` and `-03:00` are different facts and both are useful: the
            first says whose clock, the second makes the arithmetic against a UTC log trivial. */
        null}
      <span class="tz" title=${TZ_TITLE}>${TIMEZONE}${" "}${utcOffset(new Date())}</span>
    </div>
    <${PlaneSwitch} capabilities=${active.capabilities} plane=${plane} last=${lastByPlane}
                    onNavigate=${navigate} />
    ${/* **The bell and the health control sit on the RIGHT, with the account controls.**
          v0.16.4 put them beside the connection dot on the left, 723 px from the account name at
          1440 px. Left is where the appliance says what it IS doing — nav, connection, clock —
          and right is where the operator's own controls live. A notification bell and a status
          indicator are the operator's: every console these operators also use puts them there,
          and putting them anywhere else costs a search on every visit for no gain. They lead the
          group rather than trail it so the two panels, which open from the bar's right edge, are
          never further from their opener than the account controls are wide. */
      null}
    <div class="topbar-who">
      <${AutonomyMark} state=${live.stats && live.stats.autonomy} />
      <${Bell} stats=${live.stats} />
      ${/* ADR #522: the appliance's own health is every customer's traffic at once — shown to
            whoever sees every broker; the server sends a scoped reader `appliance: false`. */ null}
      ${live.stats && live.stats.appliance === false ? null
        : html`<${Health} stats=${live.stats} rate=${live.trapRate} />`}
      <span class="topbar-sep" aria-hidden="true"></span>
      ${scope ? html`<span class="badge badge-scope" title=${scope.title}>
        scoped: ${plural(scope.neCount, "NE", "NE")}</span>` : null}
      <a class="who" href="#/account" title=${`Your account — ${active.user} (${active.role})`}>
        <${Avatar} id=${active.userId} digest=${active.avatar} name=${active.displayName}
          username=${active.user} size=${28} />
        <span class="who-text">
          <span class="who-name">${active.displayName || active.user}</span>
          <span class="role-tag">${active.role}</span>
        </span>
      </a>
      <${ThemeButton} />
      <button type="button" onClick=${onSignOut}>Sign out</button>
    </div>
  </header>`;
}

/**
 * **Autonomy, on every screen** (v0.26.0, ADR #412). Absent while no grade is on — the usual case
 * says nothing — and, while one is, a mark naming the grades and the kill switch beside it, one
 * click from wherever the operator is. When autonomy stopped itself the mark says so and links to
 * the explanation; the kill switch is not offered because there is nothing left to stop.
 */
function AutonomyMark({ state }) {
  if (!state || (!state.active && !state.suspended)) return null;
  // ADR #525: autonomy is each broker's own — the mark opens the broker's Learning → Autonomy.
  const href = partHref(state.broker || 1, "learning", "view=autonomy");
  if (!state.active) {
    return html`<a class="autonomy-mark autonomy-suspended" href=${href}
      title="Autonomy stopped itself; an admin must switch it back on">autonomy stopped</a>`;
  }
  return html`<span class="autonomy-mark autonomy-on" role="status">
    <a href=${href} title=${`Autonomy is acting: ${state.grades.join(", ")}`}>
      autonomy: ${state.grades.join(", ")}</a>
    ${can("autonomy.stop") ? html`<${StopButton} compact=${true} />` : null}
  </span>`;
}

const TZ_TITLE =
  "Every time this console shows is in this zone, and every absolute one carries its offset from " +
  "UTC in the text. The appliance stores epoch UTC; this is your device's clock, not the " +
  "appliance's. A trap's timestamp is when the APPLIANCE received it, not when the equipment " +
  "raised it.";

const NAV_TITLE = {
  collapse: "Collapse the navigation to icons",
  expand: "Expand the navigation to labels",
};

const CONNECTION_LABEL = {
  connecting: "connecting", live: "live", polling: "polling", error: "no updates",
};
const CONNECTION_TITLE = {
  connecting: "Opening the update stream.",
  live: "Receiving server-sent updates.",
  polling: "The update stream is unavailable; falling back to polling every 2.5 s.",
  error: "No updates are arriving. What is on screen may be out of date.",
};
const THEME_ICON = { dark: "moon", light: "sun", system: "auto" };
const THEME_WORD = { dark: "dark", light: "light", system: "following the system" };

/**
 * The theme control, and it owns its own state (F87).
 *
 * It used to be markup inside `TopBar` reading `theme()` — a cookie — with a `forceRepaint()`
 * helper to make Preact notice. That helper called `store.setConnection(store.get().connection)`,
 * and `setConnection` returns early when the value is unchanged, so it **published nothing and
 * re-rendered nothing**. The icon and the label were frozen at whatever they said on first render:
 * measured in Chromium, the label read `Theme: system.` through six clicks while the page went
 * dark, light, dark, light. Only `data-theme` moved, because `apply()` writes it straight to the
 * document root and never goes through Preact at all.
 *
 * So the theme is held here instead of inferred from a cookie the framework cannot observe. A
 * class component because this build vendors Preact **core** without hooks — `hooks.module.js`
 * imports `"preact"`, a bare specifier needing an import map, and an import map is an inline
 * `<script>` that `script-src 'self'` forbids (ADR #174).
 */
class ThemeButton extends Component {
  constructor(props) {
    super(props);
    this.state = { chosen: theme() };
  }

  render(_props, { chosen }) {
    const next = nextTheme(chosen);
    // Both halves stated, because the icon shows the state and the click changes it, and a label
    // carrying only one of those leaves a screen-reader user guessing which it is.
    const said = `Theme: ${THEME_WORD[chosen]}. Switch to ${THEME_WORD[next]}.`;
    return html`<button type="button" class="icon" title=${said} aria-label=${said}
            onClick=${() => { setTheme(next); this.setState({ chosen: theme() }); }}>
      <${Icon} name=${THEME_ICON[chosen]} />
    </button>`;
  }
}

/**
 * The one banner that must interrupt whatever screen the operator is on.
 *
 * An ingest gap means traps are being dropped **right now** and is the single most operationally
 * urgent thing this appliance can say, so it is not a chip on one screen — it is above the work
 * area on every screen. Unchanged in meaning from v0.12.0.
 *
 * **The warning strip left in v0.16.4, and the bell is where it went.** It was a row of every
 * warning joined by bullets — measured at 187 px of an 844 px phone, unreadable at that width, and
 * with nowhere to return to once it scrolled away. The bell holds the same list, keeps each
 * warning on its own line, and gives the ones that name a parameter a link to it (DECISIONS #288).
 * The gap stays here **as well as** in the bell: a panel an operator has to open is the wrong home
 * for the sentence *"traps are being lost now"*.
 */
function Banners({ stats }) {
  if (!stats) return null;
  const openGaps = stats.open_ingest_gaps || [];
  if (!openGaps.length) return null;
  return html`<div class="banners">
    <div class="banner banner-urgent" role="alert">
      <b>Ingest gap — dropping traps now.</b>
      ${` ${openGaps.reduce((n, g) => n + (g.dropped || 0), 0)} event(s) lost `}
      (${[...new Set(openGaps.map((g) => g.reason))].join(", ")}).
    </div>
  </div>`;
}
