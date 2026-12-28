# 603. Secrets are hidden where the text enters

Release: v0.34.0

- **Context**: `show running-config` answers with password hashes, SNMP communities and routing keys. The answer went
  to the feed, to the agents and so to an AI provider. Files make it worse: they are downloaded and forwarded.
- **Decision**: `crosscutting/sealing/hiding.py` writes `<hidden>` in place of each, once, where a text enters: a command over
  SSH or Telnet, a plugin's answer, a file that a routine brings or a person attaches. **What is hidden is never
  stored**, so no role, export or backup can give it back. The case says how many were hidden.
- **What it knows**: how Cisco, Juniper, Nokia, Huawei, Arista, Ciena and MikroTik write them, JSON, XML and
  `name=value`, private keys, and what a hash looks like whatever stands before it. A BGP community stays, and so does
  *Failed password for root*.
- **A customer adds its own**: `hide: [license udi pid]` in a routine hides what follows those words. Oxidized does the
  same with a `cmd :secret` per model; here it needs no code.
- **Not a proof.** Replicated says it of its own redactors, and it holds here: somebody will write a secret in a way
  nobody listed. A file that is not text cannot be cleaned: the screen says so, and no agent reads it.
- **Every pattern is linear**: repeats are bounded or possessive, so a hostile text cannot hold the process.
- **Trade-off**: a configuration in a case cannot be loaded back into a device. That is what a backup system is for.
