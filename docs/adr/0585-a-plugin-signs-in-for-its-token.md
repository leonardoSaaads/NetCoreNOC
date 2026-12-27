# 585. A plugin signs in for its token

Release: v0.33.0

- **Context**: ServiceNow is retiring Basic authentication for integrations, and most carriers' APIs want OAuth 2.0.
  A plugin could only send what somebody typed.
- **Decision**: a document may say how it asks for a token (`signin:`): a request, where the token is in the answer
  and how long it lasts. The token is `{signin.token}`, a secret as any other: only a request may hold it, and it is
  struck out of whatever comes back. OAuth's client credentials is the first user of it, not a case in our code.
- **In memory alone**, under a digest of the request that got it: a credential changed on the screen never meets the
  token of the one before, and one customer's never meets another's. Renewed at nine tenths of its life, and asked
  for once more when the desk answers 401.
- **What every request shares is said once** (`requests:`), and what one asks with stands beside its address
  (`query:`), encoded by us: the documents say what they do, not how to escape it.
- **Rejected**: signing in as a person through a browser, and refresh tokens, which end when that person leaves.
- **Trade-off**: each process asks for its own token, and again after a restart.
