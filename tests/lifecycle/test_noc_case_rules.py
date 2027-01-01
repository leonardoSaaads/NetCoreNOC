"""The case's rules without a database: its state machine, its clocks, its feed (ADRs #459-#461)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from netcorenoc.engine.noc import cases, feed, hearing, kpi
from netcorenoc.engine.noc.cases import CaseError

MIGRATIONS = Path(__file__).resolve().parents[2] / "src/netcorenoc/migrations"
MIGRATION = (MIGRATIONS / "0034_noc_cases.sql").read_text()
AGENTS_MIGRATION = (MIGRATIONS / "0037_noc_agents.sql").read_text()
HEARING_MIGRATION = (MIGRATIONS / "0040_noc_case_hearing.sql").read_text()
PAUSE_MIGRATION = (MIGRATIONS / "0042_noc_case_pause.sql").read_text()
TICKET_MIGRATION = (MIGRATIONS / "0065_plugin_tickets.sql").read_text()


def _check(column: str) -> set[str]:
    block = MIGRATION[MIGRATION.index(f"    {column} ") :]
    block = block[: block.index("),") + 1]
    return set(re.findall(r"'([a-z_]+)'", block))


def test_the_vocabularies_are_the_databases() -> None:
    # ADR #474 widened the statuses and the cycle reasons again (0040 replaces both CHECKs; the
    # last word is its, and it keeps every older one).
    assert _check("status") | {"pending_monitoring"} == set(cases.STATUSES)
    last = HEARING_MIGRATION.split("ADD CONSTRAINT noc_case_status_check")[1]
    assert set(re.findall(r"'([a-z_]+)'", last)) == set(cases.STATUSES)
    assert _check("priority") == set(cases.PRIORITIES)
    assert _check("resolution") == set(cases.RESOLUTIONS)
    # ADR #467 widened the cycle reasons (0037 replaces the CHECK), ADR #474 again (0040), and
    # ADR #478 again (0042: `access`); the last CHECK holds every reason the engine names.
    # ADR #481 again (0044: `customer_email`, a reply by email) and ADR #584 (0065: its ticket).
    later = {"escalated", "alarm", "access", "customer_email", "customer_ticket"}
    assert _check("reason") | later == set(cases.CYCLE_REASONS)
    assert "'escalated'));" in AGENTS_MIGRATION and "'escalated', 'alarm'));" in HEARING_MIGRATION
    last_reason = TICKET_MIGRATION.split("ADD CONSTRAINT noc_case_cycle_reason_check")[1]
    assert set(re.findall(r"'([a-z_]+)'", last_reason)) == set(cases.CYCLE_REASONS)
    assert _check("visibility") == set(feed.VISIBILITIES)
    for name, (_label, cap) in cases.FIELD_LIMITS.items():
        assert f"length({name}) <= {cap}" in MIGRATION, name


def test_the_state_machine() -> None:
    assert cases.transition("take", "queue") == "working"
    assert cases.transition("take", "pending_customer") == "working"
    assert cases.transition("pend", "working", to="pending_dispatch") == "pending_dispatch"
    assert cases.transition("release", "working") == "queue"
    assert cases.transition("resolve", "validate") == "resolved"
    with pytest.raises(CaseError) as refused:
        cases.transition("resolve", "queue")
    assert refused.value.status == 409
    with pytest.raises(CaseError) as wrong:
        cases.transition("pend", "working", to="resolved")
    assert wrong.value.status == 400
    with pytest.raises(CaseError):
        cases.transition("take", "closed")
    assert cases.super_state("pending_rca") == "pending" and cases.super_state("new") == "queue"
    assert [cases.priority_of(s) for s in ("critical", "major", "minor", "warning", None)] == [
        "critical",
        "major",
        "minor",
        "minor",
        "minor",
    ]


def test_what_a_case_must_carry() -> None:
    now = 1000.0
    full = {
        "title": "t",
        "description": "d",
        "executive_summary": "e",
        "current_analysis": "a",
        "noc_next_step": "n",
        "customer_next_step": "c",
        "next_update_at": now + 60,
    }
    assert cases.missing(full, "pending_customer", now=now) == []
    assert cases.missing({**full, "next_update_at": now - 1}, "pending_customer", now=now) == [
        "next_update_at"
    ]
    assert cases.missing({**full, "title": "  "}, "pending_customer", now=now) == ["title"]
    assert cases.missing(full, "resolved", now=now) == ["cause", "solution"]


def test_the_take_clock_counts_the_overrun() -> None:
    cycle = {"priority": "critical", "entered_at": 0.0, "taken_at": None, "ended_at": None}
    assert kpi.take(cycle, 600.0)["state"] == "running"
    late = kpi.take(cycle, 40 * 60.0)
    assert late["state"] == "late" and late["overrun_s"] == 15 * 60.0
    assert kpi.take({**cycle, "taken_at": 20 * 60.0}, 99e9)["state"] == "met"
    missed = kpi.take({**cycle, "taken_at": 30 * 60.0}, 99e9)
    assert missed["state"] == "missed" and missed["overrun_s"] == 5 * 60.0
    gone = kpi.take({**cycle, "ended_at": 99 * 60.0}, 99e9)
    assert gone["state"] == "withdrawn" and gone["overrun_s"] == 0.0
    assert kpi.take({**cycle, "priority": "minor"}, 0.0)["target_s"] == 2 * 3600.0


def test_the_document_clock_and_the_summary() -> None:
    taken = {"priority": "major", "entered_at": 0.0, "taken_at": 100.0, "ended_at": None}
    assert kpi.document({**taken, "taken_at": None}, 0.0) is None
    done = kpi.document({**taken, "documented_at": 1000.0}, 9e9)
    assert done is not None and done["state"] == "met"
    left = kpi.document({**taken, "documented_at": None, "left_at": 500.0}, 9e9)
    assert left is not None and left["state"] == "missed"
    total = kpi.summary(
        [
            {**taken, "documented_at": 200.0},
            {"priority": "critical", "entered_at": 0.0, "taken_at": 3600.0},
            {"priority": "minor", "entered_at": 0.0, "ended_at": 10.0},
        ],
        9e9,
    )
    assert total["cycles"] == 3 and total["take"]["met"] == 1 and total["take"]["missed"] == 1
    assert total["take"]["withdrawn"] == 1 and total["take"]["met_pct"] == 50.0
    assert total["take"]["overrun_s"] == 3600.0 - 25 * 60.0


def test_the_update_cadence_is_advice() -> None:
    case = {"status": "pending_customer", "priority": "critical", "next_update_at": 10_000.0}
    advice = kpi.cadence(case, 0.0)
    assert advice is not None and advice["beyond_cadence"] and not advice["overdue"]
    assert kpi.cadence({**case, "status": "queue"}, 0.0) is None
    for done in ("validate", "resolved", "closed"):
        met = kpi.cadence({**case, "status": done, "status_at": 9.0}, 0.0)
        assert met is not None and met["concluded"] and not met["overdue"], done
        assert met["next_update_at"] is None and met["at"] == 9.0


def test_addresses_are_shown_as_networks_wherever_they_sit() -> None:
    text = "LOS at 10.0.0.1, peer (10.0.0.77) and 2001:db8::1; ifIndex 3.4.5 stays"
    assert feed.mask_addresses(text) == (
        "LOS at 10.0.0.0/24, peer (10.0.0.0/24) and 2001:db8::/48; ifIndex 3.4.5 stays"
    )
    assert feed.mask_addresses("version 999.1.2.3 build") == "version 999.1.2.3 build"
    assert feed.mask_addresses("time 10:30 and port 1/1/3") == "time 10:30 and port 1/1/3"


def test_who_reads_a_post() -> None:
    noc = feed.Reader(ref="user:2", user_id=2, role="editor", works=True, admin=False)
    customer = feed.Reader(ref="user:3", user_id=3, role="viewer", works=False, admin=False)
    named = {"visibility": "specified", "author_ref": "user:2", "readers": [3]}
    assert feed.visible({"visibility": "internal", "author_ref": "user:9"}, noc)
    assert not feed.visible({"visibility": "internal", "author_ref": "user:9"}, customer)
    assert feed.visible(named, customer) and feed.visible(named, noc)
    assert not feed.visible({**named, "readers": [4], "author_ref": "user:9"}, customer)
    pending = {"status": "pending_customer", "owner_ref": "user:2"}
    assert feed.requeues(pending, author_kind="person", author_ref="user:3")
    assert not feed.requeues(pending, author_kind="person", author_ref="user:2")
    assert not feed.requeues(pending, author_kind="agent", author_ref="token:1")
    assert not feed.requeues({**pending, "status": "working"}, author_kind="person", author_ref="x")


def test_a_cut_pon_is_one_line_of_the_feed_and_not_a_list_of_its_onts() -> None:
    """Seen in the lab: seventeen alarms cleared and the sentence named the OLT's trap six times."""
    olt = {"element": "olt-1", "flapping": False}
    alarms = [
        {**olt, "what": "oltLos", "instance": "0/1/3"},
        *({**olt, "what": "ontLos", "instance": f"0/1/3/{n}"} for n in range(1, 17)),
        {**olt, "what": "ontLos", "instance": "0/1/3/17", "flapping": True},
        {**olt, "what": "coldStart", "instance": ""},
    ]
    assert hearing.sentence(hearing.News(cleared=tuple(alarms))) == (
        "Its alarms on the Broker — cleared: oltLos on olt-1 (0/1/3), "
        "ontLos on olt-1 (0/1/3/1, 0/1/3/2, 0/1/3/3 and 13 more), "
        "ontLos on olt-1 (0/1/3/17) [flapping], coldStart on olt-1."
    )
    many = [{**olt, "what": f"trap{n}", "instance": ""} for n in range(9)]
    assert hearing.sentence(hearing.News(joined=tuple(many))).endswith("trap5 on olt-1 and 3 more.")
