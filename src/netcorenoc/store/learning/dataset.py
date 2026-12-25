"""The feedback dataset: the capture sink, the promotion on label, and the retention tiers.

**Every method here reads or writes rows that are a scope bypass by construction.** Capture runs
engine-side, where visibility scoping does not exist and must not — correlation learns across the
whole estate — so these tables contain every NE, entity and raw varbind in the network, ungoverned
by any scope policy. **No route below `admin` may reach any of them**
(`docs/architecture/FEEDBACK-DATASET-0.8-DRAFT.md` §5a).

Nothing here decides anything. The engine-side logic that turns a `CorrelationResult` into rows —
including the fail-safe that a capture error degrades capture and never ingestion — is
`netcorenoc.capture`. This module is SQL.

**v0.9.1 (DECISIONS #128): the label row's children left for `feedback.py`** — the bag, the
annotations, the situation's open time. What remains is the **ingest-path** half: the capture run,
the sink, promotion, and the retention tiers. The two were never two halves of one thing, and this
release's additions land entirely on the other side of that line.

**No method here takes ``store.lock``.** That is this package's contract for callers and it is not
relaxed for a dataset feature (v0.7.3's invariant; `tests/store/test_store_concurrency.py` is the
control).
"""

from __future__ import annotations

from typing import Any

from netcorenoc.store.core.base import StoreBase

# The client's reported membership is hostile input on a write path that already produced F34, F35
# and F39. It is **bounded**, and the truncation is **recorded** on the feedback row rather than
# silently applied — a silence would make the bound itself invisible in the data.
#
# 512 is far above any situation an operator can meaningfully read (the UI renders a card, not a
# spreadsheet) and far below anything that threatens the write. It is a bound, not a validation:
# exceeding it is never an error and never changes the response.
MAX_CLIENT_MEMBERS = 512

# "No surviving pair row references this observation." Written once and shared by both prune tiers,
# because the two must agree: an observation collected while a pair still points at it would leave a
# dataset row whose raw material is gone, which is silent corruption of the thing the release exists
# to produce. Deliberately checks `dataset_pair` as a whole rather than the matching lifecycle — a
# sink pair referencing an observation is reason enough to keep it.
#
# `NOT EXISTS`, not `NOT IN (SELECT ...)`: at the two-million-pair cap the planner cannot hash the
# subquery and rescans it per candidate — one minute's prune measured 7.1 s under the store lock,
# against 0.17 ms as an anti-join on the two partial indexes (ADR #453). Same rows: a NULL never
# matches.
#: ADR #545: at most this many rows a statement a maintenance pass; a backlog drains over passes.
DATASET_BATCH = 5000
_UNREFERENCED = (
    "NOT EXISTS (SELECT 1 FROM dataset_pair p WHERE p.observation_a = dataset_observation.id) "
    "AND NOT EXISTS (SELECT 1 FROM dataset_pair p WHERE p.observation_b = dataset_observation.id)"
)


class DatasetMixin(StoreBase):
    # -- capture context -----------------------------------------------------------------------

    async def open_capture_run(self, **fields: Any) -> int:
        """Open a capture run — the constants a period of capture shares (§5.6).

        Called at engine start and whenever the scorer configuration or the retention policy
        changes, so pair rows on either side of an admin's retune are distinguishable. Nothing else
        would record that, and a model trained across a retune is not one experiment.
        """
        columns = ", ".join(fields)
        marks = ", ".join("?" * len(fields))
        cur = await self.conn.execute(
            f"INSERT INTO capture_run ({columns}) VALUES ({marks}) RETURNING id",  # nosec B608
            tuple(fields.values()),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def latest_capture_run(self) -> dict[str, Any] | None:
        cur = await self.conn.execute("SELECT * FROM capture_run ORDER BY id DESC LIMIT 1")
        row = await cur.fetchone()
        return dict(row) if row is not None else None

    # -- the sink ------------------------------------------------------------------------------

    async def add_observation(self, **fields: Any) -> int:
        """One immutable row per **activation** (DECISIONS #105).

        Not per trap: `alarm` is deduplicated on `(entity_id, class_id, instance)` and mutated on
        re-fire, so it holds the latest state and cannot answer what the decision saw. Measured at
        0.7142 activations per trap; a per-trap row would add 40% write volume for rows no pair
        could ever reference.

        A caller's ``device_id`` is dropped: the observation's device is its element, ``ne_id``,
        and the column went with the `device` table (ADR #452).
        """
        fields.pop("device_id", None)
        columns = ", ".join(fields)
        marks = ", ".join("?" * len(fields))
        cur = await self.conn.execute(
            f"INSERT INTO dataset_observation ({columns}) VALUES ({marks}) RETURNING id",  # nosec B608
            tuple(fields.values()),
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def add_pairs(self, rows: list[tuple[Any, ...]]) -> None:
        """One row per **evaluated** pair — linked and rejected alike, before truncation.

        `executemany` rather than a loop: this is the highest-volume write in the schema (Phase 0
        measured 194 341 evaluated pairs against 10 973 persisted links over the eval corpus), and
        it runs inside the batch lock. The column order is fixed by the caller in
        `netcorenoc.capture`, which is the one place that knows it.
        """
        if not rows:
            return
        # v0.26.0 (`0026`): the seventeenth value is the v2 feature vector as captured.
        await self.conn.executemany(
            "INSERT INTO dataset_pair ("
            "capture_run_id, alarm_a, alarm_b, observation_a, observation_b, situation_id, "
            "delta_t_s, class_affinity, entity_affinity, a_epoch, e_epoch, score, "
            "incumbent_linked, storm, truncated, evaluated_at, features"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [row if len(row) == 17 else (*row, None) for row in rows],
        )

    # -- promotion on label --------------------------------------------------------------------

    async def promote_for_situation(self, situation_id: int, ts: float) -> tuple[int, int]:
        """Promote a labelled situation's pairs, and the observations they reference.

        Returns ``(pairs_promoted, observations_promoted)``.

        Promotion is an `UPDATE` of one column and **nothing moves** — ids are stable and the
        references between a pair and its observations cannot break. That is the property
        DECISIONS #107 chose this layout for, against a measurement that favoured two tables.

        The observation update is driven from the promoted pairs rather than from the situation, so
        an observation is promoted **because a promoted pair references it** — which is the actual
        invariant, and it survives a pair whose situation was reassigned by a merge.
        """
        cur = await self.conn.execute(
            "UPDATE dataset_pair SET lifecycle='dataset', promoted_at=? "
            "WHERE situation_id=? AND lifecycle='sink' RETURNING id",
            (ts, situation_id),
        )
        pairs = len(list(await cur.fetchall()))
        cur = await self.conn.execute(
            "UPDATE dataset_observation SET lifecycle='dataset', promoted_at=? "
            "WHERE lifecycle='sink' AND id IN ("
            "  SELECT observation_a FROM dataset_pair WHERE situation_id=? "
            "    AND lifecycle='dataset' AND observation_a IS NOT NULL"
            "  UNION"
            "  SELECT observation_b FROM dataset_pair WHERE situation_id=? "
            "    AND lifecycle='dataset' AND observation_b IS NOT NULL"
            ") RETURNING id",
            (ts, situation_id, situation_id),
        )
        observations = len(list(await cur.fetchall()))
        return pairs, observations

    # -- retention -----------------------------------------------------------------------------

    async def sink_pairs_for_situation(self, situation_id: int) -> int:
        """Sink pairs already captured for one situation — the seed for capture's per-situation cap.

        `lifecycle='sink'` only: a promoted pair is evidence a human produced and is not what the
        cap is rationing. Served by `idx_pair_situation`, and capture calls it once per situation
        per process lifetime rather than per activation.
        """
        cur = await self.conn.execute(
            "SELECT COUNT(*) FROM dataset_pair WHERE lifecycle='sink' AND situation_id = ?",
            (situation_id,),
        )
        row = await cur.fetchone()
        return int(row[0]) if row else 0

    async def prune_sink(
        self, cutoff: float, row_cap: int, limit: int = DATASET_BATCH
    ) -> dict[str, int]:
        """The sink's **dual bound**: time, and a row cap, whichever binds first.

        Every statement carries ``lifecycle='sink'``. That clause is the whole separation between
        the sink and the labelled corpus under this layout, and DECISIONS #107 accepted it as a
        *checked* guarantee where two tables would have given a *structural* one.
        `tests/dataset/test_dataset.py` is the control that neither bound can reach a promoted row.

        The row cap is applied **after** the age bound so it only ever trims what age did not, and
        it deletes oldest-first — the same discipline as the correlator's window overflow.
        """
        counts = {"pairs_aged": 0, "pairs_capped": 0, "observations": 0}
        aged = "lifecycle='sink' AND evaluated_at < ?"
        counts["pairs_aged"] = await self._delete_some("dataset_pair", aged, (cutoff,), limit)
        # The exact count read two million rows every minute under the lock (200 ms). The
        # planner's estimate of the WHOLE table bounds the sink tier from above, and autovacuum
        # keeps it within ~10%: well under the cap, there is nothing to trim (ADR #453).
        cur = await self.conn.execute(
            "SELECT reltuples FROM pg_class WHERE oid = 'dataset_pair'::regclass"
        )
        estimate = float((await cur.fetchone())[0])  # type: ignore[index]
        excess = 0
        if not 0 <= estimate < 0.8 * row_cap:
            cur = await self.conn.execute(
                "SELECT COUNT(*) FROM dataset_pair WHERE lifecycle='sink'"
            )
            excess = int((await cur.fetchone())[0]) - row_cap  # type: ignore[index]
        if excess > 0:
            oldest = "lifecycle='sink' ORDER BY evaluated_at, id"
            counts["pairs_capped"] = await self._delete_some(
                "dataset_pair", oldest, (), min(excess, limit)
            )
        # An observation is dropped only once no sink pair references it. Promoted observations are
        # excluded by the lifecycle clause, so a promoted pair's raw material is never collected.
        unused = f"lifecycle='sink' AND observed_at < ? AND {_UNREFERENCED}"
        counts["observations"] = await self._delete_some(
            "dataset_observation", unused, (cutoff,), limit
        )
        return counts

    async def prune_dataset_audit(
        self, cutoff: float, limit: int = DATASET_BATCH
    ) -> dict[str, int]:
        """The **audit tier**: the outer bound of the data's life.

        **This is the only path in the product that deletes a human label**, and there is no
        rollback for a `DELETE`. Two callers, both legitimate and both bounded by a number the
        operator set:

        * the maintenance loop, enforcing the audit bound the operator configured; and
        * an explicit admin **reduction** of that bound, which previews first
          (:meth:`preview_retention`) and is audited as `retention.change`.

        **Renamed from `prune_dataset` in v0.8.1, and it now deletes `feedback` too.** The old name
        and the old behaviour both said "training tier", and under DECISIONS #110 the training tier
        **selects rather than deletes** — a training-retention delete destroys evidence in order to
        express a modelling preference, and selection is a `WHERE` clause. The old version also
        deleted a label's *features* while leaving the label, which produced the orphans v0.8.1
        counts; deleting the two together at one bound is what makes the corpus internally
        consistent.

        Labels go **last**, after the rows they justify, so a crash mid-sweep leaves features
        without a label — the state the report already measures and names — rather than a label
        whose evidence has silently gone. `feedback_member` follows by `ON DELETE CASCADE`, and the
        `situation` shell `prune()` retained for that label is collected by the next ordinary
        operational sweep, which is why nothing here touches `situation`.
        """
        counts = {"pairs": 0, "observations": 0, "labels": 0, "events": 0}
        # ADR #545: at most `limit` rows a tier a pass, and a tier only once the one before it is
        # done — so the order below holds however many passes a backlog takes.
        tiers = (
            ("pairs", "dataset_pair", "lifecycle='dataset' AND evaluated_at < ?"),
            (
                "observations",
                "dataset_observation",
                f"lifecycle='dataset' AND observed_at < ? AND {_UNREFERENCED}",
            ),
            ("labels", "feedback", "created_at < ?"),
            # **v0.16.0: the operator-gesture history, at the same bound and for the same reason.**
            # `situation_event` is append-only *within its retention tier* — nothing edits a row
            # and nothing deletes one on the operational schedule — and this is the outer bound of
            # the data's life, the one path that may remove a human's record. It goes last, after
            # the rows it justifies, exactly as `feedback` does. `situation_event_member` follows
            # by `ON DELETE CASCADE`.
            ("events", "situation_event", "at < ?"),
        )
        for name, table, where in tiers:
            counts[name] = await self._delete_some(table, where, (cutoff,), limit)
            if counts[name] >= limit:
                break
        return counts

    async def _delete_some(self, table: str, where: str, args: tuple[Any, ...], limit: int) -> int:
        """At most ``limit`` rows of ``table`` matching ``where`` — both literals of this module,
        never input — deleted (ADR #545)."""
        cur = await self.conn.execute(
            f"DELETE FROM {table} WHERE id IN "  # nosec B608 - literals of this module
            f"(SELECT id FROM {table} WHERE {where} LIMIT ?)",  # nosec B608
            (*args, limit),
        )
        return int(cur.rowcount)

    async def orphaned_promoted_pairs(self) -> int:
        """Promoted pairs whose label no longer exists — **features nothing can interpret**.

        Measured, never collected (DECISIONS #112). A corpus with orphans is not corrupt; it is a
        corpus whose *usable* size is smaller than its row count, and deleting features whose label
        an operator destroyed would be a second destruction nobody asked for.

        Two paths still produce them after v0.8.1: an explicit reduction of the audit bound landing
        between a label and its features, and any pre-v0.8.1 database that already lost labels
        to F44.
        """
        cur = await self.conn.execute(
            "SELECT COUNT(*) FROM dataset_pair p WHERE p.lifecycle='dataset' "
            "AND NOT EXISTS (SELECT 1 FROM feedback f WHERE f.situation_id = p.situation_id)"
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def labelled_situation_population(self) -> int:
        """The coverage denominator: **every situation this database has evidence of.**

        `COUNT(*) FROM situation` alone cannot be the denominator, because `prune()` collects
        situations on the operational schedule while labels now outlive them — v0.8.0 printed a
        coverage rate of **300.0%** on that basis. The union of surviving situations and situations
        named by a surviving label **contains the numerator by construction**, so the rate cannot
        exceed 100% for any database, including one upgraded from v0.8.0. DECISIONS #112.
        """
        cur = await self.conn.execute(
            "SELECT COUNT(*) FROM "
            "(SELECT id FROM situation UNION SELECT situation_id FROM feedback) AS evidenced"
        )
        row = await cur.fetchone()
        assert row is not None
        return int(row[0])

    async def preview_retention(self, cutoff: float) -> dict[str, Any]:
        """**Bounded, read-only, deterministic**: what a retention reduction would destroy.

        Returns counts and the date range, never rows. This is the one destructive control in the
        product, and the preview is the whole of the safeguard: the residual — that an admin who
        reads the count and proceeds can still destroy the corpus — is deliberate and is the same
        posture the product takes on scorer parameters.
        """
        cur = await self.conn.execute(
            "SELECT COUNT(*), MIN(evaluated_at), MAX(evaluated_at) FROM dataset_pair "
            "WHERE lifecycle='dataset' AND evaluated_at < ?",
            (cutoff,),
        )
        row = await cur.fetchone()
        assert row is not None
        pairs, oldest, newest = int(row[0]), row[1], row[2]
        cur = await self.conn.execute(
            "SELECT COUNT(*) FROM feedback WHERE created_at < ?", (cutoff,)
        )
        frow = await cur.fetchone()
        assert frow is not None
        cur = await self.conn.execute(
            "SELECT COUNT(*) FROM dataset_observation "
            "WHERE lifecycle='dataset' AND observed_at < ?",
            (cutoff,),
        )
        orow = await cur.fetchone()
        assert orow is not None
        return {
            "pairs": pairs,
            "observations": int(orow[0]),
            "labels": int(frow[0]),
            "oldest": float(oldest) if oldest is not None else None,
            "newest": float(newest) if newest is not None else None,
        }

    async def dataset_stats(self) -> dict[str, Any]:
        """What capture costs, in rows — the `dataset stats` CLI view (§7.3).

        Zero-config means the default is good, not that the operator is blind.
        """
        out: dict[str, Any] = {}
        for table in ("dataset_pair", "dataset_observation"):
            cur = await self.conn.execute(
                f"SELECT lifecycle, COUNT(*) FROM {table} GROUP BY lifecycle "  # nosec B608
                "ORDER BY lifecycle"
            )
            for r in await cur.fetchall():
                out[f"{table}.{r[0]}"] = int(r[1])
        cur = await self.conn.execute("SELECT COUNT(*) FROM capture_run")
        row = await cur.fetchone()
        assert row is not None
        out["capture_run"] = int(row[0])
        # **`feedback_member` split by source (v0.9.2).** The total is still printed — the row cost
        # is real either way — but the COMPOSITION is what an operator sizing retention needs, and
        # v0.9.1 summed the two silently. `source='server'` is the authoritative bag the engine
        # wrote; `source='client'` is the UI's report of what it rendered, which is untrusted
        # evidence and which a client can inflate by up to `MAX_CLIENT_MEMBERS` per label. Mixing
        # them in one number let a client move an operator's cost view without that being visible
        # anywhere (`docs/architecture/EVIDENCE-BOUNDARY-0.9.2.md` §3).
        by_source = {"server": 0, "client": 0}
        cur = await self.conn.execute(
            "SELECT source, COUNT(*) FROM feedback_member GROUP BY source ORDER BY source"
        )
        for r in await cur.fetchall():
            by_source[str(r[0])] = int(r[1])
        out["feedback_member"] = sum(by_source.values())
        out["feedback_member.server"] = by_source["server"]
        out["feedback_member.client"] = by_source["client"]
        cur = await self.conn.execute(
            "SELECT MIN(evaluated_at), MAX(evaluated_at) FROM dataset_pair WHERE lifecycle='sink'"
        )
        row = await cur.fetchone()
        assert row is not None
        out["sink_oldest"] = float(row[0]) if row[0] is not None else None
        out["sink_newest"] = float(row[1]) if row[1] is not None else None
        # **The number §7.3 actually asks for: days of window at THIS deployment's traffic.**
        #
        # Not the configured `sink_days`, which is a ceiling the row cap almost always reaches
        # first. Measured over the eval corpus at 62 pair rows per trap, the 2 000 000-row default
        # is exhausted after ~3.7 days at 0.1 traps/s and ~9 hours at 1 trap/s — so the 21-day
        # setting is, in most deployments, not the bound that governs.
        #
        # An operator reading `sink_days: 21` and concluding they have three weeks to label
        # something would be wrong, and nothing else would tell them. This does.
        out["sink_window_days"] = (
            None
            if out["sink_oldest"] is None or out["sink_newest"] is None
            else round((out["sink_newest"] - out["sink_oldest"]) / 86400.0, 2)
        )
        return out
