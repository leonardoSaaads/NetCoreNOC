# 572. The provider provisions people and groups over SCIM 2.0

Release: v0.32.0

- **Decision**: `/api/scim/v2` implements the part of SCIM 2.0 (RFC 7643, 7644) that Microsoft Entra ID
  and Okta use: users and groups, filters by equality, paging and PATCH in both of their dialects.
- **Reason**: without it, someone who leaves keeps their session until it ends. With it they are signed
  out when the provider says so, and nobody waits for a first sign-in to be given work.
- **Its own token**: it opens these routes and no other, and no other token opens these. One is active;
  only its SHA-256 is kept.
- **It never sees an account with a password**: not listed, 404 by id, 409 by name — the super admin's
  above all.
- **Who is believed about a group**: once the provider has pushed a member of a group, that group's
  membership is SCIM's, and what a sign-in's token says of it is ignored. Otherwise a token issued
  before a removal would give the access back.
- **Not implemented**: bulk, sorting, ETags and `/Me`, and `ServiceProviderConfig` says so.
