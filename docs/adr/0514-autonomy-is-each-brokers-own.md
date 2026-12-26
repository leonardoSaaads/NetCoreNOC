# 514. Autonomy is each broker's own

Release: v0.31.0

- **Context**: Settings showed one Autonomy for every network, while each broker already has its own
  decider and judge (#495): a grade switched on for one customer's network acted on all of them.
- **Decision**: a setting row per broker (migration 0051 copies the one setting every broker had to
  each); the sweep runs broker by broker on that broker's situations, verdicts and floor, and
  suspends that broker alone. Brokers → a broker → Learning → **Autonomy**; Settings keeps the tab
  only while there is one broker. The top bar says whether autonomy acts in any broker; the kill
  switch stops it in every one.
- **Not yet**: SNMP acceptance (versions, communities, SNMPv3 users) is still the receiver's, for
  every broker: it is decided in the decoder, before a standard-port trap's broker is known. Each
  broker choosing which of the appliance's communities and users it accepts, enforced once the
  broker is resolved, is the next step.
