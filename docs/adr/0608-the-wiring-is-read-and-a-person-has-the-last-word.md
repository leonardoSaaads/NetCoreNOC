# 608. The wiring is read, and a person has the last word

Release: v0.34.0

- **Context**: which circuits a cut reaches depends on what is wired to what. Nobody keeps that by hand for long.
- **Decision**: three sources write the same table of cables. **The devices**, by LLDP over SNMP, once an admin turns it
  on for a broker, and only of elements whose vault credential a custodian let the appliance use. **The customer's own
  inventory**, as a plugin (`official/netbox.yaml`): names, cables and circuits. **A person**, by hand.
- **What a person wrote is never changed** by a reading: a name, a cable, a circuit. An element nobody named goes by
  what it calls itself (`sysName`), and follows it.
- **A neighbour is joined only when exactly one element answers to it**: by management address, then chassis, then
  name. A guess would put a customer's circuit on a cable that does not exist. The rest are listed as not found here.
- **The local port number is not the ifIndex** on many devices, so a port is found by description and identifier first.
  LibreNMS and SNMP::Info carry the same exceptions, learned the same way.
- **A cable told by two of them is one cable.** Each calls the ports as it likes, and counted apart, a cable that was
  cut would seem to leave another one standing. Between two elements a telling joins another source's when a port is
  the same, and when nothing says that it is not; the map, the element's page and the impact read them so.
- **An inventory stays inside its customer.** A device there is an element here only if it is one of the plugin's own
  customer. It is read whole or not at all: half a list would take out the other half's cables. NetBox is never written
  to; a token without write is asked for.
- **An SNMP credential may be a network's**, `10.0.0.0/16`: networks have one community or user for all of it, and a
  credential for each of five hundred devices would never be written. OpenNMS and LibreNMS keep them the same way. The
  device's own comes first; it reads only the same customer's elements; an agent is not lent it, since a lease is for one
  device. No other kind may: a password is not sent to whatever answers.
- **Trade-off**: a broker behind a remote proxy has its cables from an inventory or by hand: the proxy holds no
  credential, and is not given any.
