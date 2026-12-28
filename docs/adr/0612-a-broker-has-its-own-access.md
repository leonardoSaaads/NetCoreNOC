# 612. A broker has its own access to its devices

Release: v0.34.0

- **Context**: the wiring was read with credentials of the NOC's vault, so a broker's admin had to ask a custodian for
  one, and a screen of the broker sent people to the NOC. They are two jobs: a broker watches a network, the NOC works
  on equipment. One set of credentials for both gives each more than it needs (NIST SP 800-53, AC-5 and AC-6).
- **Decision**: each broker has an **Access** of its own, kept by its admins: SNMPv1, v2c, v3 and gNMI, for one device
  or a network. **It can only read**: no kind there signs in to change a device, and the reader has no SET. SSH, SFTP,
  Telnet and APIs stay in the vault. Neither side opens the other's.
- **A secret is written, never read back**, by anybody: not on the screen, not in the audit log. It is sealed as the
  vault's are, bound to its broker, kind, address and port, and to being a broker's: copied to the vault's table, or to
  another address, it opens nothing. Changing where it is sent asks for it again.
- **SNMP is asked by our own code** (`ingest/wire/snmpread.py`), on the standard library and the OpenSSL already there,
  because the proxy needs it too and is one file with no dependency. The reader and the trap receiver share one
  implementation of USM. A device may have several accesses: the most particular first, then the one that last worked.
- **Behind a remote proxy, the proxy reads.** The server's answer to its call names the objects, the devices and the
  access they need, its own broker's alone. **The proxy holds them in memory while they run, never on disk**, as
  Zabbix's does, and takes them over HTTPS or not at all.
- **The gNMI collector asks for its devices** (gNMIc's HTTP loader) with a token that names one broker: a device that is
  added is subscribed to within a minute, and no password is left in a file. Over HTTPS, or on the same host.
- **Two pages, named for what they do**: *Access* is what the broker reads with, *Traps* (until now *SNMP*) is what its
  devices may send it. Both speak SNMP, so the protocol no longer tells them apart. They stay two: what arrives is only
  checked, a community against its hash, while what signs in has to be opened again. gNMI has no page of its own: the
  collector calls the devices, so nothing arrives as gNMI; its password is in *Access*, and what it sees enters as traps.
  Addresses (`#/brokers/<id>/snmp`) and the API did not change.
- **MD5, DES and a community stay available** and say that they are weak: there is equipment with nothing else.
- **Trade-off**: whoever controls a proxy's host while it runs can read its memory, as with any poller. DES and AES come
  from the host's OpenSSL; where it has none, v3 with privacy says so and the rest works.
