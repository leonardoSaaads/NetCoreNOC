"""Where a trap says the fault is, and whether it is over, by what the vendors' MIBs say (ADR #620).

What is asserted, with the columns each vendor's own notification lists:

* a place given in parts is all of them — an OLT's frame, slot, PON and ONT; a service's port and
  VLAN — so two ONTs of one PON are two alarms;
* what differs between a fault and its recovery names nothing: the time and the sequence number a
  Cisco ONS 15454, a Nokia 1830 or a GPON OLT sends first, an operational state, a severity;
* nor does the device's own MAC address, which Ciena sends in every trap;
* a number the MIB calls *cleared* ends the alarm, in a severity column or in a state column;
* end to end, a PON cut is one alarm for the PON and one for each ONT, and its repair clears them.
"""

from __future__ import annotations

import pytest

from netcorenoc.ingest.vocabulary import columns, known_oids
from netcorenoc.ingest.wire.events import TrapEvent, Varbind
from netcorenoc.ingest.wire.instance import instance_of
from netcorenoc.store import Store

import authutil
import util

HW = "1.3.6.1.4.1.2011."
FRAME, SLOT, PON = f"{HW}6.3.3.1.1.1", f"{HW}6.3.3.2.1.1", f"{HW}6.3.3.4.1.1"
ONT = f"{HW}5.100.1.1.1.5.1.1"
OLT_LOS, ONT_LOS = f"{HW}5.100.1.1.31.2.1.0.1", f"{HW}5.100.1.1.31.2.2.0.12"
CDATA = "1.3.6.1.4.1.34592.1.5.1.1.4.6."
FTTX = "1.3.6.1.4.1.17409.2.2.12.1.2."
ONS = "1.3.6.1.4.1.3607.6.10.20.30.20.1."
PSS = "1.3.6.1.4.1.7483.2.1.12."
CIENA = "1.3.6.1.4.1.1271."
SAP = "1.3.6.1.4.1.6527.3.1.2.4."
TUNNEL = "1.3.6.1.2.1.10.166.3.2.2.1."


def trap(*cells: tuple[str, object]) -> list[Varbind]:
    return [
        Varbind(oid=oid, kind="int" if isinstance(value, int) else "str", value=str(value))
        for oid, value in cells
    ]


def ons(time: int, state: int) -> list[Varbind]:
    """CERENT-454-MIB `lossOfSignal`: the state is 70 (critical) or 40 (cleared)."""
    row = "3.0"
    return trap(
        ("1.3.6.1.4.1.3607.6.10.100.10.20.0", time),
        (f"{ONS}80.{row}", state),
        (f"{ONS}20.{row}", 70),
        (f"{ONS}60.{row}", 1),
        (f"{ONS}30.{row}", 6),
        (f"{ONS}40.{row}", 20),
        (f"{ONS}50.{row}", 0),
        (f"{ONS}120.{row}", 50),
    )


def pss(number: int) -> list[Varbind]:
    """TROPIC-GENERIC-NOTIFICATION-MIB `tnGenericLossOfSignalRaisedNotif`: a 1830 PSS."""
    return trap(
        (f"{PSS}2.1.1.0", number),
        (f"{PSS}1.1.1.1.3.0", "1.3.6.1.4.1.7483.2.2.4.3.3.1.1.1.16908545"),
        (f"{PSS}1.1.1.1.4.0", "1/2/1"),
        (f"{PSS}1.1.1.1.5.0", 1798664404 + number),
    )


def cdata(state: int, onu: int = 12) -> list[Varbind]:
    """CDATA-GPON-MIB `gponAlarmNotification`: one notification for every fault."""
    return trap(
        (f"{CDATA}1.0", 5), (f"{CDATA}2.0", state), (f"{CDATA}4.0", 3), (f"{CDATA}5.0", onu)
    )


def fttx(number: int, severity: int) -> list[Varbind]:
    """NSCRTV-FTTX-GPON-MIB `gponAlarmNotification`: where is eight octets, in one value."""
    return trap(
        (f"{FTTX}7.0", number),
        (f"{FTTX}6.0", "07ea0c1e15000000"),
        (f"{FTTX}4.0", 16385),
        (f"{FTTX}1.0", "000100030000000c"),
        (f"{FTTX}5.0", severity),
    )


def ciena(severity: int, state: int) -> list[Varbind]:
    """CIENA-CES-PORT-MIB `cienaCesPortNotificationPortDown`."""
    port = f"{CIENA}2.1.1.1.2.1.1."
    return trap(
        (f"{CIENA}1.3.1.0", severity),
        (f"{CIENA}1.3.2.0", "00:23:8a:01:02:03"),
        (f"{port}6.7", 1),
        (f"{port}7.7", 1),
        (f"{port}8.7", 3),
        (f"{port}9.7", 7),
        (f"{CIENA}2.1.1.1.1.1.1.3.7", state),
    )


@pytest.mark.parametrize(
    ("fault", "recovery", "place"),
    [
        (ons(1, 70), ons(2, 40), "1/6/20/0"),
        (pss(1), pss(2), "1.3.6.1.4.1.7483.2.2.4.3.3.1.1.1.16908545"),
        (cdata(1), cdata(2), "3/12 type 5"),
        (fttx(1, 1), fttx(2, 6), "000100030000000c type 16385"),
        (ciena(3, 3), ciena(1, 2), "1/1/3/7"),
        # MPLS-TE-STD-MIB `mplsTunnelDown`: two states, and the tunnel in the row they stand in
        (
            trap((f"{TUNNEL}34.7.0.1.2", 1), (f"{TUNNEL}35.7.0.1.2", 2)),
            trap((f"{TUNNEL}34.7.0.1.2", 1), (f"{TUNNEL}35.7.0.1.2", 1)),
            "7.0.1.2",
        ),
    ],
    ids=["cisco-ons", "nokia-1830", "c-data", "nscrtv", "ciena", "mpls-tunnel"],
)
def test_a_fault_and_its_recovery_name_one_place(
    fault: list[Varbind], recovery: list[Varbind], place: str
) -> None:
    assert instance_of(fault) == place
    assert instance_of(recovery) == place


def test_a_service_is_its_port_and_its_vlan() -> None:
    """TIMETRA-SAP-MIB: a customer's number came first and was all of it, so every service of one
    customer was one alarm."""

    def sap(port: int, vlan: int) -> str:
        return instance_of(
            trap(
                (f"{SAP}1.3.1.1.1", 1),
                (f"{SAP}2.2.1.1.100", 100),
                (f"{SAP}3.2.1.1.100", port),
                (f"{SAP}3.2.1.2.100", vlan),
            )
        )

    assert sap(35684352, 10) == "1/100/35684352/10"
    assert sap(35684352, 20) != sap(35684352, 10)


@pytest.mark.parametrize(
    ("varbinds", "said"),
    [
        (cdata(2), "cleared"),
        (fttx(1, 6), "cleared"),
        (fttx(1, 2), "major"),
        (ons(1, 40), "cleared"),  # though it repeats `critical` in the clear
        (ons(1, 70), "critical"),
        (ciena(1, 2), "cleared"),
    ],
)
def test_a_number_says_how_bad_it_is_or_that_it_is_over(varbinds: list[Varbind], said: str) -> None:
    read = known_oids.standard_severity([{"oid": vb.oid, "value": vb.value} for vb in varbinds])
    assert read is not None and read[0] == said


def test_a_column_is_known_by_whole_arcs_and_the_rest_is_its_row() -> None:
    assert columns.role(f"{PON}.3") == columns.PLACE
    assert columns.role(f"{PON}1.3") is None, "another column, one digit longer"
    assert columns.row(f"{TUNNEL}35.7.0.1.2") == "7.0.1.2"
    assert columns.row(f"{PON}.0") == "", "a scalar has no row"
    assert columns.role("1.3.6.1.4.1.99999.1.1") is None and columns.row("1.3") == ""


async def test_a_pon_cut_is_an_alarm_for_each_ont_and_its_repair_clears_them(store: Store) -> None:
    """Seen in the lab: every ONT of an OLT was one alarm, `0` — the frame — and the first one
    back cleared it with the PON still cut."""
    engine, queue, _app = await authutil.make_env(store)
    recover = {OLT_LOS: f"{OLT_LOS[:-1]}2", ONT_LOS: f"{ONT_LOS[:-2]}13"}

    def says(oid: str, ts: float, *ont: int) -> TrapEvent:
        cells = [
            (f"{FRAME}.0", 0),
            (f"{SLOT}.0", 1),
            (f"{PON}.0", 3),
            *((f"{ONT}.0", n) for n in ont),
        ]
        varbinds = trap(*cells)
        return util.event(
            device="10.9.0.1",
            trap_oid=oid,
            instance=instance_of(varbinds),
            ts=ts,
            varbinds=varbinds,
        )

    async def alarms() -> dict[str, str]:
        cur = await store.conn.execute("SELECT instance, status FROM alarm ORDER BY id")
        return {r["instance"]: r["status"] for r in await cur.fetchall()}

    base = 1_800_000_000.0
    onts = range(1, 9)
    cut = [says(OLT_LOS, base), *(says(ONT_LOS, base + n / 10, n) for n in onts)]
    await util.drive(engine, queue, cut)
    assert await alarms() == {"0/1/3": "active", **{f"0/1/3/{n}": "active" for n in onts}}
    listed = await store.list_situations(status="new", limit=10)
    assert len(listed) == 1, "one cut, one situation"
    await util.drive(engine, queue, [says(recover[ONT_LOS], base + 60, 1)])
    assert [k for k, status in (await alarms()).items() if status == "cleared"] == ["0/1/3/1"]
    back = [says(recover[ONT_LOS], base + 61 + n / 10, n) for n in onts if n > 1]
    await util.drive(engine, queue, [says(recover[OLT_LOS], base + 61), *back])
    assert set((await alarms()).values()) == {"cleared"}
