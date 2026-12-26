# 581. A plugin does nothing until an admin of its customer trusts exactly what it says

Release: v0.33.0

- **Context**: anybody can write a plugin and share it, and it sends a customer's cases somewhere.
- **Decision**: "Do you trust this plugin?" is asked every time, of the official ones too, and answered by an
  admin of that customer (`plugins.trust`) or of the appliance. An editor drafts, tries and stops one. A token
  or an agent never answers.
- **The question shows what we read in the document, not what it says of itself**: the hosts it sends to, what
  it learns of a case, whether it writes in one, and each action routines and agents would get.
- **A yes is to a digest** of the document's data and the hosts it reaches. Change either and it stops until it is
  read again. The digest is computed again at every use, so no path can run one that is not trusted.
- **One client** (`crosscutting/net/outbound.py`) makes every request of plugins, single sign-on and agents'
  webhooks: no redirect followed, the certificate always checked, 512 KiB at most, errors that name the host
  and never the address, which may carry a token.
- **Where it may go is judged on the connection**, after the name was resolved: never a link-local, multicast or
  cloud metadata address. **A plugin reaches public addresses only**, since inside the network are the database
  and the other customers' devices; an admin of the whole appliance allows one inside, for the hosts it has.
- **The standard library**, not a new HTTP dependency. PyYAML reads the documents, with no tag, anchor or alias.
