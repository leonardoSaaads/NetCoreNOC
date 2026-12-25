"""Situations: open, join, merge, close, and the link rows that justify a grouping.

**v0.16.0 — the state machine (migration `0014`, DECISIONS #253, #254, #259).** `status` is
`new | open | resolved`, and a second column records *why* a situation left:

    status      new | open | resolved
    resolution  operator | self_cleared | idle | merged | manual_clear | unattributed

`status` stays small because it is what the three console tabs render. `resolution` carries the
fact, and the fact is what an ISP manager auditing two months later actually needs: *"the network
fixed it"*, *"an operator judged it"* and *"nobody looked at it for an hour"* were one value before
this release and no column distinguished them.
"""

from __future__ import annotations

from typing import Any

from netcorenoc.store.situations.situation_events import SituationEventMixin

#: The two live states. A situation that has not left is `new` (nobody has looked at it) or `open`
#: (an operator is working it), and **every reader that used to ask for `open` asks for both** —
#: the idle sweep, the engine's state reload, the scope resolution and the `open_situations` stat.
#: Counting `open` alone would have reported zero on a working appliance the moment v0.16.0
#: shipped, because the correlator creates `new` (DECISIONS #254).
#:
#: Written as a SQL fragment rather than assembled per call site: one literal, no placeholders to
#: get wrong, and `tests/store/test_store.py::test_every_live_situation_query_uses_the_one_fragment`
#: reads the runtime package to assert nothing spells it out a second time. **That guard was cited
#: from v0.16.0 and did not exist until v0.16.2 wrote it** (F101).
#:
LIVE = "status IN ('new','pending','open')"

#: **One member is still on.** The predicate `all_cleared` answers for a single situation, written
#: as a correlated subquery so the same question can be asked of a whole population in one
#: statement — which is exactly what the idle sweep needed and never asked (v0.16.2, #274).
#:
#: `situation.id` is named rather than aliased, so this fragment composes into any statement whose
#: outer table is `situation`. Written once here for `LIVE`'s reason: one literal, no placeholders
#: to get wrong, and
#: `tests/store/test_store.py::test_the_active_member_predicate_agrees_with_all_cleared` drives both
#: forms over the same fixtures and asserts they never disagree — because two expressions of one
#: question are two chances to answer it differently.
HAS_ACTIVE = (
    "EXISTS (SELECT 1 FROM situation_alarm sa JOIN alarm a ON a.id=sa.alarm_id "
    "WHERE sa.situation_id=situation.id AND a.status='active')"
)


#: **The situation state machine — one table, one place** (v0.22.0, ADR #382).
#:
#: The principle that decides every edge: **the state reflects human attention, and only a human
#: act that constitutes attention advances it.** `new` means nobody has looked; `open` means an
#: operator has looked and accepts the grouping as something to work; `resolved` means it left.
#:
#: `act -> {state before: state after}`; `None` before means the act CREATES the situation, and an
#: act missing a state leaves that state unchanged. `tests/lifecycle/test_lifecycle.py` drives every
#: edge through the real route or store method.
#:
#: Two edges changed in v0.22.0, both reported by the maintainer (item 9):
#:
#:   * **`rename` has no edge.** A name is cosmetic; it promoted `new` to `open`, which said an
#:     operator had accepted a grouping they had only labelled.
#:   * **`operator_split` creates `open`.** Moving alarms out into a new situation is the operator
#:     judging that they belong together — exactly what `new -> open` means — so the situation
#:     they made is not waiting for anyone to look at it. It was created `new`.
#:
#: What is written as EVIDENCE is untouched by both: `situation_event` and the snapshots carry no
#: status (`engine/dataset/gestures.Snapshot`), so this changes which tab a card is on and nothing
#: a model trains on.
#:
#: **ADR #489: only a confirmed grouping is `open`.** An operator may move members out, merge
#: situations together or split a new one off while a situation is `new` — restructuring is how a
#: grouping is corrected before anyone accepts it — and none of that opens it. Only *Confirm
#: grouping* (a `confirm` verdict), the model's own confirmation under autonomy, or the bare
#: promote a program asks for moves `new` to `open`. So `move`, `merge`, `split` and `hand_clear`
#: have no state edge any more, a merge into a `new` situation leaves it `new`, and a situation an
#: operator splits off is created `new`: it is still a grouping nobody has confirmed.
TRANSITIONS: dict[str, dict[str | None, str]] = {
    # -- creation --
    "correlate": {None: "new"},  # the correlator grouped alarms nobody has looked at
    "surface": {None: "new"},  # a maintenance window's ledger surfaced a fault that outlived it
    "operator_split": {None: "new"},  # ADR #489: built by an operator, confirmed by nobody yet
    # v0.27.0 (ADR #428): the model would have grown an `open` situation, which only an operator
    # may do — so it opens a `pending` one that PROPOSES to join it, and waits for an answer.
    "propose": {None: "pending"},
    # -- attention: an operator worked the situation --
    # A pending proposal an operator works on its own terms has been judged a situation of its
    # own: attention takes it to `open` exactly as it takes a `new` one, and the proposal lapses.
    # ADR #491: a pending proposal is answered by Accept (it joins its Open target) or Reject (a New
    # situation of its own) — never opened as a second Open situation beside the one it proposes to
    # join. That second Open situation is what a Confirm on a Pending card used to make.
    "promote": {"new": "open"},
    # ADR #489: a `confirm` verdict only — the route promotes on nothing else.
    "feedback": {"new": "open"},
    # -- restructuring and clearing: they change a grouping, they do not accept it (ADR #489) --
    "move": {},
    "merge": {},
    "split": {},
    "hand_clear": {},
    # v0.26.0 (ADR #412): autonomy accepted the grouping as an incident. The model's attention,
    # attributed in `autonomy_decision` — the table records who; this records only the edge.
    "autonomy": {"new": "open"},
    # -- the answer to a proposal (ADR #428) --
    "accept": {"pending": "resolved"},  # merged into its target, which stays `open`
    "reject": {"pending": "new"},  # a situation of its own, which nobody has looked at yet
    "lapse": {"pending": "new"},  # its target left `open` before anyone answered
    # -- cosmetic: never a state change --
    "rename": {},
    # -- leaving --
    "close": {"new": "resolved", "pending": "resolved", "open": "resolved"},  # operator closed
    "self_cleared": {"new": "resolved", "pending": "resolved", "open": "resolved"},
    "idle": {"new": "resolved", "pending": "resolved", "open": "resolved"},  # empty, untouched
    "merged_away": {"new": "resolved", "pending": "resolved", "open": "resolved"},
    "manual_clear": {"new": "resolved", "pending": "resolved", "open": "resolved"},
}

#: The acts that are ATTENTION: every act with the `new -> open` edge. Derived, not listed.
ATTENTION: frozenset[str] = frozenset(
    act for act, edges in TRANSITIONS.items() if edges.get("new") == "open"
)


class SituationMixin(SituationEventMixin):
    """Inherits the event mixin for **one** method: `refresh_derived_name`.

    The third sibling-inheritance edge in this package, on DECISIONS #88's terms. `add_alarm_to_
    situation` and `merge_situations` change membership, and the derived name is a projection of
    membership that is refreshed *inside* those writes rather than by a caller who might forget —
    which is what makes staleness structurally impossible (#257). A stub here instead would resolve
    and do nothing, which is the silent no-op that decision rejects.
    """

    async def create_situation(
        self,
        ts: float,
        scorer_config_id: int | None = None,
        act: str = "correlate",
        *,
        decider: str | None = None,
        broker_id: int = 1,
    ) -> int:
        """Open a situation, recording which scorer configuration formed it (v0.6.0 provenance).

        The engine passes the active `config_id`; it is written here, on the store side under the
        batch lock the engine already holds — never on the datagram path.

        ``None`` means "no configuration is in effect" — the fail-safe state where the engine is
        running on the coded defaults. The column is then left out of the statement entirely and
        takes its NULL default.

        **v0.16.0: the correlator creates `new`** (DECISIONS #254). `new` means *"nobody has
        looked at this"* and `open` means *"an operator is working it"*; the first operator gesture
        that names a situation promotes it. There is no timer and no member count, because every
        such criterion is a threshold nothing in this repository has measured, and a threshold
        chosen to look reasonable is the placeholder rule (#219) wearing a number.

        `status` is written **explicitly** rather than left to the column default (`open`): the act
        decides it, through `TRANSITIONS`.
        """
        status = TRANSITIONS[act][None]
        # v0.26.0: which decider formed it — the shipped model by hash, a site model by id, or the
        # formula by configuration — the attribution an autonomous decision cites; ``None`` and a
        # NULL configuration are the fail-safe state. ADR #495: and the broker whose lane formed it.
        cur = await self.conn.execute(
            "INSERT INTO situation (status, created_at, updated_at, scorer_config_id, decider, "
            "broker_id) VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
            (status, ts, ts, scorer_config_id, decider, broker_id),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def situation_broker(self, situation_id: int) -> int:
        """The broker a situation belongs to (ADR #495); the Default for an unknown one."""
        cur = await self.conn.execute("SELECT broker_id FROM situation WHERE id=?", (situation_id,))
        row = await cur.fetchone()
        return 1 if row is None else int(row[0])

    async def situation_brokers(self, situation_ids: list[int]) -> dict[int, int]:
        """Situation -> broker for these ids, in one query (ADR #495)."""
        if not situation_ids:
            return {}
        cur = await self.conn.execute(
            "SELECT id, broker_id FROM situation WHERE id = ANY(?::bigint[])", (situation_ids,)
        )
        return {int(r[0]): int(r[1]) for r in await cur.fetchall()}

    async def ne_broker(self, ne_id: int) -> int:
        """The broker an element belongs to (ADR #494); the Default for an unknown one."""
        cur = await self.conn.execute("SELECT broker_id FROM ne WHERE id=?", (ne_id,))
        row = await cur.fetchone()
        return 1 if row is None else int(row[0])

    async def promote_situation(self, situation_id: int, ts: float, act: str) -> None:
        """`new` -> `open` for an act that constitutes attention (`ATTENTION`, ADR #382).

        **Refuses an act the table gives no such edge**, so a cosmetic act wired here by mistake
        fails loudly instead of flipping a state. Idempotent and one-directional: `WHERE
        status='new'` makes a second gesture a no-op and never resurrects a resolved situation.
        """
        if act not in ATTENTION:
            raise ValueError(f"{act!r} is not an act of attention; it cannot promote a situation")
        # ADR #491: only the states the table gives this act an edge from — `new` for every act
        # since a pending proposal is answered, not promoted.
        await self.conn.execute(
            "UPDATE situation SET status='open', proposed_into=NULL, proposal_confidence=NULL, "
            "updated_at=? WHERE id=? AND status='new'",
            (ts, situation_id),
        )

    async def add_alarm_to_situation(self, situation_id: int, alarm_id: int) -> None:
        """Add one member, and **refresh the derived name in the same statement group**.

        v0.16.0, DECISIONS #257. The name is a projection of membership, so the only way it can be
        stale is if a path changes membership without recomputing it — and the way to make that
        impossible rather than merely forbidden is to put the recomputation *inside* the write. The
        engine's `_assign_situation` calls this and nothing else when an alarm joins, so the ingest
        path is covered without a line of it changing.

        The cost is two bounded reads and one UPDATE per **membership change** — not per trap, and
        not per activation: an alarm already in its situation takes the `ON CONFLICT DO NOTHING` and
        never reaches this. `RETURNING` is what makes that distinction, rather than refreshing
        unconditionally and paying for a name nothing moved.
        """
        cur = await self.conn.execute(
            "INSERT INTO situation_alarm (situation_id, alarm_id) VALUES (?, ?) "
            "ON CONFLICT DO NOTHING RETURNING alarm_id",
            (situation_id, alarm_id),
        )
        if await cur.fetchone() is not None:
            await self.refresh_derived_name(situation_id)

    async def merge_situations(self, dst: int, src: int, ts: float) -> None:
        await self.conn.execute(
            "INSERT INTO situation_alarm (situation_id, alarm_id) "
            "SELECT ?, alarm_id FROM situation_alarm WHERE situation_id=? ON CONFLICT DO NOTHING",
            (dst, src),
        )
        await self.conn.execute("DELETE FROM situation_alarm WHERE situation_id=?", (src,))
        await self.conn.execute("UPDATE link SET situation_id=? WHERE situation_id=?", (dst, src))
        # Both sides: the destination gained members and the source lost all of them, so both
        # names moved (DECISIONS #257). The source's becomes "(no members)", which is the honest
        # heading for a situation that has been absorbed.
        await self.refresh_derived_name(dst)
        await self.refresh_derived_name(src)
        # v0.8.0: `merged_into` records **where the members went**. Until this release the merge
        # marked the source `merged` and said nothing about the destination, so the merge chain was
        # unrecoverable: a reader holding a labelled situation id could not follow it forward to the
        # situation that absorbed it. Phase 0 proved the consequence — a label's referent is
        # destroyed entirely, and no query recovers the bag.
        #
        # One extra column on an UPDATE that already ran: no new statement, no new index, nothing
        # added to the batch path's cost.
        #
        # v0.16.0: the *status* half of this statement moves with the state machine. `merged` was
        # a `status` value and is now a `resolution` — the one historical value that is knowable
        # exactly, because this statement is what wrote it (DECISIONS #253).
        await self.conn.execute(
            "UPDATE situation SET status='resolved', resolution='merged', closed_at=?, "
            "updated_at=?, merged_into=? WHERE id=?",
            (ts, ts, dst, src),
        )
        await self.touch_situation(dst, ts)

    async def touch_situation(self, situation_id: int, ts: float) -> None:
        await self.conn.execute("UPDATE situation SET updated_at=? WHERE id=?", (ts, situation_id))

    async def close_situation(self, situation_id: int, ts: float) -> None:
        """The **appliance's own** close, resolving why it happened (v0.16.0, DECISIONS #259).

        Two callers, one statement, and they mean opposite things to a model: the engine closes a
        situation when every member alarm has cleared — *the network fixed itself* — and the idle
        sweep closes one that nobody touched for `IDLE_CLOSE_S`. Before this release both wrote
        `closed` and nothing distinguished them.

        **The reason is derived here rather than passed in**, and that is what lets
        `engine/operate/engine.py` stay byte-identical through this release: `_close_situation`
        calls this with `(sid, ts)` on both paths and the information that tells them apart —
        whether any member is still active — is in the database at the instant of the call, which
        is the only instant at which it is still true. Passing it would mean the ingest path had to
        say what it already demonstrates.

        **A situation with no members resolves as `idle`, never `self_cleared`.** `all_cleared`
        answers True for an empty bag, and *"nothing was active"* is not *"the alarms cleared"* —
        that is the invariant Appendix B warns about, an expression that cannot come out false for
        one of its inputs.

        ## v0.16.2 — the invariant is in the statement (DECISIONS #274)

        **`open` → `resolved` requires that no member is still active**, and `AND NOT {HAS_ACTIVE}`
        is where that is enforced: on the one UPDATE that performs the appliance's own close, so a
        call site added in a later release cannot reach the transition around it. The idle sweep
        already asks the store for the right population, and this is what makes that a second line
        of defence rather than the only one.

        **It binds this method and not `manual_close_situation`.** An operator closing a situation
        whose alarms are still on has taken responsibility for it and the row records
        `resolution='operator'` saying so. Forbidding it would leave one way to close such a
        situation — hand-clearing every member first — and that would **manufacture `manual_clear`
        facts about alarms nobody cleared**, contaminating the one record
        `PREREGISTRATION-0.16.0.md` §1 puts outside the link-training path. A silent appliance and a
        deliberate human are different actors and this invariant is about the first.

        **Declared consequence**: `resolution='idle'` now denotes only an **empty** bag. A bag with
        members that all cleared resolves `self_cleared` as it always did, and a bag with an active
        member no longer resolves here at all — so the value the sweep used to write for a burning
        situation is one the sweep can no longer write. `_close_reason` is unchanged, which is what
        keeps `self_cleared` meaning what v0.16.0 built it to mean.
        """
        await self.conn.execute(
            "UPDATE situation SET status='resolved', resolution=?, closed_at=?, updated_at=? "
            f"WHERE id=? AND {LIVE} AND NOT {HAS_ACTIVE}",  # nosec B608 - module literals
            (await self._close_reason(situation_id), ts, ts, situation_id),
        )

    async def _close_reason(self, situation_id: int) -> str:
        """`self_cleared` when the bag had members and none is still active, else `idle`."""
        cur = await self.conn.execute(
            "SELECT COUNT(*), COUNT(*) FILTER (WHERE a.status='active') FROM situation_alarm sa "
            "JOIN alarm a ON a.id=sa.alarm_id WHERE sa.situation_id=?",
            (situation_id,),
        )
        row = await cur.fetchone()
        assert row is not None
        members, active = int(row[0]), int(row[1])
        return "self_cleared" if members and not active else "idle"

    async def set_root(self, situation_id: int, alarm_id: int) -> None:
        await self.conn.execute(
            "UPDATE situation SET root_alarm_id=? WHERE id=?", (alarm_id, situation_id)
        )

    async def open_situation_members(self) -> list[dict[str, Any]]:
        """Members of all **live** situations, for rebuilding engine state at startup.

        `new` as well as `open`: a restart must not forget the membership of every situation an
        operator has not triaged yet, which is most of them.
        """
        cur = await self.conn.execute(
            # An alarm's device is its element: `ne_id`, served under the name the engine reads.
            "SELECT sa.situation_id, a.id AS alarm_id, a.class_id, a.ne_id AS device_id, "
            "a.first_seen FROM situation s JOIN situation_alarm sa ON sa.situation_id=s.id "
            f"JOIN alarm a ON a.id=sa.alarm_id WHERE s.{LIVE} "  # nosec B608 - module literal
            "ORDER BY sa.situation_id, a.id"
        )
        return [dict(r) for r in await cur.fetchall()]

    async def newest_alarm_id(self) -> int:
        """The highest alarm id that exists (0 for none): after a rollback, every id above it was
        one the rollback removed (ADR #450)."""
        cur = await self.conn.execute("SELECT COALESCE(MAX(id), 0) FROM alarm")
        row = await cur.fetchone()
        return int(row[0]) if row else 0

    async def situation_members(self, situation_id: int) -> list[dict[str, Any]]:
        cur = await self.conn.execute(
            "SELECT a.id, a.ne_id AS device_id, a.class_id, a.first_seen FROM situation_alarm sa "
            "JOIN alarm a ON a.id=sa.alarm_id WHERE sa.situation_id=? ORDER BY a.id",
            (situation_id,),
        )
        return [dict(r) for r in await cur.fetchall()]
