"""The built-in trap pack: vendors' names and a default severity, with no operator input (ADR #400).

What is asserted:

* the pack ships, and knows the traps an operator names first — Huawei's `hwBoardFail`, the
  standard `linkDown` — with the vendor's own name and a severity;
* the objects those traps carry are named too, the maintainer's own examples included, at the
  column and at a table cell;
* the grading table reads names the way an operator would, and leaves a name it cannot read
  ungraded rather than guessing;
* the pack is the LOWEST rung: an operator's rule at any depth beats it, and the severity a trap
  carried beats its default;
* end to end, a trap that carries no severity is counted in its band, with provenance `builtin`;
* the build tool resolves a module the way the pack needs, IMPORTS and SMIv1 traps included;
* the vendors' own names pair a fault with its recovery in one module — `hwPortPhysicalDown` with
  `hwPortPhysicalUp`, Ciena's `…SignalDegradeSet` with `…Clear` — only where unambiguous, and end to
  end a Ciena port's recovery clears its fault the first time either is seen (ADR #475).
"""

from __future__ import annotations

import gzip
from pathlib import Path

import pytest

from netcorenoc.ingest.vocabulary import known_oids, trappack
from netcorenoc.ingest.wire.events import TrapEvent, Varbind
from netcorenoc.store import Store
from netcorenoc.store.network.class_rules import BUILTIN, Catalogue, Rule

import authutil
import util

HW_BOARD_FAIL = "1.3.6.1.4.1.2011.5.25.219.2.2.3"
LINK_DOWN = "1.3.6.1.6.3.1.1.5.3"
STD_SEV = "1.3.6.1.2.1.118.1.2.2.1.4"


def test_the_pack_ships_and_knows_the_traps_named_first() -> None:
    pack = trappack.pack()
    assert len(pack.notifications) > 10_000, "the shipped pack is empty or truncated"
    board = pack.notifications[HW_BOARD_FAIL]
    assert (board.name, board.module, board.vendor) == (
        "hwBoardFail",
        "HUAWEI-ENTITY-TRAP-MIB",
        "Huawei",
    )
    assert board.severity == "critical"
    assert pack.notifications[LINK_DOWN].name == "linkDown"
    assert pack.notifications[LINK_DOWN].severity == "major"
    vendors = {entry.vendor for entry in pack.notifications.values()}
    for vendor in ("Huawei", "Cisco Systems", "Juniper Networks", "Nokia (SR OS)", "ZTE", "H3C"):
        assert vendor in vendors, vendor


@pytest.mark.parametrize(
    ("oid", "name"),
    [
        # The maintainer's own examples (Huawei 9800).
        ("1.3.6.1.2.1.47.1.1.1.1.7", "entPhysicalName"),
        ("1.3.6.1.2.1.47.1.1.1.1.5", "entPhysicalClass"),
        ("1.3.6.1.4.1.2011.5.25.31.1.1.1.1.5", "hwEntityCpuUsage"),
        ("1.3.6.1.4.1.2011.5.25.31.1.1.1.1.3", "hwEntityStandbyStatus"),
        # A table cell names its column: the index arcs are dropped, one at a time.
        ("1.3.6.1.4.1.2011.5.25.31.1.1.1.1.5.16842753", "hwEntityCpuUsage"),
    ],
)
def test_the_varbinds_those_traps_carry_are_named(oid: str, name: str) -> None:
    assert known_oids.varbind_name(oid) == name


def test_an_arc_boundary_holds_for_object_names() -> None:
    """`…1.1.1.1.70` is not a cell of column `…1.1.1.1.7` — the lookup drops whole arcs."""
    assert trappack.object_name("1.3.6.1.2.1.47.1.1.1.1.70") != "entPhysicalName"


@pytest.mark.parametrize(
    ("name", "severity"),
    [
        ("hwBoardFail", "critical"),
        ("hwBoardFailResume", "cleared"),
        ("hwOnuLosTrap", "critical"),
        ("hwEponOltAlarmLosResumeTrap", "cleared"),
        ("jnxPowerSupplyFailure", "critical"),
        ("dyingGaspAlarm", "critical"),
        ("linkDown", "major"),
        ("linkUp", "cleared"),
        ("bgpBackwardTransNotification", "major"),
        ("jnxFanFailure", "major"),
        ("jnxOverTemperature", "major"),
        ("hwCPUUtilizationRisingAlarm", "minor"),
        ("risingAlarm", "minor"),
        ("fallingAlarm", "cleared"),
        ("authenticationFailure", "warning"),
        ("hwRadiusAuthServerDown", "major"),
        ("juniRadiusAuthClientNoServerAvailable", "major"),
        ("hh3cDhcpServer2AddrExhaustRecov", "cleared"),
        ("coldStart", "warning"),
        ("ciscoConfigManEvent", "warning"),
        # Nothing to read in the name: ungraded, never guessed.
        ("hwGtlInitial", None),
    ],
)
def test_the_grading_table_reads_names_as_an_operator_would(
    name: str, severity: str | None
) -> None:
    assert trappack.grade(name) == severity


def test_the_pack_is_the_lowest_rung_of_the_catalogue() -> None:
    pack = trappack.pack()
    bare = Catalogue([], pack).resolve(HW_BOARD_FAIL)
    assert (bare.name, bare.severity) == ("hwBoardFail", "critical")
    assert bare.name_rule is not None and bare.name_rule.source == BUILTIN
    # An operator's BRANCH rule, three arcs up, beats the pack's EXACT entry.
    branch = Rule(
        id=7,
        oid="1.3.6.1.4.1.2011.5.25.219",
        subtree=True,
        name=None,
        severity="minor",
        vendor=None,
        source="declared",
    )
    ruled = Catalogue([branch], pack).resolve(HW_BOARD_FAIL)
    assert ruled.severity == "minor" and ruled.severity_rule == branch
    assert ruled.name == "hwBoardFail", "a rule that only grades keeps the pack's name"
    # The trap's own word beats the pack's default; with no word, the default fills in.
    assert bare.rank_over(3) == 3
    assert bare.rank_over(None) == known_oids.severity_rank("critical")
    assert ruled.rank_over(3) == known_oids.severity_rank("minor")


async def test_a_trap_with_no_severity_is_graded_by_the_pack_end_to_end(store: Store) -> None:
    engine, queue, _app = await authutil.make_env(store)
    events = [
        TrapEvent(
            device="10.9.0.1",
            trap_oid=HW_BOARD_FAIL,
            instance="slot-3",
            ts=1_700_000_000.0,
            varbinds=[Varbind(oid="1.3.6.1.2.1.47.1.1.1.1.7.3", kind="str", value="slot-3")],
        ),
        # The trap's own word outranks the pack: this linkDown says `minor`, and is minor.
        TrapEvent(
            device="10.9.0.1",
            trap_oid=LINK_DOWN,
            instance="ge-0/0/1",
            ts=1_700_000_001.0,
            varbinds=[Varbind(oid=STD_SEV, kind="str", value="minor")],
        ),
    ]
    await util.drive(engine, queue, events)
    async with store.lock:
        census = await store.severity_census()
    assert census["placed"] == {"0": 1, "2": 1}, census
    assert census["provenance"]["builtin"] == 1 and census["provenance"]["standard"] == 1
    assert census["unplaced"] == 0


def test_the_build_tool_resolves_a_module_as_the_pack_needs(tmp_path: Path) -> None:
    import trappack_build as build

    # The module's opening line is assembled rather than written out, so this file does not itself
    # read as a MIB to the #339 guard in `test_supply_chain` — it is a fictitious module.
    opening = "ACME-MIB DEFINITIONS" + " ::= " + "BEGIN"
    (tmp_path / "ACME-MIB").write_text(
        opening
        + """
IMPORTS
    MODULE-IDENTITY, OBJECT-TYPE, NOTIFICATION-TYPE, enterprises FROM SNMPv2-SMI;
acme MODULE-IDENTITY
    LAST-UPDATED "202601010000Z"
    DESCRIPTION "a module whose first assignment the IMPORTS list must not swallow ::= { x 1 }"
    ::= { enterprises 2011 99 }
acmeObjects OBJECT IDENTIFIER ::= { acme 1 }  -- a comment ::= { acme 9 }
acmePortName OBJECT-TYPE
    SYNTAX OCTET STRING
    MAX-ACCESS read-only
    STATUS current
    DESCRIPTION "the port"
    ::= { acmeObjects 1 }
AcmeGrade ::= TEXTUAL-CONVENTION
    STATUS current
    DESCRIPTION "a word of its own"
    SYNTAX INTEGER { urgent(1), critical(2), major(3), minor(4), cleared(9) }
acmeAlarmSeverity OBJECT-TYPE
    SYNTAX AcmeGrade
    MAX-ACCESS read-only
    STATUS current
    DESCRIPTION "how bad"
    ::= { acmeObjects 2 }
acmeSlotIndex OBJECT-TYPE
    SYNTAX Integer32
    MAX-ACCESS read-only
    STATUS current
    DESCRIPTION "where"
    ::= { acmeObjects 3 }
acmeTrapTime OBJECT-TYPE
    SYNTAX TimeTicks
    MAX-ACCESS read-only
    STATUS current
    DESCRIPTION "when"
    ::= { acmeObjects 4 }
acmeTraps OBJECT IDENTIFIER ::= { acme 0 }
acmePortFail NOTIFICATION-TYPE
    OBJECTS { acmeTrapTime, acmeAlarmSeverity, acmeSlotIndex, acmePortName }
    STATUS current
    DESCRIPTION "a port failed"
    ::= { acmeTraps 1 }
acmeOldTrap TRAP-TYPE
    ENTERPRISE acme
    VARIABLES { acmePortName }
    DESCRIPTION "SMIv1"
    ::= 7
END
""",
        encoding="utf-8",
    )
    tree, found = build.scan([tmp_path])
    assert tree.oid("ACME-MIB", "acmePortFail") == "1.3.6.1.4.1.2011.99.0.1"
    assert tree.oid("ACME-MIB", "acmePortName") == "1.3.6.1.4.1.2011.99.1.1"
    kinds = {name: kind for _m, name, kind, _w, _o in found}
    assert kinds["acmePortFail"] == "v2" and kinds["acmeOldTrap"] == "v1:acme:7"
    out = tmp_path / "out"
    assert build.main(["build", str(out), str(tmp_path)]) == 0
    rows = gzip.decompress((out / "trappack.tsv.gz").read_bytes()).decode().splitlines()
    by_oid = {row.split("\t")[0]: row.split("\t") for row in rows}
    assert by_oid["1.3.6.1.4.1.2011.99.0.1"][1:] == [
        "acmePortFail",
        "ACME-MIB",
        "Huawei",
        "major",
    ]
    # RFC 3584: an SMIv1 trap's OID is enterprise.0.specific.
    assert "1.3.6.1.4.1.2011.99.0.7" in by_oid
    # What each value is for (ADR #620), with the numbers its MIB spells.
    columns = gzip.decompress((out / "trapcolumns.tsv.gz").read_bytes()).decode().splitlines()
    objects = "1.3.6.1.4.1.2011.99.1."
    assert [row.split("\t") for row in columns if row.startswith(objects)] == [
        [f"{objects}1", "name", ""],
        [f"{objects}2", "severity", "2=critical 3=major 4=minor 9=cleared"],
        [f"{objects}3", "place", ""],
        [f"{objects}4", "varies", ""],
    ]
    # A collection that dropped the module takes no name away from a pack that is added to.
    kept, empty = tmp_path / "kept", tmp_path / "empty"
    empty.mkdir()
    assert build.main(["build", "--keep", str(out), str(kept), str(empty)]) == 0
    assert (kept / "trappack.tsv.gz").read_bytes() == (out / "trappack.tsv.gz").read_bytes()
    # Deterministic: a second build writes the same bytes.
    first = (out / "trappack.tsv.gz").read_bytes()
    build.main(["build", str(out), str(tmp_path)])
    assert (out / "trappack.tsv.gz").read_bytes() == first


#: (fault, its recovery) as the vendors' MIBs name them; the round's lab sends every one.
HW = "1.3.6.1.4.1.2011.5.25."
CIENA = "1.3.6.1.4.1.1271.2.2.2.0."
VENDOR_PAIRS = [
    (HW + "129.2.5.1", HW + "129.2.5.2"),  # hwPortPhysicalDown / Up
    (HW + "219.2.4.5", HW + "219.2.4.6"),  # hwOpticalInvalid / Resume
    (HW + "41.3.31", HW + "41.3.32"),  # hwIfControlFlapSuppress / Resume
    (HW + "41.4.1", HW + "41.4.2"),  # hwIfMonitorCrcErrorRising / Resume
    (CIENA + "1", CIENA + "2"),  # cienaCesPortNotificationPortDown / Up
    (CIENA + "5", CIENA + "6"),  # …PortSignalDegradeSet / Clear
    # ADR #543: a BGP session lost / re-established — RFC 4273's pair, and the vendors' copies
    ("1.3.6.1.2.1.15.7.2", "1.3.6.1.2.1.15.7.1"),  # bgpBackwardTransition / bgpEstablished
    ("1.3.6.1.2.1.15.0.2", "1.3.6.1.2.1.15.0.1"),  # bgpBackwardTransNotification / …Established…
    ("1.3.6.1.4.1.9.9.187.0.6", "1.3.6.1.4.1.9.9.187.0.5"),  # cbgpPeer2…
    ("1.3.6.1.4.1.2636.5.1.1.1.0.2", "1.3.6.1.4.1.2636.5.1.1.1.0.1"),  # jnxBgpM2…
    ("1.3.6.1.4.1.30065.4.1.0.2", "1.3.6.1.4.1.30065.4.1.0.1"),  # aristaBgp4V2…
    # ADR #597: an optical network's own — the lab's repairs opened situations of their own
    ("1.3.6.1.4.1.9.9.138.2.0.1", "1.3.6.1.4.1.9.9.138.2.0.2"),  # ceAlarmAsserted / Cleared
    ("1.3.6.1.4.1.7483.2.1.12.3.0.101", "1.3.6.1.4.1.7483.2.1.12.3.0.102"),  # tnGeneric…RaisedNotif
]

#: Fault and recovery by name, for the forms of ADR #597 the pack repeats most.
NAMED_PAIRS = [
    ("tnGenericLossOfSignalRaisedNotif", "tnGenericLossOfSignalClearedNotif"),
    ("hwChassisIntrusion", "hwChassisIntrusionDeassert"),
    ("hw52DevMemUsageAlarm", "hw52DevMemUsageResume"),
    ("hwBfdSessDownTrap", "hwBfdSessUpTrap"),
    ("hwEmmEmuHardwareFaultTrap", "hwEmmEmuHardwareRecoverTrap"),
    ("snTrapChasPwrSupplyFailed", "snTrapChasPwrSupplyOK"),
    ("dot3adAggLinkDownNotification", "dot3adAggLinkUpNotification"),
    # ADR #620: a concentrator's servers, sessions and address pools, and an OLT's own card.
    ("hwRadiusAuthServerDownCp", "hwRadiusAuthServerUpCp"),
    ("juniRadiusAuthClientServerUnavailable", "juniRadiusAuthClientServerAvailable"),
    ("hwPPPMaxUserAlarm", "hwPPPMaxUserClearAlarm"),
    ("hh3cPPPLcpNegoFailed", "hh3cPPPLcpNegoResumed"),
    ("hh3cDhcpServer2AddrExhaust", "hh3cDhcpServer2AddrExhaustRecov"),
    ("hh3cNatIPPoolAddrUsageExceedTrap", "hh3cNatIPPoolAddrUsageRecoveryTrap"),
    ("card-Lost", "card-Detected"),
]


@pytest.mark.parametrize(("fault", "recovery"), NAMED_PAIRS)
def test_the_word_that_says_which_may_stand_before_the_ending(fault: str, recovery: str) -> None:
    by_name = {entry.name: oid for oid, entry in trappack.pack().notifications.items()}
    assert known_oids.clear_of(by_name[fault]) == by_name[recovery]


def test_a_word_is_a_recovery_only_beside_its_opposite() -> None:
    """`…RecordsAvailable` is news; `…ServerAvailable`, with `…ServerUnavailable` in its module, is
    the end of a fault (ADR #620)."""
    said = {entry.name: entry.severity for entry in trappack.pack().notifications.values()}
    assert said["juniRadiusAcctClientServerAvailable"] == "cleared"
    assert said["tmnxSysAppStatsWeekAvailable"] is None
    assert trappack.ends_its_opposite("peerConnectedTrap", {"peerDisconnectedTrap"})
    assert not trappack.ends_its_opposite("rogueOnuDetected", {"rogueOnuDetected"})


def test_a_numeric_severity_is_read_by_what_its_mib_says() -> None:
    column = "1.3.6.1.4.1.9.9.138.1.3.3.1.5"  # ceAlarmHistSeverity: 1 critical … 4 info
    read = known_oids.standard_severity
    assert read([{"oid": f"{column}.1040", "value": "1"}]) == ("critical", 0, f"{column}.1040")
    assert read([{"oid": f"{column}.1040", "value": "4"}]) is None, "info is not a severity here"
    assert read([{"oid": "1.3.6.1.4.1.9.9.138.1.3.3.1.50.1", "value": "1"}]) is None, "not a prefix"
    assert read([{"oid": "1.3.6.1.2.1.1.1.0", "value": "1"}]) is None


@pytest.mark.parametrize(("fault", "recovery"), VENDOR_PAIRS)
def test_the_vendors_names_pair_a_fault_with_its_recovery(fault: str, recovery: str) -> None:
    assert known_oids.clear_of(fault) == recovery
    assert known_oids.fault_of(recovery) == fault
    assert known_oids.clear_of(recovery) is None and known_oids.fault_of(fault) is None


def test_a_name_is_resolved_beside_the_module_that_uses_it(tmp_path: Path) -> None:
    """Two vendors ship a `HUAWEI-MIB`: by the first one found, 4 600 of Huawei's own objects got
    3Com's OIDs and were named nowhere (ADR #620)."""
    import trappack_build as build

    for folder, number in (("a", 43), ("b", 2011)):
        (tmp_path / folder).mkdir()
        for module, body in (
            ("SHARED-MIB", f"maker OBJECT IDENTIFIER ::= {{ enterprises {number} }}"),
            (f"{folder.upper()}-MIB", f"{folder}Port OBJECT IDENTIFIER ::= {{ maker 7 }}"),
        ):
            opening = f"{module} DEFINITIONS" + " ::= " + "BEGIN"
            (tmp_path / folder / module).write_text(f"{opening}\n{body}\nEND\n", encoding="utf-8")
    tree, _found = build.scan([tmp_path])
    assert tree.oid("A-MIB", "aPort") == "1.3.6.1.4.1.43.7"
    assert tree.oid("B-MIB", "bPort") == "1.3.6.1.4.1.2011.7"


def test_only_unambiguous_pairs_are_kept() -> None:
    pairs = trappack.clear_pairs()
    names = {oid: entry.name for oid, entry in trappack.pack().notifications.items()}
    by_name = {entry.name: oid for oid, entry in trappack.pack().notifications.items()}
    assert len(pairs) > 1000, "the pack's vendor pairs"
    # Huawei's stack link has two recoveries; neither is guessed, alternation decides.
    assert by_name["hwCssLinkDown"] not in pairs
    for fault, recovery in pairs.items():
        assert trappack.pack().notifications[recovery].severity == "cleared", names[recovery]
        assert trappack.pack().notifications[fault].severity != "cleared", names[fault]
        assert (
            trappack.pack().notifications[fault].module
            == trappack.pack().notifications[recovery].module
        )
    # The standards keep their own pair, whatever a vendor module says.
    assert known_oids.clear_of(LINK_DOWN) == "1.3.6.1.6.3.1.1.5.4"


async def test_a_vendor_recovery_clears_its_fault_the_first_time(store: Store) -> None:
    """Before ADR #475 a Ciena port's `PortUp` was an active alarm of its own — graded `cleared` —
    beside the `PortDown` it ended, until two alternations on one port taught the pair."""
    engine, queue, _app = await authutil.make_env(store)
    down, up = VENDOR_PAIRS[4]
    port = [Varbind(oid="1.3.6.1.4.1.1271.2.1.1.1.1", kind="str", value="3")]
    await util.drive(
        engine,
        queue,
        [
            TrapEvent(
                device="10.9.0.2", trap_oid=down, instance="3", ts=1_700_000_000.0, varbinds=port
            ),
            TrapEvent(
                device="10.9.0.2", trap_oid=up, instance="3", ts=1_700_000_004.0, varbinds=port
            ),
        ],
    )
    async with store.lock:
        cur = await store.conn.execute(
            "SELECT c.oid, a.status FROM alarm a JOIN alarm_class c ON c.id = a.class_id"
        )
        rows = {r["oid"]: r["status"] for r in await cur.fetchall()}
    assert rows == {down: "cleared"}, "the recovery cleared the fault and raised nothing itself"
