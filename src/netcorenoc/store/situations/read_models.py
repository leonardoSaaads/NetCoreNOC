"""Four independent read models: the severity census, stats, the graph, the class catalogue.

(Plus quarantine, which is four lines of SQL and a projection.)

Each method here reads its own tables and calls nothing else in this module — which is what made
the v0.16.3 split obvious once it was looked for, and made the v0.20.0 one obvious for the second
time. The situation listing, its search filter and one situation's detail formed the first cluster
and are :mod:`netcorenoc.store.situations.situation_reads`; the timeline's two reads and their
shared scope builder were the second and are :mod:`netcorenoc.store.network.timeline_models`. What
is left is a plain
:class:`StoreBase` mixin of methods that share nothing but a table connection.

Every scoped read here is a v0.7.1 finding: F38 (``LIMIT`` bounds the *filtered* set, never the
global one) and F35 (the scope filter is on ``ne_id`` in SQL — a display string is never an
authorization key). ``ne_ids=None`` runs the unmodified v0.7.0 SQL, so parity is by construction.
"""

from __future__ import annotations

import hashlib
from typing import Any

from netcorenoc.ingest.vocabulary import known_oids
from netcorenoc.store.core.types import MAX_SCOPE_PARAMS
from netcorenoc.store.network.class_rules import ClassRuleMixin
from netcorenoc.store.situations.situations import LIVE

#: The highest rank the bundled vocabulary issues, **derived from the vocabulary** rather than
#: written as 4. `known_oids.SEVERITY_VOCAB` ranks `critical 0 … indeterminate/cleared 4`, and a
#: rank above this can only have come from `severity.py::_candidate_ranks`' `int` kind, where the
#: number is a vendor's own and means nothing until it is ordered against the others (F99).
#: `app/core/format.js` holds the same line as `VOCAB_MAX_RANK` and
#: `tests/correlation/test_severity.py` pins both against the vocabulary itself, so the two
#: languages cannot drift apart silently.
VOCAB_MAX_RANK = max(known_oids.SEVERITY_VOCAB.values())


# `_varbinds_of` was here until v0.21.0. It defended the census against a truncated `alarm.varbinds`
# blob, which mattered while the census re-parsed that blob on every row to find a severity word.
# D5 moved the placement to the ingest path and the census now reads three scalar columns, so there
# is no JSON on this route to fail — the defence protects nothing and is removed rather than kept
# as a helper nobody calls.


class ReadModelsMixin(ClassRuleMixin):
    """Inherits the catalogue (v0.22.0) because the census and the class list both resolve it."""

    async def severity_census(self, ne_ids: frozenset[int] | None = None) -> dict[str, Any]:
        """Active alarms by band, resolved **declared first, then learned** (v0.16.7, #312).

        The one number the Overview is arranged around, and the one thing no screen could answer:
        *how many active alarms are critical, and how many has the appliance not been able to
        place at all.*

        **Why ranks and not names.** The wire carries `{rank: count}` and never a band label,
        because `app/core/format.js` already owns the naming and a second one here is how two
        surfaces come to disagree about the same alarm. Ranks 0-`VOCAB_MAX_RANK` came from the
        bundled vocabulary or from an operator's declaration, which the route restricts to that same
        vocabulary; anything above is a vendor's own numbering (F99) and is counted apart under
        `vendor_scaled`, because placing it needs *that NE's* whole rank set and an aggregate does
        not have one.

        **`unplaced` is a first-class count, never a zero.** `engine/correlate/severity.py` refuses
        to name a severity two independent tests have not confirmed, and on the corpus this
        repository ships that refusal covers every alarm there is. A census that reported four
        zeros beside it would be describing a quiet network.

        **The declaration is read here, not written anywhere.** v0.16.3 stores an operator's
        severity as `label(kind='severity', target_id=<alarm class>)` and never touches
        `alarm.severity`, so precedence is a read-time decision (#284, #315) — the same one
        `situation_detail` and `app/core/format.js::severity` make.

        **The scope is a WHERE clause** (F35/F38). Every count here enumerates something an
        out-of-scope NE could contribute to, so leaving it global would hand a scoped viewer the
        volume oracle `scoped_stats` exists to close: a rising `unplaced` with nothing visible to
        explain it says *"a storm is happening somewhere you cannot see"*. `ne_ids=None` runs the
        unmodified statement, so parity is by construction.
        """
        # The declaration joined here is per alarm CLASS, which is what an operator declares: "this
        # kind of trap is critical". One row of `label` therefore moves every active alarm of that
        # class at once, and the panel's source line says so.
        select = (
            # nosec B608 - one fixed literal from `_label_join`; every other token here is a
            # column name written in this string.
            "SELECT s.label AS declared, a.severity AS placed, "  # nosec B608
            "a.severity_rank AS placed_rank, a.ne_id AS ne_id, "
            "a.severity_source AS source "
            # v0.22.0: the class OID, so the catalogue's rules can grade what nobody declared
            # per class (ADR #385). One join; the rules themselves are resolved once per class.
            ", c.oid AS class_oid "
            "FROM alarm a JOIN alarm_class c ON c.id=a.class_id "
            + self._label_join("s", "severity", "a.class_id")
        )
        # **v0.17.1: no GROUP BY, one row per active alarm** (DECISIONS #340). The standard read
        # resolved from the alarm's own varbinds, which are unique per row, so there was nothing
        # left to aggregate on.
        #
        # **v0.21.0 stops reading the varbinds at all** (#365). The provenance is now a column the
        # ingest path writes — D5 — so this read is three scalars per row instead of a JSON parse
        # and a vocabulary walk per row. Measured on the lab's own database amplified to **737
        # active alarms**, mean of 20 runs:
        #
        #     v0.20.0  (JSON parse per row)        5 105.2 us
        #     v0.21.0  (three scalar columns)      1 374.8 us     3.7x
        #
        # The saving is linear in the estate, and it is paid on a route the console polls every few
        # seconds. It is a **consequence** of D5 rather than its purpose: the reason the placement
        # moved to ingest is that the ingest path is where D4's severity rule is evaluated and
        # there is no census there.
        #
        # The GROUP BY did not come back with it. It could now — the fields are per-class again —
        # but the census counts ALARMS and grouping would count classes, which is a different
        # number with the same name.
        group = ""
        rows: list[Any]
        if ne_ids is None:
            cur = await self.conn.execute(f"{select}WHERE a.status='active'{group}")  # nosec B608
            rows = list(await cur.fetchall())
        elif not ne_ids:
            rows = []
        elif len(ne_ids) > MAX_SCOPE_PARAMS:
            # See MAX_SCOPE_PARAMS: an estate with more NEs in one scope than the store will bind is
            # filtered here rather than having its id list truncated, which would answer a
            # different question quietly. The same choice `timeline_marks` makes.
            cur = await self.conn.execute(f"{select}WHERE a.status='active'{group}")  # nosec B608
            rows = [r for r in await cur.fetchall() if r["ne_id"] in ne_ids]
        else:
            marks = ",".join("?" * len(ne_ids))
            cur = await self.conn.execute(
                f"{select}WHERE a.status='active' "  # nosec B608 - placeholders only
                f"AND a.ne_id IN ({marks}){group}",  # nosec B608 - placeholders only
                tuple(sorted(ne_ids)),
            )
            rows = list(await cur.fetchall())

        placed: dict[int, int] = {}
        # **The provenance breakdown** (v0.17.1, DECISIONS #341). Every placed alarm is counted in
        # exactly one of these, so they sum to `active - unplaced` and a reader can check that.
        # `declared` is kept at the top level too, because v0.16.7's console already reads it there
        # and this release does not get to move a key the previous one shipped.
        by_source: dict[str, int] = {
            "declared": 0,
            "imported": 0,
            "standard": 0,
            "learned": 0,
            "builtin": 0,  # v0.24.0 (ADR #400): the built-in trap pack's default
        }
        unplaced = vendor_scaled = declared_n = active = 0
        catalogue = await self.catalogue()
        for row in rows:
            active += 1
            # **The precedence chain, and it is the whole of #338**: declared > standard > learned.
            # A declared severity is a vocabulary token by construction — `POST /api/labels` refuses
            # anything `known_oids.severity_rank` cannot place — so this never invents a rank.
            declared = row["declared"]
            rank: int | None
            source: str
            rule = None if declared is not None else catalogue.resolve(row["class_oid"])
            if declared is not None:
                rank, source = known_oids.severity_rank(declared), "declared"
            elif (
                rule is not None
                and rule.severity_rule is not None
                and not (rule.is_default and row["source"] is not None)
            ):
                # v0.24.0 (ADR #400): the built-in pack's default is the lowest rung — it fills
                # in only where the trap carried no word and nothing was learned.
                # A rule on the class's OID or a branch above it (v0.22.0, ADR #385): the second
                # rung, below the per-class declaration and above anything the trap carried.
                rank, source = rule.severity_rank, rule.severity_rule.source
            elif row["source"] is not None:
                # **What the ingest path placed, and where it got it** (v0.21.0, D5). `standard`
                # is the trap's own word read in X.733's vocabulary — not an inference and not a
                # claim about a vendor: the device said `critical` and this believes it. `learned`
                # is the NE's confirmed severity field. The read no longer re-derives either;
                # `engine/correlate/severity.py::place` decided once, per trap, and wrote it down.
                rank, source = row["placed_rank"], str(row["source"])
            else:
                rank, source = None, "unplaced"
            if rank is None:
                # **`unplaced` stays a first-class count, never a zero** (prime directive 1). An
                # alarm whose trap carried no severity word, whose NE confirmed no severity field
                # and whose class nobody declared is counted here and rendered `—`.
                unplaced += 1
                continue
            by_source[source] += 1
            if source == "declared":
                declared_n += 1
            if rank > VOCAB_MAX_RANK:
                vendor_scaled += 1
            else:
                placed[int(rank)] = placed.get(int(rank), 0) + 1
        return {
            "active": active,
            # String keys, because this crosses JSON and an integer key would come back as one
            # anyway. The console reads them back with `Number(...)`.
            "placed": {str(rank): placed[rank] for rank in sorted(placed)},
            "unplaced": unplaced,
            "vendor_scaled": vendor_scaled,
            "declared": declared_n,
            # v0.17.1: where each placed severity came from. `vendor` is absent rather than zero —
            # #339 refuses to ship vendor rows this release, and a zero would read as "we looked and
            # found none" instead of "this arm is not built".
            "provenance": by_source,
        }

    async def stats(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for name, sql in (
            # v0.31.0 (ADR #452): `device` was a 1:1 copy of `ne` and is gone; same count.
            ("devices", "SELECT COUNT(*) FROM ne"),
            ("classes", "SELECT COUNT(*) FROM alarm_class"),
            ("active_alarms", "SELECT COUNT(*) FROM alarm WHERE status='active'"),
            # v0.16.0 (DECISIONS #254): the LIVE population, `new` and `open` alike. The
            # correlator creates `new`, so counting `open` alone would have reported zero on a
            # working appliance the moment this release shipped — and this number has always
            # meant "situations that have not left", which is what it still means.
            ("open_situations", f"SELECT COUNT(*) FROM situation WHERE {LIVE}"),  # nosec B608
            # v0.16.4: the two halves of that population, **counted rather than derived**.
            # The console's Situations screen shows them as cards, and the live list it holds is
            # capped at 50 rows — so counting the statuses there would report a floor and call it
            # a count, which is exactly the invented number decision 2 refuses one screen over.
            # Two more `COUNT(*)` over the same small table, on a route that already runs five.
            ("new_situations", "SELECT COUNT(*) FROM situation WHERE status='new'"),
            # v0.27.0 (ADR #428): proposals waiting for an operator's answer.
            ("pending_situations", "SELECT COUNT(*) FROM situation WHERE status='pending'"),
            ("working_situations", "SELECT COUNT(*) FROM situation WHERE status='open'"),
            ("quarantined", "SELECT COUNT(*) FROM quarantine"),
        ):
            cur = await self.conn.execute(sql)
            row = await cur.fetchone()
            assert row is not None
            out[name] = int(row[0])
        return out

    async def graph_snapshot(
        self, min_edge_n: float, broker_id: int | None = None
    ) -> dict[str, Any]:
        """The map: elements, their learned affinities and their cables — one broker's when it is
        named. The live stream sends this same object, so what it lacks the screen would lose.

        Each broker learns its own affinities (ADR #495), so an edge never joins two networks; the
        filter is in SQL so a broker's map reads that network's rows alone."""
        only, args = ("WHERE d.broker_id=? ", (broker_id,)) if broker_id is not None else ("", ())
        cur = await self.conn.execute(
            # nosec B608 - `_label_join` returns a fixed literal; every value in this statement is
            # a bound parameter or a column name.
            # v0.16.4 (F105, DECISIONS #292): `d.vendor` is gone from the projection. Nothing has
            # ever written it — 25 device rows and 0 vendors after 2 252 alarms — and the two
            # screens that rendered it are gone with it. The column stays in the schema, unread.
            # v0.31.0 (ADR #452): the node is the element itself — `device` was a 1:1 copy of
            # `ne` and is gone, so the label joins on the element's own id.
            "SELECT d.id, d.ip, l.label, "  # nosec B608
            "(SELECT COUNT(*) FROM alarm a WHERE a.ne_id=d.id AND a.status='active') "
            "AS active_alarms FROM ne d "
            + self._label_join("l", "ne", "d.id")
            + only
            + "ORDER BY d.id",
            args,
        )
        nodes = [dict(r) for r in await cur.fetchall()]
        cur = await self.conn.execute(
            # nosec B608 - two literals; the broker is a bound parameter, never part of the text
            "SELECT a_id, b_id, weight, n FROM edge WHERE kind='device' AND n>=? AND weight>0 "  # nosec B608
            + ("AND broker_id=? " if broker_id is not None else "")
            + "ORDER BY a_id, b_id",
            (min_edge_n, *args),
        )
        edges = [dict(r) for r in await cur.fetchall()]
        cables = await self.graph_cables(broker_id)  # type: ignore[attr-defined]  # ADR #608
        return {"nodes": nodes, "edges": edges, "cables": cables}

    async def list_classes(self) -> list[dict[str, Any]]:
        """Every learned alarm class, with what an operator declared about it (v0.16.3).

        `name` and `vendor` are derived from the `oid` rather than selected beside it — `0016`
        dropped both columns as stored derivations (DECISIONS #280) — and `severity` is the
        operator's declaration for the class, the same row `situation_detail` reads.
        """
        cur = await self.conn.execute(
            # nosec B608 - two fixed literals from `_label_join`.
            "SELECT c.id, c.oid, l.label, s.label AS severity FROM alarm_class c "  # nosec B608
            + self._label_join("l", "class", "c.id")
            + self._label_join("s", "severity", "c.id")
            + "ORDER BY c.id"
        )
        return [
            {
                **dict(r),
                "name": known_oids.trap_name(str(r["oid"])),
                "vendor": known_oids.vendor_of(str(r["oid"])),
                "severity_rank": (
                    known_oids.severity_rank(str(r["severity"]))
                    if r["severity"] is not None
                    else None
                ),
            }
            for r in await cur.fetchall()
        ]

    async def quarantine_groups(self, since: float, limit: int = 300) -> list[dict[str, Any]]:
        """ADR #516: refused datagrams since ``since``, by source and reason: how many, when the
        first and the last arrived. Metadata only, never a payload (F4)."""
        cur = await self.conn.execute(
            "SELECT source, split_part(reason, ':', 1) AS reason, count(*) AS count, "
            "min(received_at) AS first_at, max(received_at) AS last_at FROM quarantine "
            "WHERE received_at >= ? GROUP BY source, split_part(reason, ':', 1) "
            "ORDER BY count(*) DESC, source LIMIT ?",
            (since, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def list_quarantine(self, limit: int) -> list[dict[str, Any]]:
        """Quarantine metadata only — never the raw payload (F4)."""
        cur = await self.conn.execute(
            "SELECT id, source, reason, sha256, length, first8, sanitized, raw, received_at "
            "FROM quarantine ORDER BY received_at DESC, id DESC LIMIT ?",
            (limit,),
        )
        out: list[dict[str, Any]] = []
        for r in await cur.fetchall():
            row = dict(r)
            raw = row.pop("raw") or b""
            # Fallback for rows written before the F4 columns existed (v0.1.0 upgrades).
            row["sha256"] = row["sha256"] or hashlib.sha256(raw).hexdigest()
            row["length"] = row["length"] if row["length"] is not None else len(raw)
            row["first8"] = row["first8"] or raw[:8].hex()
            out.append(row)
        return out
