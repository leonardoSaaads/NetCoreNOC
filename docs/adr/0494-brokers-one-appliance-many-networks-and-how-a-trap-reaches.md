# 494. Brokers: one appliance, many networks, and how a trap reaches its own

Release: v0.31.0

- **Context**: every trap belonged to one network. Provider A's co-failures moved provider B's
  learned affinities, a model the judge chose on A's labels grouped B's alarms, and one map and one
  Timeline mixed both. The NOC plane already separates by customer; the Broker plane did not, and
  two customers' private ranges could not both contain 10.0.0.1.
- **Decision** (migration `0047_brokers.sql`): a **broker** is one monitored network owned by one
  customer (`organization`); a customer may have several. An element is **(broker, address)**
  (`UNIQUE (broker_id, ip)`). The **Default broker** (id 1, ranges-only, never switched off) holds
  everything from before and every trap no other broker claims. `situation`, `maintenance_window`
  (NULL: not tied to one), `edge`, `episode_pair`, `decider_setting`, `league_decision`,
  `model_version` and `search_run` carry the broker.
- **Decision**: how a trap arrives is chosen when the broker is created and never changes:
  **own port + ranges** (the default; its own UDP port on this server, repeated addresses allowed
  there; its ranges claim sources on the standard port), **remote proxy** (below), **ranges only**
  (the standard port, by source; addresses may not repeat). The same range in two brokers is
  refused; a narrower one wins over a wider one (longest prefix), as in routing.
- **Decision** (`ingest/records.py`, `worker.py`, `brokerports.py`): the spool says how a trap
  arrived — `R` (the standard port, as before), `P | port | R` (a broker's own port), `X | broker |
  R` (its proxy). The broker ports are bound in the main process and handed to the ingest process;
  a change of ports starts it again with every socket still open, so a datagram that arrives during
  the change waits in the kernel (201 of 201 in the test). A port that cannot be opened is a
  warning, retried every two seconds (`engine/operate/listening.py`).
- **Decision** (`engine/operate/routing.py`): which broker a trap belongs to is one pure decision
  over an immutable snapshot — its proxy, else its port, else the longest prefix, else the Default —
  rebuilt at the reload point like the maintenance-window index: no query and no lock per trap.
- **Decision** (`ingest/forwarder.py`, `python -m netcorenoc proxy`; `api/routes/broker_ingest.py`):
  the **remote proxy** receives in the customer's network, writes each trap to its own spool before
  anything else, and forwards numbered batches over HTTPS to `POST /api/brokers/ingest`, moving its
  cursor only when the server answered that the batch is durable — fsynced through the ingest
  process, the spool's one writer. Numbers are the proxy spool's; a batch sent again is recognised
  (`proxy_seq`) and not spooled twice; a reinstalled proxy starts a new **stream**. Every minute
  with nothing to send it says it is alive (an empty batch), as a Zabbix proxy's heartbeat does.
- **Decision** (security): the proxy's token is its identity and names one broker: 256 random bits,
  shown once, kept only as its SHA-256 and compared against every proxy broker's in constant time
  without stopping at the first match. The door is in `rbac.PUBLIC_ROUTES` for that reason, bounded
  per address, with failed tokens far more tightly; every record must be a plain `R` record that
  parses, so a proxy cannot claim a port or another broker. The proxy reads its token from a file
  or the environment, never the command line, and sends it only over HTTPS (or to loopback).
- **Decision** (`api/routes/brokers.py`): admins add, change, switch off, remove (only while it
  has received nothing) and move elements between brokers; each is a `config.change` audit row,
  and a proxy token a `token.create` row with its last four characters. The engine reloads in the
  same transaction, so a new broker has its lane and its port before its first trap.
- **Reason**: separate networks are separate evidence. Zabbix separates monitored networks by
  proxy, and so does this appliance — in the three ways a network actually reaches a NOC.
