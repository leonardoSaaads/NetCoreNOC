# 404. Service tokens say what they are for

Release: v0.25.0

- `api_token.purpose` (0025): a token is named for the identity it acts as; the purpose says why it
  exists, so the list is readable a year later.
- The value is shown once, with a copy button and a working `curl` example; each token can be
  narrowed like a person (`token:<id>`), and revoked from a one-line control that opens the
  consequence before anything can be applied.
