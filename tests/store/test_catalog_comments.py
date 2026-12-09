"""ADR #535: every table and every function in the schema says what it is, in one short line.

The comments live in the catalog (`COMMENT ON`, migration `0055`), where `\\d+`, a database tool or
a `pg_dump` shows them. This refuses a table or a function added without one — the migration that
creates it comments it — and a comment that has grown into an essay: the reasons belong in the
migration's own header, which the catalog does not need to repeat.
"""

from __future__ import annotations

import walls
from netcorenoc.store import Store

#: Long enough for what a row is and the one rule a reader must not miss; no longer.
LONGEST = 120

_MISSING_OR_LONG = """
SELECT kind, name, comment FROM (
    SELECT 'table' AS kind, c.relname::text AS name, obj_description(c.oid, 'pg_class') AS comment
    FROM pg_class c
    WHERE c.relnamespace = current_schema()::regnamespace AND c.relkind IN ('r', 'p')
    UNION ALL
    SELECT 'function', p.proname::text, obj_description(p.oid, 'pg_proc')
    FROM pg_proc p
    WHERE p.pronamespace = current_schema()::regnamespace
) objects
WHERE comment IS NULL OR btrim(comment) = '' OR length(comment) > $1
   OR strpos(comment, chr(10)) > 0
ORDER BY kind, name
"""


async def test_every_table_and_function_is_commented_in_one_short_line(
    store: Store, db_url: str
) -> None:
    raw = await walls.owner(db_url)
    try:
        offenders = await raw.fetch(_MISSING_OR_LONG, LONGEST)
        tables = await raw.fetchval(
            "SELECT count(*) FROM pg_class "
            "WHERE relnamespace = current_schema()::regnamespace AND relkind IN ('r', 'p')"
        )
    finally:
        await raw.close()
    assert tables >= 86, "the schema was not found: the check would pass on nothing"
    assert not offenders, (
        f"COMMENT ON each, in one line of at most {LONGEST} characters — what a row is, and the "
        "rule a reader must not miss:\n  "
        + "\n  ".join(f"{r['kind']} {r['name']}: {r['comment']!r}" for r in offenders)
    )
