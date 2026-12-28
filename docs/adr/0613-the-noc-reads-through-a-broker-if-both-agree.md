# 613. The NOC reads through a broker when both agree

Release: v0.34.0

- **Context**: the two accesses are apart (#612), and the NOC still needs what the broker can already read: a port, a
  counter, a level of light. Asking the customer for a second community is work, and one more secret to keep.
- **Decision**: a broker belongs to one customer, and that customer's NOC may read through it when **the broker's admin
  allows it and a custodian of the NOC turns it on**. Off until both do, each confirming who they are; either ends it
  alone, at once, with no confirmation. Both are in the audit log.
- **The NOC is given the answer, never the access.** It names a device and objects; the broker reads and hands over what
  the device said. The customer's page says which kinds the broker has and how many devices they reach, no address,
  user or name of an access.
- **The NOC's own comes first.** A step that reads SNMP uses the vault's credential for the device, and the broker's when
  there is none. The audit row says which of the two it was.
- **Only that customer's devices**: the element, its broker and the case have the same customer, or nothing is read. An
  address two brokers of the customer have is not guessed at.
- **Reading only**: there is nothing else to borrow, since a broker's access does nothing else.
- **Trade-off**: gNMI is not lent. A collector streams what it subscribes to; it answers no question.
