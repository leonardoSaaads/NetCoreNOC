# 581. Integrations, webhooks and single sign-on share one client

Release: v0.33.0

- **Context**: single sign-on and the agents' webhooks each opened addresses an admin typed, with rules of their
  own. The integrations would have been the third.
- **Decision**: `crosscutting/net/outbound.py` makes the requests of all three: no redirect followed, the certificate always
  checked (a company's own authority may be given), 15 s and 512 KiB at most, and errors that name the host and
  never the address, which may carry a token.
- **Where it may go is judged on the connection**, after the name was resolved: never a link-local, multicast or
  cloud metadata address, and plain HTTP only inside the network. A name that resolves elsewhere the second
  time gains nothing.
- **Private addresses stay allowed** over both schemes: a receiver inside the network is the usual case here,
  and only an admin types one.
- **An agent's webhook may still be plain HTTP anywhere**: agents already run that way, and its wake-up is signed
  and carries no secret. The metadata addresses are refused to it too.
- **The standard library**, not a new dependency. The AI providers' SDKs and the mail protocols keep their own
  clients.
