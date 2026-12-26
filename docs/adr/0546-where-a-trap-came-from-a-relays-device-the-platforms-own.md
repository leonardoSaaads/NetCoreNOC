# 546. Where a trap came from: a relay's device, the platform's own addresses, a state named in words

Release: v0.31.0

- **Context**: the owner's test on k3d, with `send-test-trap-v2.sh` (a DWDM incident: 17 events
  raised with `status` `ACTIVE` and cleared with `RESOLVED`, same event ID), and round 4's broker QA
  found four things wrong on the way in:
  1. **The device's address was the platform's.** k3s's ServiceLB (klipper-lb) and k3d's load
     balancer (an nginx) forward a UDP datagram from their own address, so traps were stored under
     `10.42.x.x` (pods) and `172.30.0.5`. Nothing said so: an operator saw devices that do not exist.
  2. **A relay could not be used at all.** A trap forwarded by `snmptrapd` or a concentrator comes
     from the relay; the device is in `snmpTrapAddress.0` (RFC 3584), which design rule #21 rightly
     refuses to trust from just anyone. And `instance.py` took that varbind for the alarm's
     instance, so every alarm forwarded from one device was the same alarm.
  3. **A clear named in words was not a clear the first time.** `StateClearLearner` learned a state
     varbind's clear value only after watching it alternate, so the script's 17 alarms stayed active
     (count 2) on a fresh appliance.
  4. **Broker QA**: conflict messages named no culprit ("conflict"); the new-broker wizard's *Next*
     stayed disabled without saying why; a 422 read `Value error, …`; the API reference did not say
     which routes need a lead (ADR #470); the Compose healthcheck spoke HTTP to an appliance serving
     TLS, so a TLS install was never healthy; and one *Resetting connection with an active
     transaction* in the log after a client left the live-events stream.
- **Decision**:
  1. **Trap forwarders** (`ingest/forwarders.py`, `snmpconf.py`): a list of addresses or networks
     (64 at most) an administrator runs as relays, one list for the appliance, edited on the Default
     broker's SNMP screen. A trap whose UDP source is in it is the device its last
     `snmpTrapAddress.0` names — a unicast address only. From any other source that varbind is
     ignored, so rule #21 holds: the device is the UDP source unless an administrator vouched for the
     sender.
  2. **The framing is never the instance** (`ingest/instance.py`): `snmpTrapAddress.0`,
     `snmpTrapCommunity.0` and `snmpTrapEnterprise.0` describe the delivery, not the fault. An
     SNMPv1 trap with nothing else keeps its old instance.
  3. **The platform's own addresses are called out** (`crosscutting/hostnet.py`,
     `engine/operate/trapsources.py`): Settings → Availability gains *Trap sources*, which compares
     the last hour's device addresses with this container's gateway and, on Kubernetes, this pod's
     network; a match warns, naming the address, the broker and the fix (`externalTrafficPolicy:
     Local` with MetalLB or a cloud NLB, Docker without the userland proxy, or the broker proxy).
     ADR #531's gateway detection moved there too, so both read one function.
  4. **A state named in words clears at once** (`engine/correlate/alternation.py`): a raise value
     among *active, raised, set, firing, problem, alarm, open, triggered* followed on the same
     varbind by one among *cleared, clear, resolved, recovered, inactive, closed, ok, normal* (whole
     value, any case) registers the clear on the first cycle. Any other pair is still learned from
     alternation.
  5. **A pooled connection goes back clean** (`store/handback.py`): the rollback that ends a
     `reading()` or `side_write()` block runs shielded from anyio's cancellation, and one that fails
     anyway — asyncpg refuses every statement while a cancelled query awaits the server's
     acknowledgement — discards the connection instead of returning it mid-transaction.
  6. **Broker QA's fixes**: each conflict names the holder ("port 1162 is taken by broker …", "…
     is already a range of broker …"); the wizard says what is missing beside *Next*; validation
     messages lose Pydantic's `Value error, ` prefix; the reference marks lead-only routes
     "(leads)"; the Compose healthcheck follows `NETCORENOC_TLS_CERT`.
- **Rejected**: trusting `snmpTrapAddress.0` from every source (anyone on the path could speak for
  any device); guessing relays (a forwarder is a trust decision, so an administrator makes it);
  PROXY protocol for UDP (klipper-lb and most UDP load balancers do not send it); a per-broker
  forwarder list (relays serve several networks; one list is one decision to audit).
- **Consequences**: `ingest/forwarders.py` (new), `receiver.py`, `instance.py`, `snmpconf.py`;
  `crosscutting/hostnet.py` (new); `engine/operate/trapsources.py` (new), `availability.py`;
  `engine/noc/providers.py`; `engine/correlate/alternation.py`; `store/handback.py` (new),
  `db.py`, `availability.py`; `api/settings/snmp.py`, `api/models/settings.py`,
  `api/brokers/brokers.py`, `broker_snmp.py`, `api/app.py`, `api/core/reference.py`; the console's
  `admin/parts/snmp.js` and `broker/parts/brokerwizard.js`; `docker-compose.yml`. Tests:
  `tests/ingest/test_forwarders.py`, `tests/ops/test_trapsources.py`,
  `tests/correlation/test_state_clear.py`, `tests/store/test_store_concurrency.py` (a block
  cancelled mid-query, by anyio and by asyncio), `tests/api/settings/test_snmp_api.py`,
  `tests/api/brokers/test_brokers_api.py`. No migration: the forwarders are a new key of the stored
  SNMP policy, empty by default. **`make eval` re-cut** (`eval/baselines/REBASELINE-LOG.md`): the
  two DWDM scenarios carry `snmpTrapAddress.0` on every trap, so two raises of one class on one node
  had been one alarm; they are two (distinct alarms 19 → 21), ARI 0.63 → 0.74 and 0.10 → 0.15,
  pairwise F1 up slightly; entity accuracy 0.368 → 0.333 only because its purity counts the same
  seven alarms over 21 instead of 19. No other scenario moved.
- **Verified**: the script on a broker by range (Compose, two device containers): 17 raised, 17
  cleared, the devices' own addresses. On k3d through the broker proxy, with the sender listed as a
  forwarder: devices `10.10.10.101` and `.102`, every alarm cleared. *Trap sources* warned on k3d
  (`10.42.2.23`, this pod's network) and stayed *ok* on Compose with the devices on their own network.
