/* The steps at each provider, beside the addresses they ask for (ADR #570). Short on purpose: the
 * whole of it, with SAML and provisioning, is `docs/sso.md`.
 */

import { html } from "../../../core/dom.js";
import { Icon } from "../../../widgets/icons.js";

const GUIDES = [
  ["Keycloak", [
    "Clients → Create client: OpenID Connect, an ID such as netcorenoc. Client authentication on; Standard flow only.",
    "Valid redirect URIs: the redirect address. Logout settings: front channel off, the back-channel logout address, session required on.",
    "Credentials: copy the client secret here. The issuer is https://<your server>/realms/<realm>.",
    "Client scopes → netcorenoc-dedicated → Add mapper → By configuration → Group Membership: claim name groups, full group path off.",
    "In the same place, Add mapper → By configuration → Authentication Method Reference (AMR), so the token says how the person signed in.",
    "Authentication → browser → the settings of OTP Form: Authenticator Reference otp, and a Max Age as long as the realm's sessions (36000 is ten hours). With no Max Age the token soon stops saying it.",
  ]],
  ["Microsoft Entra ID", [
    "App registrations → New registration: this organization only; redirect URI of type Web: the redirect address.",
    "The issuer is https://login.microsoftonline.com/<tenant ID>/v2.0; the client ID is the Application (client) ID.",
    "Certificates & secrets → New client secret: copy its value here.",
    "Token configuration → Add groups claim: groups assigned to the application. Add the optional claim auth_time to the ID token. A group arrives as its object ID: use that below.",
    "Entra does not say a second factor was used: require it with Conditional Access and choose “I trust the provider”.",
  ]],
  ["Okta", [
    "Applications → Create App Integration: OIDC, Web Application; sign-in redirect URI: the redirect address.",
    "The issuer is https://<your organization>.okta.com; copy the client ID and secret here.",
    "Sign On → OpenID Connect ID Token → Groups claim filter: groups, matches regex, the groups that work here (^noc-.*).",
    "Under Details, ask for one more scope: groups.",
  ]],
  ["SAML, or several providers", [
    "Put Keycloak between: in its realm, Identity providers → SAML v2.0, with your provider's metadata.",
    "Map the provider's group attribute to Keycloak groups, then follow the Keycloak steps here.",
  ]],
];

export function SsoGuide() {
  return html`<details class="set-more sso-guide"><summary><${Icon} name="chevron" /> What to do at the provider</summary>
    ${GUIDES.map(([name, steps]) => html`<details key=${name} class="mw-how"><summary>${name}</summary>
      <ol>${steps.map((step) => html`<li key=${step}>${step}</li>`)}</ol></details>`)}
  </details>`;
}
