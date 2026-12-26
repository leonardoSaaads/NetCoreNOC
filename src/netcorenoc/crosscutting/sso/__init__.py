"""Single sign-on through one OpenID Connect provider, and provisioning from it (ADRs #570-#574).

* `config.py` — the provider, its groups and who may still use a password: the document, its rules;
* `jose.py` — a signed token checked against the provider's keys;
* `fetch.py` — the HTTPS requests to the provider: no redirect followed, sizes and times bounded;
* `provider.py` — the provider's addresses and keys, and how long they are believed;
* `oidc.py` — the authorization-code flow with PKCE, and who a finished sign-in says the person is;
* `rules.py` — the role and the reach a person's groups give them;
* `scim.py` — SCIM 2.0's shapes: resources, filters and PATCH.

Nothing here reads the database or serves a route: `store/access/sso.py` and `sso_groups.py`, and
`api/access/sso.py`, `api/access/scim.py` and `api/settings/sso.py`, do.
"""
