"""CaboHOC: three optical line systems in an isolated network, for the NOC's hardest lab.

CaboHOC is a fictional US carrier with a DWDM ring of three Nokia 1830 PSS-32 nodes — Chicago (A),
Indianapolis (B) and Columbus (C) — over fibre it leases from Zayo. The ring's three spans each
carry one of CaboHOC's 100G circuits:

    A cbh-chi-ols01 1/2/L1 ── CBH-100G-CHI-IND-0101 (Zayo OGYX/104477//ZYO) ── 1/2/L1 cbh-ind-ols01 B
    B cbh-ind-ols01 1/3/L1 ── CBH-100G-IND-CMH-0102 (Zayo OGYX/104478//ZYO) ── 1/2/L1 cbh-cmh-ols01 C
    C cbh-cmh-ols01 1/3/L1 ── CBH-100G-CMH-CHI-0103 (Zayo OGYX/104479//ZYO) ── 1/3/L1 cbh-chi-ols01 A

The nodes sit in a network the appliance cannot reach: their **traps** go to the NetCoreNOC proxy
in that network (``--target``), which forwards them over HTTPS. Each node answers **SSH** with a
1830 PSS-like CLI of read-only ``show`` commands — alarms, interfaces with their optical power, the
LLDP neighbours, the log — from one state file, so a span cut here is what an agent sees when it
logs in. Development tooling: never shipped, never imported by the product.

    python tests/lab/cabohoc.py serve --password 'Cbh-ViewOnly-2026!'   # the three nodes; Ctrl-C
    python tests/lab/cabohoc.py cut A-B --target 127.0.0.1:11162         # LOS both ends, traps
    python tests/lab/cabohoc.py repair A-B --target 127.0.0.1:11162      # light back, clears
    python tests/lab/cabohoc.py maintenance A-C --minutes 10 --target …  # cut now, repair later
    python tests/lab/cabohoc.py status
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import asyncssh

_HERE = Path(__file__).resolve()
for _base in _HERE.parents:
    if (_base / "tools" / "trap_replay.py").is_file():
        sys.path.insert(0, str(_base / "tools"))
        break

import trap_replay  # noqa: E402

STATE_DIR = _HERE.parent / "state" / "cabohoc"
USERNAME = "noc-view"
COMMUNITY = "cbh-traps"
LINK_DOWN, LINK_UP = "1.3.6.1.6.3.1.1.5.3", "1.3.6.1.6.3.1.1.5.4"
RELEASE = "23.6.0 (Build 1830PSS-R23.6.0-0141)"


@dataclass(frozen=True)
class Node:
    key: str
    name: str
    address: str
    site: str
    serial: str


@dataclass(frozen=True)
class Span:
    key: str
    a: str
    a_port: str
    z: str
    z_port: str
    circuit: str
    carrier: str
    km: float


NODES = {
    "A": Node(
        "A", "cbh-chi-ols01", "127.0.70.1", "Chicago, IL — 350 E Cermak Rd, Suite 6E", "NS2241A0731"
    ),
    "B": Node(
        "B",
        "cbh-ind-ols01",
        "127.0.70.2",
        "Indianapolis, IN — 733 W Henry St, Cage 412",
        "NS2241A0918",
    ),
    "C": Node(
        "C", "cbh-cmh-ols01", "127.0.70.3", "Columbus, OH — 555 Scherers Ct, Room 2", "NS2241A1102"
    ),
}
SPANS = {
    "A-B": Span(
        "A-B", "A", "1/2/L1", "B", "1/2/L1", "CBH-100G-CHI-IND-0101", "OGYX/104477//ZYO", 297.4
    ),
    "B-C": Span(
        "B-C", "B", "1/3/L1", "C", "1/2/L1", "CBH-100G-IND-CMH-0102", "OGYX/104478//ZYO", 281.9
    ),
    "A-C": Span(
        "A-C", "C", "1/3/L1", "A", "1/3/L1", "CBH-100G-CMH-CHI-0103", "OGYX/104479//ZYO", 571.2
    ),
}
#: The ifIndex the nodes give each line port (1/2/L1 -> 12, 1/3/L1 -> 13).
IF_INDEX = {"1/2/L1": 12, "1/3/L1": 13}
RX_OK = {"A-B": -14.62, "B-C": -13.88, "A-C": -19.41}


def ends(node: str) -> list[tuple[str, Span, str, str]]:
    """``(local port, span, far node, far port)`` for every line port of ``node``."""
    out = []
    for span in SPANS.values():
        if span.a == node:
            out.append((span.a_port, span, span.z, span.z_port))
        elif span.z == node:
            out.append((span.z_port, span, span.a, span.a_port))
    return sorted(out)


# -- state ------------------------------------------------------------------------------------------


def read_state(state_dir: Path = STATE_DIR) -> dict[str, Any]:
    try:
        return dict(json.loads((state_dir / "state.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        now = time.time()
        return {"spans": {k: {"state": "up", "since": now} for k in SPANS}, "log": []}


def write_state(state: dict[str, Any], state_dir: Path = STATE_DIR) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    temp = state_dir / "state.json.tmp"
    temp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    os.replace(temp, state_dir / "state.json")


def _stamp(epoch: float) -> str:
    return time.strftime("%Y/%m/%d %H:%M:%S", time.gmtime(epoch))


# -- the 1830 PSS CLI -------------------------------------------------------------------------------


def _alarms(node: Node, state: dict[str, Any]) -> list[str]:
    rows = []
    for port, span, _far, _far_port in ends(node.key):
        s = state["spans"][span.key]
        if s["state"] == "down":
            since = _stamp(s["since"])
            rows.append(
                f"{since}  MJ  {port:<8} LOS       Loss of signal on line port (OTS)       SA"
            )
            rows.append(
                f"{since}  MJ  {port}/OCH  OCI       Open connection indication            SA"
            )
            rows.append(
                f"{since}  MN  {port:<8} BDI-O     Backward defect indication (OTS)        NSA"
            )
    return rows


def show_alarms(node: Node, state: dict[str, Any]) -> str:
    rows = _alarms(node, state)
    head = (
        f"Active alarms on {node.name} — {len(rows)} alarm(s)\n"
        "Date/Time (UTC)      Sev Entity   Cond      Description                             SA\n"
        + "-" * 92
        + "\n"
    )
    return head + ("\n".join(rows) + "\n" if rows else "No active alarms.\n")


def show_interface(node: Node, port: str, state: dict[str, Any]) -> str | None:
    for local, span, far, far_port in ends(node.key):
        if local != port:
            continue
        s = state["spans"][span.key]
        down = s["state"] == "down"
        rx = (
            "-40.00 dBm (no light — below sensitivity -28.00 dBm)"
            if down
            else f"{RX_OK[span.key]:.2f} dBm"
        )
        return (
            f"Interface {port} ({span.circuit})\n"
            f"  Type              : OTS line port, 100G coherent (OT 130SCX10 / 11QPA4)\n"
            f"  Admin state       : Up\n"
            f"  Operational state : {'Down' if down else 'Up'}\n"
            f"  Last change       : {_stamp(s['since'])} UTC\n"
            f"  Tx optical power  : +1.20 dBm\n"
            f"  Rx optical power  : {rx}\n"
            f"  OSNR              : {'—' if down else '21.4 dB'}\n"
            f"  pre-FEC BER       : {'—' if down else '2.1E-05'}\n"
            f"  Far end           : {NODES[far].name} {far_port}\n"
            f"  Span              : {span.km} km, leased fibre — Zayo {span.carrier}\n"
            f"  Alarms            : {'LOS, OCI, BDI-O' if down else 'none'}\n"
        )
    return None


def show_interfaces(node: Node, state: dict[str, Any]) -> str:
    lines = ["Port      Admin  Oper   Rx(dBm)   Far end                    Circuit"]
    lines.append("1/1/C1    Up     Up     -3.10     client 100GE handoff       —")
    for port, span, far, far_port in ends(node.key):
        down = state["spans"][span.key]["state"] == "down"
        rx = "-40.00" if down else f"{RX_OK[span.key]:.2f}"
        lines.append(
            f"{port:<9} Up     {'Down' if down else 'Up':<6} {rx:<9} {NODES[far].name + ' ' + far_port:<26} {span.circuit}"
        )
    return "\n".join(lines) + "\n"


def answer(node: Node, line: str, state: dict[str, Any], started: float) -> tuple[str, int]:
    words = line.strip().split()
    low = [w.lower() for w in words]
    if low[:2] == ["show", "version"]:
        up = int(time.time() - started)
        return (
            f"System Name   : {node.name}\nSystem Type   : 1830 PSS-32\nRelease       : {RELEASE}\n"
            f"Serial        : {node.serial}\nUptime        : {up // 86400}d {up % 86400 // 3600}h "
            f"{up % 3600 // 60}m\n",
            0,
        )
    if low[:2] == ["show", "system"]:
        return (
            f"Name     : {node.name}\nLocation : {node.site}\nContact  : noc@cabohoc.example\n",
            0,
        )
    if low[:2] in (["show", "alarms"], ["show", "alarm"]) or low[:3] == [
        "show",
        "general",
        "alarms",
    ]:
        return show_alarms(node, state), 0
    if low[:2] in (["show", "interface"], ["show", "interfaces"]):
        if len(words) == 2 or low[2] in ("brief", "summary"):
            return show_interfaces(node, state), 0
        text = show_interface(node, words[2], state)
        return (text, 0) if text else (f"Error: interface {words[2]} does not exist\n", 1)
    if low[:3] == ["show", "lldp", "neighbors"] or low[:3] == ["show", "lldp", "neighbor"]:
        rows = ["Local port  Neighbor          Neighbor port  Age"]
        for port, span, far, far_port in ends(node.key):
            if state["spans"][span.key]["state"] == "up":
                rows.append(f"{port:<11} {NODES[far].name:<17} {far_port:<14} 12s")
        return "\n".join(rows) + "\n", 0
    if low[:2] == ["show", "log"]:
        mine = [e for e in state.get("log", []) if node.key in e["nodes"]][-15:]
        return "".join(f"{_stamp(e['at'])} {e['text']}\n" for e in mine) or "Log is empty.\n", 0
    return (
        f"Error: invalid command '{line.strip()}'. Try: show alarms | show interface [port] | show lldp neighbors | show log | show version\n",
        1,
    )


# -- SSH --------------------------------------------------------------------------------------------


class _Login(asyncssh.SSHServer):
    def __init__(self, password: str) -> None:
        self.password = password

    def begin_auth(self, username: str) -> bool:
        return True

    def password_auth_supported(self) -> bool:
        return True

    def validate_password(self, username: str, password: str) -> bool:
        return username == USERNAME and password == self.password


async def _session(process: Any, node: Node, state_dir: Path, started: float) -> None:
    prompt = f"{node.name}# "
    if process.command:
        text, status = answer(node, process.command, read_state(state_dir), started)
        process.stdout.write(text)
        process.exit(status)
        return
    process.stdout.write(f"Nokia 1830 PSS {RELEASE}\n{prompt}")
    try:
        async for line in process.stdin:
            if line.strip() in ("exit", "quit", "logout"):
                break
            if line.strip():
                process.stdout.write(answer(node, line, read_state(state_dir), started)[0])
            process.stdout.write(prompt)
    except asyncssh.BreakReceived:
        pass
    process.exit(0)


def host_key(state_dir: Path, node: Node) -> asyncssh.SSHKey:
    path = state_dir / f"{node.name}.key"
    if path.is_file():
        return asyncssh.read_private_key(str(path))
    key = asyncssh.generate_private_key("ssh-ed25519")
    state_dir.mkdir(parents=True, exist_ok=True)
    key.write_private_key(str(path))
    path.chmod(0o600)
    return key


async def serve(password: str, state_dir: Path, port: int) -> None:
    started = time.time()
    if not (state_dir / "state.json").exists():
        write_state(read_state(state_dir), state_dir)
    for node in NODES.values():

        def factory(process: Any, node: Node = node) -> Any:
            return _session(process, node, state_dir, started)

        await asyncssh.create_server(
            lambda: _Login(password),
            node.address,
            port,
            server_host_keys=[host_key(state_dir, node)],
            process_factory=factory,
        )
        sys.stdout.write(
            f"{node.name:<15} {node.address}:{port}  ssh user {USERNAME}  — {node.site}\n"
        )
    sys.stdout.flush()
    await asyncio.Event().wait()


# -- traps and state changes ------------------------------------------------------------------------


def _link_trap(trap: str, port: str, span: Span) -> bytes:
    index = IF_INDEX[port]
    uptime = int(time.monotonic() * 100) % 2**32
    return trap_replay.encode_trap(
        trap,
        [
            {"oid": f"1.3.6.1.2.1.2.2.1.1.{index}", "value": str(index), "kind": "int"},
            {"oid": f"1.3.6.1.2.1.2.2.1.7.{index}", "value": "1", "kind": "int"},
            {
                "oid": f"1.3.6.1.2.1.2.2.1.8.{index}",
                "value": "2" if trap == LINK_DOWN else "1",
                "kind": "int",
            },
            {"oid": f"1.3.6.1.2.1.31.1.1.1.1.{index}", "value": port},
            {
                "oid": f"1.3.6.1.2.1.31.1.1.1.18.{index}",
                "value": f"{span.circuit} Zayo {span.carrier}",
            },
        ],
        COMMUNITY,
        uptime,
    )


def change(
    span_key: str, to: str, target: tuple[str, int] | None, state_dir: Path, note: str = ""
) -> int:
    """Set a span up or down and send what both ends raise about it. Returns the traps sent."""
    span = SPANS[span_key]
    state = read_state(state_dir)
    now = time.time()
    state["spans"][span_key] = {"state": to, "since": now}
    word = "LOS raised — loss of signal" if to == "down" else "LOS cleared — signal restored"
    for node, port in ((span.a, span.a_port), (span.z, span.z_port)):
        state.setdefault("log", []).append(
            {"at": now, "nodes": [node], "text": f"{port} {word} ({span.circuit}){note}"}
        )
    write_state(state, state_dir)
    if target is None:
        return 0
    sender = trap_replay.Sender(target)
    try:
        for node, port in ((span.a, span.a_port), (span.z, span.z_port)):
            sender.send(
                NODES[node].address, _link_trap(LINK_DOWN if to == "down" else LINK_UP, port, span)
            )
            time.sleep(0.4)
        return sender.sent
    finally:
        sender.close()


def _target(text: str | None) -> tuple[str, int] | None:
    if not text:
        return None
    host, _, port = text.rpartition(":")
    return host or "127.0.0.1", int(port)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("action", choices=("serve", "cut", "repair", "maintenance", "status"))
    parser.add_argument("span", nargs="?", choices=tuple(SPANS))
    parser.add_argument("--password", default=os.environ.get("CBH_LAB_PASSWORD", ""))
    parser.add_argument("--port", type=int, default=22)
    parser.add_argument("--target", help="where the nodes send traps: the proxy, host:port")
    parser.add_argument("--minutes", type=float, default=10.0)
    parser.add_argument("--state-dir", type=Path, default=STATE_DIR)
    args = parser.parse_args()
    if args.action == "serve":
        if not args.password:
            parser.error("--password (or CBH_LAB_PASSWORD) is the nodes' SSH password")
        asyncio.run(serve(args.password, args.state_dir, args.port))
        return 0
    if args.action == "status":
        state = read_state(args.state_dir)
        for key, span in SPANS.items():
            s = state["spans"][key]
            sys.stdout.write(
                f"{key}  {s['state']:<5} since {_stamp(s['since'])}  {span.circuit}  Zayo {span.carrier}\n"
            )
        return 0
    if not args.span:
        parser.error("name the span: A-B, B-C or A-C")
    target = _target(args.target)
    if args.action == "maintenance":
        sent = change(args.span, "down", target, args.state_dir, " — carrier maintenance")
        sys.stdout.write(
            f"{args.span} down for maintenance, {sent} trap(s); back in {args.minutes} min\n"
        )
        sys.stdout.flush()
        time.sleep(args.minutes * 60)
        sent = change(args.span, "up", target, args.state_dir, " — carrier maintenance ended")
        sys.stdout.write(f"{args.span} up again, {sent} trap(s)\n")
        return 0
    sent = change(args.span, "down" if args.action == "cut" else "up", target, args.state_dir)
    sys.stdout.write(
        f"{args.span} {'down' if args.action == 'cut' else 'up'}, {sent} trap(s) sent\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
