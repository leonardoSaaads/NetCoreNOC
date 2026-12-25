"""Host readings on disk, and the same window read back as bucket means (v0.22.0, ADR #380).

The health sampler (`engine/operate/resources.py`) keeps a two-hour ring in memory for the top
bar's sparklines. That ring is the right size for a glance and the wrong source for the Overview,
whose range control offers up to seven days: a window the ring could not hold was drawn as the
same two hours, and a restart emptied it (F154). So every reading is also written here, and the
Overview reads the window it was asked for **in SQL**, bucketed, so a range change is a different
query rather than a different rendering of the same rows.

A bucket nothing was sampled in is `None`, never `0`: the appliance was not running, or the loop
had not started, and a line drawn through that period would invent a measurement (DECISIONS #289).

Migration 0030 (ADRs #450, #451) adds the trap pipeline: what was classified, how fast, how late
against the KPI, the backlog's peak and the spool's size. Each is about the 30 s **interval**, never
an instant, so a burst between two samples is still in the record.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from netcorenoc.store.core.base import StoreBase

#: Seven days: the longest range the Overview offers. A reading older than that cannot be asked
#: for, so keeping it would be a table that only grows.
HOST_SAMPLE_RETENTION_S = 7 * 24 * 60 * 60

#: The columns a bucket is the MEAN of, and the ones it is the MAX of. A queue and a latency are
#: read for their worst moment — a mean would draw a burst that filled the queue as a quiet bucket.
#: v0.29.0 (ADR #437): the trap rate is a mean (a rate per bucket), the batch latency a maximum.
_MEANS = ("cpu_pct", "mem_pct", "disk_pct", "db_mb", "traps_per_s")
_MAXES = ("queue_depth", "latency_ms")
#: Migration 0030. Rates are means; latency, backlog and the spool are read for their worst moment;
#: counts are SUMS, so a bucket's compliance is its own and not a mean of other buckets' shares.
PIPELINE_MEANS = ("classified_per_s",)
PIPELINE_MAXES = ("latency_max_ms", "spool_mb")
PIPELINE_SUMS = ("classified", "over_target", "over_limit")
PIPELINE_COLUMNS = (*PIPELINE_MEANS, *PIPELINE_MAXES, *PIPELINE_SUMS)


class HostSampleMixin(StoreBase):
    async def record_host_sample(
        self,
        at: float,
        reading: dict[str, Any],
        queue_depth: int,
        *,
        traps_per_s: float | None = None,
        latency_ms: float | None = None,
        pipeline: Mapping[str, float | int | None] | None = None,
    ) -> None:
        """Write one reading and prune what the longest range can no longer ask for."""
        names = ["at", "cpu_pct", "mem_pct", "disk_pct", "db_mb", "queue_depth"]
        values: list[Any] = [
            at,
            reading.get("cpu_pct"),
            reading.get("mem_pct"),
            reading.get("disk_pct"),
            reading.get("db_mb"),
            queue_depth,
        ]
        names += ["traps_per_s", "latency_ms"]
        values += [traps_per_s, latency_ms]
        names += PIPELINE_COLUMNS
        values += [(pipeline or {}).get(name) for name in PIPELINE_COLUMNS]
        # A second reading at the same instant replaces the first, every column of it: `at` is
        # the key, and `names` is every other column of the table.
        update = ", ".join(f"{name}=EXCLUDED.{name}" for name in names[1:])
        await self.conn.execute(
            f"INSERT INTO host_sample ({', '.join(names)}) "  # nosec B608 - fixed names
            f"VALUES ({', '.join('?' * len(names))}) ON CONFLICT (at) DO UPDATE SET {update}",
            values,
        )
        await self.conn.execute(
            "DELETE FROM host_sample WHERE at < ?", (at - HOST_SAMPLE_RETENTION_S,)
        )

    async def host_series(self, *, since: float, until: float, buckets: int) -> dict[str, Any]:
        """Bucket means over ``[since, until)``, oldest first; an unsampled bucket is ``None``."""
        width = max(1e-6, (until - since) / buckets)
        keys: tuple[str, ...] = (*_MEANS, *_MAXES)
        aggregates = [f"AVG({key})" for key in _MEANS] + [f"MAX({key})" for key in _MAXES]
        keys += PIPELINE_COLUMNS
        aggregates += [f"AVG({key})" for key in PIPELINE_MEANS]
        aggregates += [f"MAX({key})" for key in PIPELINE_MAXES]
        aggregates += [f"SUM({key})" for key in PIPELINE_SUMS]
        series: dict[str, list[float | None]] = {key: [None] * buckets for key in keys}
        # `floor`, not a cast: PostgreSQL's integer cast rounds, and a bucket index truncates.
        cur = await self.conn.execute(
            f"SELECT floor((epoch(at) - ?) / ?)::integer AS b, "  # nosec B608
            f"{', '.join(aggregates)}, "
            "COUNT(*) FROM host_sample WHERE at >= ? AND at < ? GROUP BY b",
            (since, width, since, until),
        )
        sampled = 0
        oldest: float | None = None
        for row in await cur.fetchall():
            index = int(row[0])
            if not 0 <= index < buckets:
                continue
            sampled += int(row[1 + len(keys)])
            for offset, key in enumerate(keys):
                value = row[1 + offset]
                series[key][index] = None if value is None else round(float(value), 2)
        cur = await self.conn.execute(
            "SELECT MIN(at) FROM host_sample WHERE at >= ? AND at < ?", (since, until)
        )
        first = await cur.fetchone()
        if first is not None and first[0] is not None:
            oldest = float(first[0])
        return {
            "from": since,
            "to": until,
            "bucket_s": width,
            "buckets": buckets,
            "samples": sampled,
            # When the first reading inside the window was taken, so the console can say how much
            # of the window was measured rather than implying all of it was.
            "measured_from": oldest,
            "series": series,
        }
