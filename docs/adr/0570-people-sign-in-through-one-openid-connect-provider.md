# 570. People sign in through one OpenID Connect provider

Release: v0.32.0

- **Context**: a company's joiners, leavers, password rules and second factors live in its identity
  provider. An appliance with a password of its own is one more place where someone who left still has
  an account, and the first question of any company's security review.
- **Decision**: one provider, over OpenID Connect: the authorization-code flow as a confidential
  client, with PKCE (S256), `state`, `nonce`, the issuer compared exactly (RFC 9207 included) and
  the ID token's signature checked against the provider's keys — RFC 9700's profile and nothing beside
  it. `crosscutting/sso/` has the protocol, with no new dependency; `api/access/sso.py` the routes.
- **SAML, or several sources**: through a broker such as Keycloak. A second trusted party is a second
  one that can say "this is your admin", and XML signatures are a parser this appliance would own.
- **What is kept**: `sso_flow` holds digests alone. The PKCE verifier and the nonce are derived from a
  cookie only that browser has, so neither the database nor an address finishes a sign-in.
- **A connection nobody tested is not switched on**: the test is a whole sign-in with what is typed,
  and the server compares its fingerprint before it saves.
- **A second factor is still required of everyone**: the provider proves one (`amr`, `acr`) or an
  admin says it is trusted to ask. The default is the proof.
- **A provider that is down is said here**: nobody is sent to one that has not answered in the last ten
  seconds, and waiting for it has threads of its own, so it cannot slow a password sign-in.
- **Signing out**: back-channel logout ends the sessions here; signing out here makes the next sign-in
  ask for credentials, instead of taking whoever the provider remembers.
- **Measured** with Keycloak 26.8 on another domain, in Chromium: the `SameSite=Strict` session cookie
  survives the return, and a reference with no maximum age (`amr`) is gone at the second sign-in.
