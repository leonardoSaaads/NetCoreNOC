# 577. An appliance that knew the database's address keeps it when the DNS stops answering

Release: v0.32.0

- **Context**: k3s with a real Supabase project, and the leader's node frozen. The database ended the leader's
  session at 60 s, as #542 wants, and **nothing led until the node came back, 287 s after**. That node ran
  the cluster's one CoreDNS too. The standby took the lock on the connection it had, could not find the
  database for its readers, let the lock go and tried again, without a word in its log.
- **Decision**: the appliance's event loop remembers the last good answer for the database URL's hosts, and
  uses it when the DNS fails or takes over 1.8 s. That is what RFC 8767 does in a resolver, with its timer.
  A new answer always wins, "no such name" is believed, and every name is asked again every 5 minutes: a
  standby may connect once and then wait for months. The log says when an old address is used, and when the
  DNS is back.
- **In the loop, not in the URL**: the driver still connects to the name, so `verify-full` checks the
  certificate against it. An address that now belongs to someone else is refused.
- **A pod that starts then knows no address**, so more than one CoreDNS is still right. The installer runs
  one per server on its own k3s (#557); on a cluster that is not its own it now names the command and asks.
- **Measured**, the leader and the only CoreDNS on the node that freezes: nothing led for as long as it was
  frozen before; a new leader 60 s after in the lab and **65 s after with the real project**, every trap
  sent meanwhile stored.
- **Rejected**: NodeLocal DNSCache, one more thing to run on every node; `hostAliases`, an address written by
  hand that a provider changes.
