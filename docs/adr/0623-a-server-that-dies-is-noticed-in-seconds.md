# 623. A server that dies is noticed in seconds

Release: v0.35.0

- **Context**: on k3s with three servers, each way of losing one was tried with ten numbered traps a second sent
  straight to the cluster. A deleted pod, a drain and an upgrade lost none. The leader's server switched off lost
  27 s of them and kept the console away for 20 s; cut from the network, the database held its lock for a minute.
- **The lock**: the appliance asks PostgreSQL to give up on a silent leader within 11 s (`tcp_keepalives_*`,
  `tcp_user_timeout`), for its own sessions only. The fence of 60 s stays for a server that hangs.
- **The address**: the API server that went with the node may be the one the new leader was talking to. The label that
  moves the trap address is asked again every second, in a new connection, while the start goes on.
- **Two replicas, one vote** (`failoverQuorum`): with the primary and one replica gone, nobody can say whether the one
  left has the last commit, so CloudNativePG waits rather than promote it. Losing the primary alone is not affected.
- **A planned stop** ends the consoles' live streams first; it waited for them, up to its limit.
- **The screen**: a server that is lost is drawn as lost, though Kubernetes goes on repeating the last it knew; a
  replica whose history has parted from the primary's is named, with what rebuilds it; and a *Standby* check says when
  no pod waits to take over.
- **Measured**: the leader's server off, 5 s of console and 1.3 s of traps; cut from the network, 17 s and 15 s. With
  the leader **and** the database's primary on it, about 80 s, of which 50 are Kubernetes' own
  (`node-monitor-grace-period`); with that at 20 s, 44 s.
- **Not changed**: that grace is the cluster's, not the appliance's, and shorter it may call a busy server lost. The
  guide says how, and what it costs. While nobody leads, a trap sent straight to the cluster is not received; a broker
  proxy keeps it and sends it again.
