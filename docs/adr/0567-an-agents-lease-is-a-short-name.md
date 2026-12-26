# 567. An agent's lease is a short name, not a signed token

Release: v0.31.0

- **Context**: a lease (#458) was a JWS of some 400 characters. An agent carries it from one tool call
  to the next by writing it out, and small models garbled it: seen while filming the README, the run
  spent its turns asking for new leases. The signature proved nothing the store did not: every use
  already read the lease's row, for its revocation.
- **Decision**: a lease is `lease-` and ten characters of Crockford's base 32 — 50 random bits, no
  letter that reads as a digit — read the same in any case, quoted or not. The row says the rest:
  which credential, which agent, until when. The store keeps a SHA-256 of the name.
- **Why it can be short**: a lease is spent with the bearer token of the agent it was lent to, and
  refused, and audited, from any other. A guess is worth nothing without that token, and lasts at most
  an hour. RFC 7662 calls the shape a reference token; introspection answers as it did.
- **Kept**: a change to the credential, agents switched off or the agent withdrawn end the lease in
  the same commit. The token's `ver` claim also caught a change made while a lease was being issued;
  now the credential is read and lent in one commit, so there is no such moment.
- **Removed**: the JWS code and the lease subkey of `secrets.key`. A lease from before the upgrade is
  refused as unknown; the agent asks for another.
- **Rejected**: accepting both forms (the weaker of the two is the one that counts), and the row's id
  as the name (an agent could then name leases it was never told of, its own though they are).
