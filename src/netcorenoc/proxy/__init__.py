"""The NetCoreNOC proxy: a broker's traps, received in its own network and forwarded (ADR #512).

Everything the proxy is lives in this folder:

* `config.py` — its one INI file (`packaging/proxy.conf`), validated with a sentence per mistake;
* `forwarder.py` — receive on UDP, keep on disk (its buffer), forward over HTTPS in batches;
* `link.py` — the HTTPS link to the server, the test's probe, and the trap socket;
* `diagnose.py` — ``netcorenoc-proxy test``: every step to the server, checked in order;
* `cli.py` — ``netcorenoc-proxy run | test | status | version``;
* `package.py` — the proxy as one file, ``netcorenoc-proxy.pyz``, that the appliance serves;
* `packaging/` — the Linux and Windows installers, the systemd unit, a Dockerfile;
* `README.md` — installing, verifying and troubleshooting it.

The Python standard library alone (Python 3.10 or newer), so a customer's host needs nothing
installed but Python — not the appliance, not its database, not its SNMP stack.
"""
