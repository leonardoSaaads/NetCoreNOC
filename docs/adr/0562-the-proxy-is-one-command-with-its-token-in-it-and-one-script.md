# 562. The proxy is one command with its token in it, and one script of its own

Release: v0.31.0

- **Context**: the owner installed the first proxy from the broker's page and it never started. The
  Docker recipe was five commands, one of which wrote the token by hand; the page printed
  `'ncp_…'` for it, so the file held an example, and the container stopped and was restarted for
  ever on *"this is not a proxy token"*. The page said only *Waiting for its proxy*. There was also
  no way to install the proxy without reading how the rest of NetCoreNOC is installed.
- **Decision** (replaces the recipes of #527 and #512; the program and its protocol are theirs):
  - **One command, complete.** The page gives a line with the real token, for Linux, Docker or
    Windows, and the address this console is open at, which can be corrected in place. It never
    prints a placeholder. Under it, the path of a trap — devices, proxy, NetCoreNOC — turns green as
    each step works: the proxy now calls the moment it starts, not a minute later.
  - **One script of its own**, `src/netcorenoc/proxy/install_proxy.sh`, served by the appliance as
    `/proxy/install.sh` and fetched from the repository for *only the proxy*. It asks for what is
    missing, uses systemd or Docker as the host has, tests every step, and run again it upgrades
    with nothing typed. The *program* always comes from the appliance, so the two always agree.
  - **The token is an environment variable, never an argument**: `ps` shows the second to every
    user of the host. It reaches a container through standard input into its volume.
  - **A wrong token never stops the proxy.** The file is read at use: the proxy starts, receives and
    stores traps, says what is wrong, and `netcorenoc-proxy token` replaces it with no restart. An
    example is recognised as one. A wrong *setting* still stops it, once: exit 2 is not restarted.
  - **A certificate the appliance signed itself is pinned.** `/proxy/ca.pem` publishes it with the
    SHA-256 of its public key; the command carries that key for curl and for the installer, which
    then trusts that certificate alone. The page reached the admin over their own session, so it
    vouches for the key as #527's hashes did for the files — which every download is still checked
    against. A CA's certificate is never offered: a pin on it would break at its renewal.
  - **UDP 162 in a container.** It starts as root with three capabilities, binds, and becomes uid
    10162 with none before it reads a packet. A port above 1023 is never root. The redirect rule
    and port 1162 of #527 are gone from the guide.
- **Rejected**: a short-lived enrolment code exchanged for the token (a second secret and a public
  route to redeem it, for the same exposure: whoever reads the line can redeem it first); an image
  in a public registry (a customer's host often reaches the appliance alone, and it would drift
  from it).
- **Consequences**: the token can stay in a shell's history. The page's command is for the moment it
  is shown, the bare one asks on the terminal, and *New token…* ends either. Verified on a host with
  systemd and one with Docker, over HTTP on loopback and HTTPS with a self-signed certificate: about
  8 s from the paste to the first call; a new token taken up live; a cut-short script runs nothing.
