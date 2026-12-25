"""The situation read model: the listing, the search filter, and one situation's detail.

**Split out of `read_models.py` in v0.16.3, and the seam is the import graph rather than the line
count.** That module held one cohesive cluster and five independent leaves: `stats`,
`graph_snapshot`, `list_classes`, `timeline_marks` and `list_quarantine` call nothing else in the
file, while the four members below call each other and nothing else calls them.

The two sibling-inheritance edges `read_models.py` documented in its own header existed **only for
this cluster**, and they came here with it:

* :class:`GovernanceMixin`, because :meth:`list_situations`'s over-cap branch calls
  :meth:`situation_member_nes` to filter in Python rather than truncating a bound id list
  (DECISIONS #88);
* :class:`SituationEventMixin`, because :meth:`situation_detail` serves a situation's gesture
  history and a stub that resolved instead of the real method would be a silent empty list rather
  than a loud failure (v0.16.0).

So the move leaves `read_models.py` a plain :class:`StoreBase` mixin again, which is the check that
this is a seam and not a size accident: a split that had to carry both edges to both halves would
have been the wrong cut.

Every scoped read here is a v0.7.1 finding: F38 (``LIMIT`` bounds the *filtered* set, never the
global one) and F35 (the scope filter is on ``ne_id`` in SQL — a display string is never an
authorization key). ``ne_ids=None`` runs the unmodified v0.7.0 SQL, so parity is by construction.
"""

from __future__ import annotations

from typing import Any

from netcorenoc.crosscutting import shaping
from netcorenoc.ingest.vocabulary import known_oids
from netcorenoc.store.access.governance import GovernanceMixin
from netcorenoc.store.core.types import MAX_SCOPE_PARAMS
from netcorenoc.store.situations import link_terms
from netcorenoc.store.situations.situation_events import SituationEventMixin


class SituationReadsMixin(GovernanceMixin, SituationEventMixin):
    @staticmethod
    def _project_class(row: dict[str, Any]) -> dict[str, Any]:
        """Fill an alarm row's class fields from the `oid` they are all derived from (v0.16.3).

        Three of the four are a function of `class_oid` and nothing else, so `0008`'s rule keeps
        them out of the schema and puts them here:

        * ``class_name`` — the standard-trap name, or None for a vendor trap. Was a column until
          `0016`; it held exactly this value for 48 of 48 classes (DECISIONS #280).
        * ``class_vendor`` — the enterprise arc's vendor, which resolves for 46 of those 48 and
          appeared on no screen an operator reads. It is **not** put into the name chain: a vendor
          is not a name (DECISIONS #282).
        * ``declared_severity`` / ``declared_severity_rank`` — the operator's declaration for this
          alarm class, and the rank derived from it. The **learned** ``severity`` and
          ``severity_rank`` beside them are untouched: precedence is a read-time decision and the
          appliance's own judgement is never overwritten (directive 4, DECISIONS #284).
        """
        oid = str(row["class_oid"])
        declared = row.pop("class_severity_label", None)
        varbinds = row.pop("varbinds", None)
        return {
            **row,
            # ADR #476: the interface's name when the trap carried one for its ifIndex instance.
            "port": known_oids.port_name(str(row.get("instance") or ""), varbinds),
            "class_name": known_oids.trap_name(oid),
            "class_vendor": known_oids.vendor_of(oid),
            "declared_severity": declared,
            "declared_severity_rank": (
                known_oids.severity_rank(declared) if declared is not None else None
            ),
        }

    async def _attach_severity_scale(self, alarms: list[dict[str, Any]]) -> None:
        """Give each alarm the **whole rank set of its NE's severity field** (v0.16.3, F99).

        `severity.py::_candidate_ranks` returns an `int`-kind candidate whose rank is the varbind's
        raw integer, bounded in count (8 distinct values) and not in magnitude. A vendor numbering
        severity 10/20/30 writes ranks 10, 20 and 30, all three of which fall off the end of the
        four rendered bands and arrive at the console as one identical pill — the ordering the
        appliance validated against observed lifetimes, discarded at the last step.

        The console places such a rank by **order within the set**, not by its magnitude, because
        order is the only thing `confirm_ordinality` established. That needs the set, and the set
        is exactly the distinct ranks recorded for that NE: one confirmed severity field per NE,
        one rank per observed value. It is not derivable from the rows on screen — a pill whose
        band moved when a situation gained a member would be a worse defect than the one being
        repaired.

        A vocabulary-ranked field needs none of this and gets it anyway: `[0, 1, 2]` places on
        itself, so the value costs one bounded query and no special case.
        """
        ne_ids = {int(a["ne_id"]) for a in alarms if a.get("ne_id") is not None}
        if not ne_ids:
            return
        marks = ",".join("?" * len(ne_ids))
        cur = await self.conn.execute(
            "SELECT DISTINCT ne_id, severity_rank FROM alarm "  # nosec B608 - placeholders only
            f"WHERE ne_id IN ({marks}) AND severity_rank IS NOT NULL",  # nosec B608
            tuple(sorted(ne_ids)),
        )
        scale: dict[int, list[int]] = {}
        for row in await cur.fetchall():
            scale.setdefault(int(row["ne_id"]), []).append(int(row["severity_rank"]))
        for alarm in alarms:
            ne = alarm.get("ne_id")
            alarm["severity_ranks"] = sorted(scale.get(int(ne), [])) if ne is not None else []

    @property
    def _lifecycle_columns(self) -> str:
        """The v0.16.0 situation columns of a listing row, with v0.26.0's `model_name`. A literal:
        no value from outside this class reaches it."""
        # v0.27.0 (ADR #428): a pending situation names the one it proposes to join.
        return (
            "s.resolution, s.derived_name, s.operator_name, s.model_name, "
            "s.proposed_into, s.proposal_confidence, "
        )

    def _search_clause(
        self, query: str | None, *, addresses: bool, scope_ids: list[int] | None
    ) -> tuple[str, list[Any]]:
        """The v0.16.1 search, **as a query filter**, or `("", [])` when nothing was asked.

        `docs/plans/v0.16.1-visualisation.md` §5: the console's box filtered on
        `` `#${s.id} ${s.status}` `` — id and status only — so an operator who had just named a
        situation *"fibre cut, Ridgeway ring"* could not find it by that name.

        **Two rules govern every clause below, and both are older than this release.**

        *Scope is a query filter.* The alarm-side match carries the **same** `ne_id IN (…)`
        predicate the listing does, so a situation with one in-scope member and one out-of-scope
        member — which a scoped viewer legitimately receives, redacted — cannot be *found* by the
        address of the member they may not see. Without that clause the search would be an
        existence oracle over exactly the population scoping exists to hide: F35 and F38 arriving
        through a text box (DECISIONS #67, #72).

        *A field is matched only where the requester would be shown it.* `addresses` comes from
        `shaping.sees_raw_addresses`, which reads `FIELD_RULES["ip"]`, so below editor the raw
        address and the server-derived name — both coarsened on the way out — are simply not in
        the predicate.

        **v0.16.3 brings declared text under that same rule, and it was not under it before.** The
        reasoning used to be that an operator name and a device label *"are free text a person
        typed, `shape` passes them through for every role"*. The first half is still true and the
        second is not: `shape` coarsens the addresses **inside** them now (F104), because an editor
        may type one. A `LIKE` against the stored column would return the octet the render just
        hid. So the declared columns join the predicate only when the requester may see raw
        addresses **or** the needle contains none — which leaves finding a situation by the name an
        operator gave it, the case the v0.16.1 search exists for, exactly as it was.

        `ILIKE` with an explicit `ESCAPE`, and the caller's `%` and `_` escaped rather than
        stripped: a search for `10.1.2_4` must look for that string and not for any character
        there. `ILIKE` folds case by the database's locale (`LC_CTYPE`), so whether an accented
        operator name matches across case is PostgreSQL's answer, not Python's; under SQLite,
        `LOWER` folded ASCII only.
        """
        if not query:
            return "", []
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        needle = f"%{escaped}%"
        member_columns = ["COALESCE(a3.instance, '')", "c3.oid"]
        head_columns: list[str] = []
        # **The declared columns are gated exactly as `d3.ip` is, and that is new** (v0.16.3,
        # DECISIONS #287).
        #
        # A declaration an editor typed is coarsened for a viewer now, because it may contain an
        # address the same response hides. Matching the STORED text would hand that address
        # straight back: the viewer types `10.1.2.77`, the `LIKE` finds the raw column, and a
        # situation comes back — the shaping oracle `sees_raw_addresses` refuses one field away,
        # arriving through a column nobody thought of as an address. So a role that may not see
        # raw addresses may not search declared text **for an address**. Searching it by name,
        # which is the whole of what the v0.16.1 search exists for, is untouched: the gate is on
        # what the needle contains, not on who is asking.
        if addresses or not shaping.contains_address(query):
            member_columns.append("COALESCE(cl3.label, '')")
            member_columns.append("COALESCE(dl3.label, '')")
            head_columns.append("COALESCE(s.operator_name, '')")
            head_columns.append("COALESCE(s.model_name, '')")
        # **The derived class name is a call now, not a column** (`0016`, DECISIONS #280), so it
        # cannot be a `LIKE` — and dropping it would have quietly narrowed the search this
        # release's predecessor built. `trap_name` is a lookup over eight bundled OIDs, so the
        # needle is resolved against that table **before** the query runs and the matching OIDs
        # are searched for directly. The capability is identical and the derivation stays single.
        standard = [
            oid for oid, name in known_oids.STANDARD_TRAPS.items() if query.lower() in name.lower()
        ]
        if addresses:
            member_columns.append("host(d3.ip)")  # `inet`: matched as its dotted text
            head_columns.append("COALESCE(s.derived_name, '')")
        like = " OR ".join(f"{column} ILIKE ? ESCAPE '\\'" for column in member_columns)
        if standard:
            like += f" OR c3.oid IN ({','.join('?' * len(standard))})"
        heads = "".join(f"{column} ILIKE ? ESCAPE '\\' OR " for column in head_columns)
        scope = f"AND a3.ne_id IN ({','.join('?' * len(scope_ids))}) " if scope_ids else ""
        args: list[Any] = [needle] * len(head_columns)
        args.extend(scope_ids or [])
        args.extend([needle] * len(member_columns))
        args.extend(standard)
        return (
            f" AND ({heads}EXISTS (SELECT 1 FROM situation_alarm sa3 "  # nosec B608
            "JOIN alarm a3 ON a3.id=sa3.alarm_id "
            "JOIN alarm_class c3 ON c3.id=a3.class_id "
            "JOIN ne d3 ON d3.id=a3.ne_id "
            # v0.16.3: the equipment label is `kind='ne'`, reached through the alarm's own `ne_id`
            # (DECISIONS #281).
            + self._label_join("dl3", "ne", "a3.ne_id")
            + self._label_join("cl3", "class", "c3.id")
            + f"WHERE sa3.situation_id=s.id {scope}AND ({like})))",  # nosec B608 - placeholders
            args,
        )

    async def list_situations(
        self,
        status: str | None,
        limit: int | None,
        ne_ids: frozenset[int] | None = None,
        query: str | None = None,
        *,
        match_addresses: bool = True,
    ) -> list[dict[str, Any]]:
        """Recent situations, newest first, optionally narrowed by a **query-side** text search.

        **v0.7.1 (F38): `LIMIT` bounds the *filtered* set, not the global one.** v0.7.0 truncated
        over the global ordering and let the caller filter afterwards, so a scoped principal's own
        open incidents disappeared from their list whenever a noisy neighbour they cannot see was
        busy — and the returned count varied with out-of-scope volume, which is the aggregate
        oracle F32 claims is closed. **The same rule governs `query`**: it narrows *before* the
        `LIMIT`, so a search can never answer "nothing" because the page that would have matched
        was truncated first.

        `ne_ids=None` **with no query** runs the **unmodified v0.7.0 SQL**, so parity for the
        common case is by construction rather than by inspection. `ne_ids` empty means "exactly
        nothing" and is answered without a query. See :data:`MAX_SCOPE_PARAMS` for the bound on the
        scoped branch and :meth:`_search_clause` for what the search may match.
        """
        where, args = ("WHERE s.status=?", [status]) if status else ("", [])
        # `_lifecycle_columns` is a literal; no value from outside this class reaches it, and every
        # user value below is a bound parameter.
        # The member count per LISTED row, not a join aggregated over every member of every
        # situation before the `LIMIT` (ADR #453): the default list read all 511k memberships of a
        # year's history to return fifty rows, every two seconds per open console — 290 ms, now
        # 24 ms, the same rows.
        head = (
            f"SELECT s.id, s.status, {self._lifecycle_columns}"  # nosec B608 - see above
            "s.created_at, s.updated_at, s.root_alarm_id, s.broker_id, "
            "(SELECT COUNT(*) FROM situation_alarm sa WHERE sa.situation_id=s.id) AS alarm_count "
            "FROM situation s "
        )
        # `LIMIT NULL` is PostgreSQL's `LIMIT ALL`: `limit=None` is the unbounded read.
        tail = "ORDER BY s.updated_at DESC, s.id DESC LIMIT ?"
        if ne_ids is None:
            search, search_args = self._search_clause(
                query, addresses=match_addresses, scope_ids=None
            )
            # `WHERE 1=1` only where a search exists and a status filter does not, so the
            # no-search call is byte-identical to v0.7.0's statement.
            opener = where or ("WHERE 1=1" if search else "")
            cur = await self.conn.execute(
                # nosec B608 - `where`, `opener` and `search` are fixed literals built from
                # constants in this method; every value is a bound parameter
                f"{head}{opener}{search} {tail}",  # nosec B608
                (*args, *search_args, limit),
            )
            return [dict(r) for r in await cur.fetchall()]
        if not ne_ids:
            return []
        if len(ne_ids) > MAX_SCOPE_PARAMS:
            # Too many ids to bind. Fetch unbounded and filter here rather than truncating the id
            # list, which would silently answer a different question than the one asked. **The
            # search travels with it**: dropping `query` here would make a very large scope the one
            # shape in which the text filter stopped being a query filter.
            rows = await self.list_situations(
                status, None, None, query, match_addresses=match_addresses
            )
            members = await self.situation_member_nes([int(r["id"]) for r in rows])
            keep = [r for r in rows if any(n in ne_ids for n in members.get(int(r["id"]), []))]
            return keep[:limit]
        bound = sorted(ne_ids)
        marks = ",".join("?" * len(bound))
        search, search_args = self._search_clause(query, addresses=match_addresses, scope_ids=bound)
        scoped = f"{where} AND " if where else "WHERE "
        cur = await self.conn.execute(
            # A situation is listed when **at least one** member is in scope — the same predicate
            # `project_situation_detail` uses, so the list and the detail can never disagree.
            # nosec B608 - `scoped` is a fixed literal; `marks` is only "?" placeholders
            f"{head}{scoped}EXISTS (SELECT 1 FROM situation_alarm sa2 "  # nosec B608
            "JOIN alarm a2 ON a2.id=sa2.alarm_id "
            f"WHERE sa2.situation_id=s.id AND a2.ne_id IN ({marks})){search} {tail}",  # nosec B608
            (*args, *bound, *search_args, limit),
        )
        return [dict(r) for r in await cur.fetchall()]

    async def situation_detail(self, situation_id: int) -> dict[str, Any] | None:
        cur = await self.conn.execute("SELECT * FROM situation WHERE id=?", (situation_id,))
        head = await cur.fetchone()
        if head is None:
            return None
        cur = await self.conn.execute(
            # nosec B608 - three fixed literals from `_label_join`; the only bound value is the
            # situation id.
            "SELECT a.id, a.instance, a.status, a.is_flapping, a.count, a.first_seen, "  # nosec B608
            # v0.16.4 (F105, DECISIONS #292): `device_vendor` is gone. It was served on every
            # alarm row of every situation detail and rendered by **nothing** — F84's shape with
            # the arrow reversed, and a column no writer fills either way.
            "a.last_seen, a.severity, a.severity_rank, a.ne_id, d.ip AS device_ip, a.varbinds, "
            # v0.21.0 (`0021`): which window's ledger surfaced this alarm, or NULL. The console
            # draws a different badge for it, because *"raised during maintenance, still active"*
            # is a different sentence from *"unplaced"* — the appliance did not fail to place a
            # severity, it never saw the trap.
            "a.surfaced_from_window_id AS surfaced_from_window_id, "
            # v0.22.0 (#388): the MARKER, which is narrower than the provenance above. A fault the
            # ledger surfaced is marked only while it is still active, has not been re-reported by
            # the element since (its own trap carries what the ledger could not), and nobody has
            # acknowledged it. Clearing, a real trap and an acknowledgement each end it.
            "CASE WHEN a.status='active' AND a.surfaced_ack_at IS NULL "
            "AND a.last_seen <= COALESCE(a.surfaced_at, a.last_seen) "
            "THEN a.surfaced_from_window_id END AS outlived_window_id, "
            "dl.label AS device_label, c.oid AS class_oid, "
            "c.id AS class_id, cl.label AS class_label, sl.label AS class_severity_label, "
            # ADR #506: an alarm is one row, re-activated when raised again — so a member of a
            # resolved situation can be active now, held by the live situation it re-raised into.
            # That situation's id, so the record says where the alarm went rather than "active".
            "(SELECT MAX(o.situation_id) FROM situation_alarm o JOIN situation os "
            "ON os.id=o.situation_id WHERE o.alarm_id=a.id AND o.situation_id<>sa.situation_id "
            "AND os.status<>'resolved') AS held_by "
            "FROM situation_alarm sa JOIN alarm a ON a.id=sa.alarm_id "
            "JOIN ne d ON d.id=a.ne_id JOIN alarm_class c ON c.id=a.class_id "
            # v0.16.3: the equipment label is keyed on `ne`, reached through the alarm's own
            # `ne_id` (DECISIONS #281). The declared severity is per alarm class, at the qualifier
            # that means "the whole class" (#283).
            + self._label_join("dl", "ne", "a.ne_id")
            + self._label_join("cl", "class", "c.id")
            + self._label_join("sl", "severity", "c.id")
            + "WHERE sa.situation_id=? ORDER BY a.first_seen, a.id",
            (situation_id,),
        )
        alarms = [self._project_class(dict(r)) for r in await cur.fetchall()]
        await self._attach_severity_scale(alarms)
        # v0.23.0: the catalogue's rules reach a situation's members too (ADR #385). v0.22.0
        # applied them to every count and to the Timeline, and a situation's own rows still showed
        # the OID and the learned severity — the one screen the sequence of events is read on.
        catalogue = await self.catalogue()  # type: ignore[attr-defined]
        for alarm in alarms:
            resolved = catalogue.resolve(str(alarm["class_oid"]))
            if resolved.name and not alarm.get("class_label"):
                alarm["class_name"] = resolved.name
            # The built-in default yields to what the trap carried or the appliance learned.
            ruled = not (resolved.is_default and alarm.get("severity_rank") is not None)
            alarm["rule_severity"] = resolved.severity if ruled else None
            alarm["rule_severity_rank"] = resolved.severity_rank if ruled else None
        # v0.27.0: a model-decided link's whole explanation (`0026`).
        cur = await self.conn.execute(
            "SELECT alarm_a, alarm_b, score, term_t, term_a, term_e, terms FROM link "
            "WHERE situation_id=? ORDER BY id",
            (situation_id,),
        )
        links = [dict(r) for r in await cur.fetchall()]
        # v0.16.0: links whose two endpoints are **not both current members** are filtered out.
        # A `link` records what the correlator computed and an operator move does not delete one —
        # the arithmetic is still true — but a link to an alarm that has left is not a statement
        # about *this* bag, and rendering it would name a member the card does not list. Before this
        # release the two sets could not disagree, because only the correlator moved rows, so this
        # filter changes no existing response.
        member_ids = {int(alarm["id"]) for alarm in alarms}
        links = [
            link
            for link in links
            if int(link["alarm_a"]) in member_ids and int(link["alarm_b"]) in member_ids
        ]
        return {
            **dict(head),
            "alarms": alarms,
            "links": links,
            # The model terms' names, once per situation; each model link indexes into it.
            "link_terms": link_terms.compact(links),
            # What happened to this situation, and who did it. Four columns, deliberately — see
            # `situation_events`: the row carries member digests and a peer situation id, and a
            # scoped reader must not learn either from a history panel.
            "events": await self.situation_events(situation_id),
        }
