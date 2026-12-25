"""The append-only record of every operator gesture, and the derived name it reads.

**Migration `0014`, and the rule it inherits from `0008`.** `situation_alarm` stays the *current*
membership and this release mutates it; that is safe precisely because every gesture captures the
membership at the instant it happened. *"A moment not captured is not captured late — it is
captured never."* The snapshot lives in `situation_event_member` in the same shape
`feedback_member` has used since `0008`: ordered, positional, server-authoritative.

**Nothing here decides anything.** Which gestures assert something about a grouping, what
confidence does to a training row, and what a bag's provenance is worth are all the
pre-registration's questions and are answered in `engine/dataset/gestures.py` and in
`engine/model/training.py`. This module is SQL.

**No method here takes ``store.lock``.** That is this package's contract for callers
(`tests/store/test_store_concurrency.py` walks the MRO, so this module is covered by construction).
"""

from __future__ import annotations

import json
from typing import Any

from netcorenoc.crosscutting.shaping import derive_situation_name
from netcorenoc.store.core.base import StoreBase
from netcorenoc.store.core.sealing import open_person

__all__ = ["SituationEventMixin"]

#: The gestures that assert something about a **grouping**, and therefore the only ones that may
#: produce a link-training row. `manual_clear` and `self_clear` are deliberately absent:
#: `PREREGISTRATION-0.16.0.md` §1 extends `incumbent_linked`'s prohibition to *any signal that is
#: not an assertion about a grouping*, and a zombie clear is a fact about an alarm's lifecycle.
#:
#: Here rather than in the caller so the prohibition is one literal a guard can read, rather than a
#: condition written out at each of four call sites.
ASSERTING_KINDS: frozenset[str] = frozenset({"verdict", "move", "merge", "operator_split"})


#: The columns `gesture_positive_pairs` returns, shared by the two branches below so the union's
#: halves cannot drift apart into different shapes.
_GESTURE_PAIR_COLUMNS = (
    "e.id AS event_id, e.kind, e.confidence, e.situation_id, "
    "e.at AS label_at, e.acquisition_channel, "
    "p.id AS pair_id, p.delta_t_s, p.class_affinity, p.entity_affinity, "
    "p.incumbent_linked, p.evaluated_at"
)


def _gesture_branch(first: str, second: str) -> str:
    """One ordering of the pair, as a join an index can serve.

    `first`/`second` are column names this module supplies from a two-element literal tuple — no
    caller reaches them, so there is no interpolation of anything a request could influence.
    """
    # nosec B608 - `first`/`second` are the two literals the call sites below pass and are not
    # reachable from a request; `_GESTURE_PAIR_COLUMNS` is a module constant. No value a caller
    # can influence is interpolated here, and the test below asserts the branches' shape.
    return (
        f"SELECT {_GESTURE_PAIR_COLUMNS} FROM situation_event e "  # nosec B608
        "JOIN situation_event_member sm ON sm.event_id = e.id AND sm.source = 'server' "
        "JOIN situation_event_member pm ON pm.event_id = e.id AND pm.source = 'peer' "
        f"JOIN dataset_pair p ON p.{first} = sm.alarm_id AND p.{second} = pm.alarm_id "
        "WHERE p.lifecycle = 'dataset' "
        "  AND e.produces_training_rows "
        "  AND e.kind IN ('move', 'merge') "
        "  AND (e.kind = 'merge' OR sm.alarm_id = e.alarm_id"
        # v0.29.0 (`0028`): a move of several alarms is one event with `alarm_id` NULL, and its
        # moved set is listed in `situation_event_moved`. A primary-key lookup, not a scan.
        "       OR EXISTS (SELECT 1 FROM situation_event_moved mv"
        "                  WHERE mv.event_id = e.id AND mv.alarm_id = sm.alarm_id))"
    )


#: **A union of two indexable joins, not one join with an `OR`** (v0.19.0, F140).
#:
#: The pair has to be matched in both orders, because `dataset_pair` records `(alarm_a, alarm_b)`
#: as the window alarm and the newly activated one — an ordering that is a fact about capture and
#: not about the assertion. Expressing that as `OR` **inside the join condition** left SQLite with
#: no way to use an index for either side: it drove the join from the member rows and, for each
#: one, searched `idx_pair_sink` on `lifecycle` alone, which matches every row in the sink.
#:
#: Measured on a live appliance, 222 050 sink pairs against 4 614 member rows, returning 0 rows:
#:
#: =================  ==============  ==============
#: ..                 `OR` in a join  `UNION ALL`
#: without the index  176.550 s       220.591 s
#: with the index     175.345 s       **0.003 s**
#: =================  ==============  ==============
#:
#: Both halves are load-bearing and neither is worth anything alone, which is why migration
#: `0018` and this rewrite ship together. The trainer calls this on every training tick, so an
#: appliance with a real corpus was spending three minutes of every five inside it.
#:
#: `ORDER BY` is outside the union and names the output aliases, so the ordering is still the
#: `(event, pair)` order the training rows depend on rather than the planner's.
_GESTURE_PAIRS_SQL = (
    "SELECT * FROM ("  # nosec B608 - module constants only; see `_gesture_branch` above
    + _gesture_branch("alarm_a", "alarm_b")
    + " UNION ALL "
    + _gesture_branch("alarm_b", "alarm_a")
    + ") ORDER BY event_id, pair_id"
)


class SituationEventMixin(StoreBase):
    # -- the derived name -----------------------------------------------------------------------

    async def refresh_derived_name(self, situation_id: int) -> str:
        """Recompute `situation.derived_name` from the current membership. Returns the new value.

        **Called by the statement group that changed the membership, and by nothing else**
        (DECISIONS #257). That is what makes "never stale" structural rather than promised: there
        is no path that changes `situation_alarm` without passing through a caller of this, and
        `tests/lifecycle/test_lifecycle.py::test_the_derived_name_tracks_membership_and_cannot_go_stale`
        drives one of them through its route and recomputes every name in the tree afterwards.

        One aggregate query, and it reads **device addresses** rather than labels — an operator's
        device label is free text, and folding it into a name the server computed would make an
        operator's own words indistinguishable from a projection. `DISTINCT` because the name's
        four forms turn on how many *devices* are involved, not how many rows.
        """
        # One pass over the membership (ADR #452): the member count, the device count — distinct
        # `ne_id`, which is distinct addresses, `ne.ip` being unique — and three addresses.
        #
        # Only ever three addresses are needed: the four forms turn on "one device", "exactly two
        # devices", and "more than two", and the widest form names the lowest address and counts
        # the rest. `LIMIT 3` is what keeps this bounded on a 500-device storm rather than reading
        # every member's address to throw all but one away.
        #
        # The three are the lowest **as strings**, byte order (`COLLATE "C"`), because that is the
        # order `derive_situation_name` sorts by: `ne.ip` is `inet`, and ordering by the column
        # itself would pick the three lowest numerically and name a different "lowest" address.
        cur = await self.conn.execute(
            "WITH m AS MATERIALIZED (SELECT a.ne_id FROM situation_alarm sa "
            "JOIN alarm a ON a.id = sa.alarm_id WHERE sa.situation_id = ?), "
            "nes AS (SELECT DISTINCT ne_id FROM m) "
            "SELECT (SELECT COUNT(*) FROM m), (SELECT COUNT(*) FROM nes), "
            'ARRAY(SELECT DISTINCT host(d.ip) COLLATE "C" AS ip FROM ne d '
            "JOIN nes ON nes.ne_id = d.id ORDER BY ip LIMIT 3)",
            (situation_id,),
        )
        counts = await cur.fetchone()
        assert counts is not None
        members = int(counts[0])
        addresses = [str(ip) for ip in counts[2]]
        name = derive_situation_name(addresses, members, device_count=int(counts[1]))
        await self.conn.execute(
            "UPDATE situation SET derived_name = ? WHERE id = ?", (name, situation_id)
        )
        return name

    async def set_operator_name(self, situation_id: int, name: str | None, ts: float) -> bool:
        """An operator's own name for a situation. **The only writer of `operator_name`.**

        `None` clears it and the derived name shows through again — a rename is a label and an
        operator may withdraw one. Returns False when the situation does not exist, which the
        caller turns into the same 404 an out-of-scope one takes.

        No model reaches this method, in this release or through any path it adds
        (`tests/dataset/test_gesture_boundary.py::test_no_server_derivation_reaches_operator_name`).
        A model writing *"fibre cut"* above a grouping the operator is about to judge contaminates
        that judgement, which is the `incumbent_linked` mistake in a new register.
        """
        cur = await self.conn.execute(
            "UPDATE situation SET operator_name = ?, updated_at = ? WHERE id = ? RETURNING id",
            (name, ts, situation_id),
        )
        return await cur.fetchone() is not None

    # -- the snapshot, and how the bag was held together -----------------------------------------

    async def situation_member_ids(self, situation_id: int) -> list[int]:
        """The situation's members as an **ordered** list of alarm ids.

        `ORDER BY alarm_id` — stable, unique, and a property of the data rather than of the query
        planner, which is the same reason `labelled_pairs` orders by `(f.id, p.id)`. The bag is
        ordered because the position is part of the record and cannot be recomputed, so the order
        has to be one a later reader can reproduce.
        """
        cur = await self.conn.execute(
            "SELECT alarm_id FROM situation_alarm WHERE situation_id=? ORDER BY alarm_id",
            (situation_id,),
        )
        return [int(row[0]) for row in await cur.fetchall()]

    async def bag_links(self, situation_id: int) -> tuple[list[tuple[int, int]], list[float]]:
        """The links **inside** the current membership, as edges and scores.

        Filtered to pairs whose two endpoints are both current members, because after an operator
        move they need not be: a `link` records what the correlator computed and this release does
        not delete one, so a situation can hold a link to an alarm that has left. Its arithmetic is
        still true and still worth keeping; it is simply not a statement about *this* bag any more.

        The same filter the detail view applies, so the provenance recorded beside a gesture and the
        soundness summary the operator was reading are computed over one set of links rather than
        two that can disagree.
        """
        cur = await self.conn.execute(
            "SELECT l.alarm_a, l.alarm_b, l.score FROM link l "
            "WHERE l.situation_id=? "
            "  AND EXISTS (SELECT 1 FROM situation_alarm m "
            "               WHERE m.situation_id=l.situation_id AND m.alarm_id=l.alarm_a) "
            "  AND EXISTS (SELECT 1 FROM situation_alarm m "
            "               WHERE m.situation_id=l.situation_id AND m.alarm_id=l.alarm_b) "
            "ORDER BY l.id",
            (situation_id,),
        )
        rows = await cur.fetchall()
        return [(int(r[0]), int(r[1])) for r in rows], [float(r[2]) for r in rows]

    async def situation_threshold(self, situation_id: int) -> float | None:
        """The threshold **this situation's** links had to clear, from the configuration that
        formed it rather than from the active one (F84's rule, DECISIONS #247).

        `None` when the situation predates scorer provenance or its configuration row is gone —
        never a default, because a margin computed against a threshold the server guessed would be
        worse than one it says it does not have.
        """
        cur = await self.conn.execute(
            "SELECT c.threshold FROM situation s JOIN scorer_config c ON c.id = s.scorer_config_id "
            "WHERE s.id = ?",
            (situation_id,),
        )
        row = await cur.fetchone()
        if row is not None:
            return float(row[0])
        # v0.26.0: a situation a trained model formed has no scorer configuration; each of its
        # links carries its own explanation, threshold included (`correlate.explained_terms`).
        cur = await self.conn.execute(
            "SELECT terms FROM link WHERE situation_id = ? AND terms IS NOT NULL "
            "ORDER BY id LIMIT 1",
            (situation_id,),
        )
        row = await cur.fetchone()
        if row is None:
            return None
        threshold = json.loads(str(row[0])).get("threshold")
        return float(threshold) if isinstance(threshold, (int, float)) else None

    # -- the event log --------------------------------------------------------------------------

    async def add_situation_event(self, **fields: Any) -> int:
        """One gesture, appended. Returns the event id.

        `**fields` for the reason `add_observation` and `open_capture_run` take them: the caller in
        `engine/dataset/gestures.py` is the one place that knows which columns a *kind* of gesture
        carries, and enumerating nine optional parameters here would put that knowledge in two
        places. The `CHECK` constraints in `0014` are what refuse a malformed row.
        """
        columns = ", ".join(fields)
        marks = ", ".join("?" * len(fields))
        cur = await self.conn.execute(
            f"INSERT INTO situation_event ({columns}) VALUES ({marks}) RETURNING id",  # nosec B608
            tuple(fields.values()),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def add_event_members(self, event_id: int, source: str, alarm_ids: list[int]) -> None:
        """The ordered snapshot, server-authoritative. `source` is `server` or `peer`.

        An **empty** ``alarm_ids`` writes nothing and that is correct rather than a case to guard
        against: a gesture on a situation whose members have all been moved away genuinely has an
        empty bag, and recording zero rows is how that population becomes countable — the reasoning
        `add_feedback_members` gives for the label bag, one table over.
        """
        if not alarm_ids:
            return
        await self.conn.executemany(
            "INSERT INTO situation_event_member (event_id, source, position, alarm_id) "
            "VALUES (?, ?, ?, ?)",
            [(event_id, source, index, alarm) for index, alarm in enumerate(alarm_ids)],
        )

    async def add_event_moved(self, event_id: int, alarm_ids: list[int]) -> None:
        """The alarms one multi-alarm `move` carried (v0.29.0, `0028`). Order is not evidence."""
        await self.conn.executemany(
            "INSERT INTO situation_event_moved (event_id, alarm_id) VALUES (?, ?) "
            "ON CONFLICT DO NOTHING",
            [(event_id, alarm) for alarm in alarm_ids],
        )

    async def event_moved(self, event_id: int) -> list[int]:
        """The moved set of one event: `[alarm_id]` for a single move, the listed set otherwise."""
        cur = await self.conn.execute(
            "SELECT alarm_id FROM situation_event_moved WHERE event_id=? ORDER BY alarm_id",
            (event_id,),
        )
        listed = [int(row[0]) for row in await cur.fetchall()]
        if listed:
            return listed
        cur = await self.conn.execute(
            "SELECT alarm_id FROM situation_event WHERE id=? AND alarm_id IS NOT NULL", (event_id,)
        )
        row = await cur.fetchone()
        return [] if row is None else [int(row[0])]

    async def event_members(self, event_id: int, source: str) -> list[int]:
        """One snapshot, in its recorded order. The evidence half of an event."""
        cur = await self.conn.execute(
            "SELECT alarm_id FROM situation_event_member WHERE event_id=? AND source=? "
            "ORDER BY position",
            (event_id, source),
        )
        return [int(row[0]) for row in await cur.fetchall()]

    async def situation_events(self, situation_id: int) -> list[dict[str, Any]]:
        """One situation's history, oldest first. **The five columns the console renders.**

        Both directions: a `move` is recorded on the situation the alarm **left**, and the
        destination's history would otherwise say nothing about an alarm that arrived by an
        operator's hand rather than by the correlator's.

        `SELECT *` deliberately not: this feeds `GET /api/situations/{sid}`, which a **scoped**
        editor may read, and the row carries `alarm_id`, `peer_situation_id` and two membership
        digests. Serving those would let a scoped reader learn about members and situations the
        redaction elsewhere is careful never to name — the whole of `project_situation_detail`'s
        discipline, undone by a history panel. What an operator needs to read the card is *what
        happened, when, who did it, and how sure they were*, and that is what this returns.

        The full row is `situation_event` itself and is read by the census and the dataset reports,
        which are `admin`-only and emit aggregates.

        **v0.16.1 adds a fifth column, and it is a display name rather than an identity.** The
        history said `by user:2` — correct, unforgeable, and unhelpful to a human reading their own
        work (`docs/plans/v0.16.1-visualisation.md` §5). `actor` is unchanged and stays the record;
        `actor_name` is the username **if that account still exists**, and `NULL` if it does not or
        if the actor was a service token. A deleted account therefore falls back to the reference
        rather than to an invented name, which is `0011`'s rule that *unknown is not a value you
        may fill in*, applied to a person.

        Who may **read** the name is not decided here: `shaping.FIELD_RULES` owns field-level
        authorization and now carries `actor_name`, so a viewer receives the reference and an
        editor receives the name. One decision site, and the day that rule moves the history moves
        with it (DECISIONS #269).
        """
        cur = await self.conn.execute(
            "SELECT e.kind, e.at, e.actor, e.confidence, u.username AS actor_name, "
            # v0.25.0 (ADR #401): the person's display name and photo digest, shaped like the name.
            "       u.display_name AS actor_display, a.sha256 AS actor_avatar, "
            # v0.29.0: how many alarms one `move` carried — a count, never an id (`0028`).
            "       CASE WHEN e.kind = 'move' AND e.alarm_id IS NULL THEN "
            "            (SELECT COUNT(*) FROM situation_event_moved mv WHERE mv.event_id = e.id) "
            "            WHEN e.kind = 'move' THEN 1 END AS moved "
            "FROM situation_event e "
            "LEFT JOIN app_user u ON 'user:' || u.id = e.actor "
            "LEFT JOIN user_avatar a ON a.user_id = u.id "
            "WHERE e.situation_id=? OR e.peer_situation_id=? ORDER BY e.at, e.id",
            (situation_id, situation_id),
        )
        return [open_person(dict(row)) for row in await cur.fetchall()]

    async def gesture_positive_pairs(self) -> list[dict[str, Any]]:
        """The **positive** pair assertions the label surface has no shape for. One query.

        Two gestures reach here, and the plan's §2 says exactly what each asserts:

        * **`move`** — the moved alarm against every member of the situation it **joined**. The
          negative half (against the members it left) is a `split` on the source situation with the
          alarm marked, written through the ordinary label path, so it arrives via
          `labelled_pairs`. This is the other half, and a build that recorded only the negative
          would have thrown away the release's own product.
        * **`merge`** — every **cross** pair between the two bags. A `confirm` on the merged
          situation would have asserted every pair *inside each original bag* positive too, which
          the operator did not say, so a merge writes no label at all and its assertion lives here.

        `situation_event_member` is joined twice, `server` against `peer`, and the pair is matched
        in **both orders** because `dataset_pair` records `(alarm_a, alarm_b)` as the window alarm
        and the newly activated one — an ordering that is a fact about capture, not about the
        assertion. For a `move` the server side is narrowed to the moved alarm; for a `merge` it is
        the whole bag, which is what makes one query serve both.

        Filters, and each is the plan's rather than a convenience:

        * `produces_training_rows` — the stored form of §1's prohibition, so a `manual_clear`
          or a `self_clear` cannot reach a scorer even if a future kind is added carelessly;
        * `lifecycle = 'dataset'` — a pair still in the sink was never promoted, and asserting
          about features nothing promoted would be asserting about rows the corpus does not hold.

        `ORDER BY e.id, p.id` — both stable and unique, so the training row order is a property of
        the data rather than of the query planner, exactly as `labelled_pairs` orders.
        """
        cur = await self.conn.execute(_GESTURE_PAIRS_SQL)
        return [dict(row) for row in await cur.fetchall()]

    async def event_counts_by_channel(self) -> dict[str, int]:
        """Gestures per `acquisition_channel`. **Reported separately and never averaged.**

        DECISIONS #126, and `PREREGISTRATION-0.16.0.md` §2 restates it for the three channels this
        release adds: a merge selects for a different population from the one an operator browses,
        and blending them destroys the bias characterisation retroactively — including for rows
        already written.
        """
        cur = await self.conn.execute(
            "SELECT COALESCE(acquisition_channel, '(none)'), COUNT(*) FROM situation_event "
            "GROUP BY 1 ORDER BY 1"
        )
        return {str(row[0]): int(row[1]) for row in await cur.fetchall()}
