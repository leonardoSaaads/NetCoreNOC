# `tests/lab/` — a two-host fibre cut you trigger and watch

Two simulated GPON OLTs, at **different source addresses**, send real SNMPv2c traps to an
unconfigured NetCoreNOC. You cut the fibre between them with one command and watch the appliance
group the storm into one situation; you repair it and watch the alarms clear. Nothing is
configured into the appliance: no inventory, no topology, no vendor table.

The lab is development tooling. It is never shipped (`MANIFEST.in` and `.dockerignore` prune
`tests/`) and the product never imports it.

## Run it

Linux, or Windows inside WSL2 (see [`docs/simulate.md`](../../docs/simulate.md#windows)), after the
development setup in [`CONTRIBUTING.md`](../../CONTRIBUTING.md#development-setup):

```sh
make lab            # appliance + two OLTs on loopback; leaves them running
```

The console address is printed (default <http://127.0.0.1:8080/>; another free port is chosen and
named if 8080 is taken). The one-time `admin` password is in `tests/lab/logs/appliance.log`. Then,
in a second terminal:

```sh
make lab-cut        # the span goes down; the ONUs behind it follow
make lab-repair     # the splice is done; the alarms clear
make lab-status     # which phase the lab is in
```

Unattended, as CI runs it (three cut/repair cycles, then exit):

```sh
make lab-demo
```

Without `make`, the same commands are `python tests/lab/run_local.py [--demo]` and
`python tests/lab/control.py cut|repair|status`. `run_local.py --help` lists the options (ports,
database, cycles, timings).

With Docker, from the repository root:

```sh
cd tests/lab && docker compose up --build     # console on http://127.0.0.1:8088/
```

The compose file publishes the console on loopback only, uses trap port 1162 and its own volume
(`netcorenoc-lab-data`), so it cannot take a production appliance's ports or database.

## What to watch for

1. **Two devices, not one.** Each OLT binds its own source address (`127.0.0.2`, `127.0.0.3`)
   before sending, and exits if it cannot: a silent fallback would turn two hosts into one.
2. **One situation, not dozens.** The cut storm lands as one growing situation spanning both OLTs.
3. **The root.** The span `linkDown` is the root; the ONU alarms are its consequences.
4. **Clears.** After `repair` the span clears at once (standard `linkDown`/`linkUp` pair). The ONU
   alarms use a vendor pair the appliance learns from the stream, so they clear from the third
   cycle onwards.
5. **An unplaced severity.** One cut-phase alarm (a rectifier fault) carries no severity and has no
   clear. It stays active and is counted as **unplaced** on the Overview: the appliance says it
   does not know rather than inventing a severity. Declaring a severity on its class in the console
   places it.

## Layout

```text
tests/lab/
├── README.md             this file
├── test_lab.py           the lab's guards (below)
├── run_local.py          the no-Docker path: appliance + two agents on loopback
├── control.py            cut / repair / status, from the repository root
├── docker-compose.yml    the Docker path; its header lists what it relaxes and why
├── Dockerfile.ne         the simulated network-element image (pysnmp only, no src/)
├── ne/
│   ├── agent.py          one network element: bind the address, follow the phase, send traps
│   ├── control.py        the phase file, written atomically with a sequence number
│   └── scenario.py       the scenario format, and the refusal of ground truth
├── scenarios/
│   └── pon_fiber_cut.json
├── state/                phase file and run descriptor (git-ignored)
└── logs/                 one log per process (git-ignored)
```

## Scenario format

`scenarios/*.json` holds hosts and **phases** (an operator triggers a phase; a phase is not a
timeline):

```json
{
  "hosts":  [{"id": "olt-a", "address": "127.0.0.2", "enterprise": 2011, "onus": ["1/1/1"]}],
  "phases": {
    "steady": {"repeat_every_s": 12.0, "events": []},
    "cut":    {"events": [{"at_s": 2.2, "host": "olt-a", "per_onu": true, "spread_s": 3.5,
                           "trap_oid": "1.3.6.1.6.3.1.1.5.3", "varbinds": []}]},
    "repair": {"events": []}
  }
}
```

* `at_s` is the offset from the start of the phase.
* `per_onu` fans one event out over the host's ONUs across `spread_s`, substituting `{onu}` in
  varbind values. The spread is even, not random, so two runs are comparable.
* **No ground truth.** The loader refuses a `truth` key at any depth. Generated traffic is
  traffic; only an operator's judgement in the console is evidence
  ([`PREREGISTRATION-0.10.0.md`](../../docs/analysis/PREREGISTRATION-0.10.0.md) §6).

## What the lab may not do

Asserted by `test_lab.py`:

* `src/netcorenoc/` never imports the lab (checked over the AST);
* the lab never publishes port 162 or 8080, and publishes 8088 on loopback only;
* the lab never mounts `netcorenoc-data`, the production volume;
* a scenario never carries ground truth, and replays identically every time.

## Two devices the NOC can log in to (ADR #469)

`noc_devices.py` is the NOC plane's lab: a MikroTik CRS326 and a Ciena 3930, each at its own
loopback address, answering SSH (exec and an interactive shell), SNMP v2c GET and sending the traps
of a fibre cut between them and of its repair. `cut` and `repair` also change what the devices
answer, so an agent that logs in after a cut sees the port down and the optical power gone. Usage
is in [`docs/simulate.md`](../../docs/simulate.md#two-devices-the-noc-can-log-in-to-adr-469);
`test_noc_devices.py` drives both devices with the appliance's own executor.


## An estate of three vendors, broken for hours (ADR #476)

`noc_estate.py` is the round that reviewed the console as its operators use it: six elements of
two customers on five links — a Huawei S6730 and NE40E (VRP), a MikroTik CRS326 and CCR2004
(RouterOS) and a Ciena 3930 and 5164 (SAOS 10) — each answering SSH and SNMP at its own loopback
address with its vendor's read-only commands (`noc_estate_cli.py`) and sending its vendor's traps.
A driver breaks and mends them as a network does: flaps (a Huawei end suppresses the port), CRC
errors, light that fades then a cut, management lost (an iptables DROP when run as root), power
lost, a hot CCR. `--soak 6h` runs incidents at random for six hours; every change and every trap
is a line of `state/truth.jsonl`, to compare with what the appliance shows.

    python tests/lab/noc_estate.py serve --password 'lab-Passw0rd!2026' --target 127.0.0.1:1162 \
        --soak 6h --seed 7
    python tests/lab/noc_estate.py ctl cut L3        # or flap L1 6, isolate 127.0.40.1, status…

Store each element's SSH password and SNMP community (`nocLab`) in *NOC → Secrets* with agent use
on. `test_noc_estate.py` drives a cut and its repair through the appliance's own executor.


## CaboHOC: a carrier's fibre, a customer who pushes, a proxy in front (ADRs #518-#521)

The round that ran a whole incident with real AI agents. `cabohoc.py` is three Nokia 1830 PSS
nodes of a US Midwest 100G ring — Chicago `cbh-chi-ols01` (127.0.70.1), Indianapolis
`cbh-ind-ols01` (127.0.70.2), Columbus `cbh-cmh-ols01` (127.0.70.3) — on three spans of leased
Zayo fibre, each a CaboHOC circuit (`CBH-100G-CHI-IND-0101`, `-IND-CMH-0102`, `-CMH-CHI-0103`).
Each answers read-only SSH as `noc-view` (`show alarms`, `show interface 1/2/L1`, `show log`…) and
sends linkDown/linkUp traps — to the NetCoreNOC proxy, since the nodes sit in a network the
appliance cannot reach. `labmail.py` is the customer's mailbox: SMTP (2525, TLS 2465) keeps what
the NOC sends, IMAP (1143, TLS 1993) serves the replies; give the appliance its CA
(`state/labmail/tls/ca.pem`) in `SSL_CERT_FILE`. Whoever plays the carrier answers with `reply`.

    CBH_LAB_PASSWORD='…' python tests/lab/cabohoc.py serve
    CBH_MAIL_PASSWORD='…' python tests/lab/labmail.py serve
    python tests/lab/cabohoc.py cut A-B --target 127.0.0.1:11162     # the proxy's listener
    python tests/lab/labmail.py list --to repairs@zayo.example
    python tests/lab/labmail.py reply 2 --sender 'Zayo Repair Desk <repairs@zayo.example>' \
        --body-file zayo.txt
    python tests/lab/cabohoc.py repair A-B --target 127.0.0.1:11162
    python tests/lab/cabohoc.py maintenance A-C --minutes 10 --target 127.0.0.1:11162

State is in `state/` (git-ignored). The round's findings, and what was changed for them, are
ADRs #518 to #521.
