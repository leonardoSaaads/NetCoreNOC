# 525. What belongs to one network is that broker's: Settings keeps the appliance's alone

Release: v0.31.0

- **Context**: Settings held Models, Autonomy and Site training beside System and Email, hidden only
  when there was more than one broker — so with one broker they looked global, and an admin had two
  places for the same thing. SNMP was one policy for every network although communities and
  SNMPv3 users are each customer's equipment's: narrowing one network narrowed all of them.
- **Decision (Settings)**: Settings is **System** and **Email** only. Models, Judge, Site training
  and Autonomy are Brokers → a broker → Learning; SNMP is Brokers → a broker → SNMP (admins). The
  old addresses open the matching broker screen (`?tab=snmp` the Default broker's); the top bar's
  autonomy mark opens the broker where autonomy acts, else where it stopped itself.
- **Decision (SNMP per broker)**: the Default broker's policy is the appliance's (`config.snmp`,
  `/api/snmp`); every other broker follows it until an admin gives it its own
  (`config.snmp.broker.<id>`; `GET/POST /api/brokers/{id}/snmp`, `POST …/snmp/follow`, admin-only,
  audited without secrets). Following by default keeps an install that narrowed SNMP before as
  narrow as it was. The decoder runs before the broker is known, so it accepts the **union**
  (`snmpconf.union`); the engine applies the broker's own part as soon as `lanes.resolve` names the
  broker (`engine/operate/snmp_gate.py`): version, community tag or SNMPv3 user, refused into
  Quarantine with the receiver's reasons and counted per broker. `TrapEvent.snmp` carries the
  version across the process boundary. Replay protection stays the Default broker's — one broker
  cannot switch off what every other relies on — and an SNMPv3 user name means one set of keys
  (a USM name selects the keys before the broker is known), so a clash is a 409.
- **Consequences**: a trap a broker refuses was decoded and then dropped, so its payload is not in
  Quarantine (the decoder kept none); the refusal names the source and the reason. Removing a
  broker removes its policy. One Python line in `engine.py` (`lanes.admit`), inside its ceiling.
