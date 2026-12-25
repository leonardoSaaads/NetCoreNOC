"""What several of the console's DOM tests share: a payload to serve, a sheet to read."""

from __future__ import annotations

from typing import Any

#: ADR #525: the models (and the formula a fail-safe falls back to) are each broker's own; the old
#: `#/scorer` address redirects here, and the harness records a redirect without following it.
MODELS = "#/brokers/1/learning?view=models"


def _stats_with_resources(**resources: Any) -> dict[str, Any]:
    """A `/api/stats` payload whose `resources` block is whatever a test needs it to be.

    The key set is asserted against a real `ResourceSampler` by
    `test_the_resources_fixture_matches_what_the_sampler_actually_produces`, so a field renamed in
    `resources.py` fails there rather than quietly here.
    """
    block: dict[str, Any] = {
        "cpu_pct": None,
        "cpu_count": 4,
        "cpu_series": [],
        "mem_pct": None,
        "mem_used": None,
        "mem_total": None,
        "mem_source": None,
        "mem_series": [],
        "disk_pct": None,
        "disk_used": None,
        "disk_total": None,
        "disk_series": [],
        "window_s": 7200,
        "interval_s": 30.0,
        "bucket_s": 300.0,
    }
    block.update(resources)
    return {
        "devices": 4,
        "classes": 17,
        "active_alarms": 1868,
        "open_situations": 2,
        "new_situations": 2,
        "working_situations": 0,
        "quarantined": 0,
        "ingest_gaps": [],
        "open_ingest_gaps": [],
        "latency_p95_s": 0.0123,
        "queue_depth": 0,
        "warnings": [],
        "receiver": {
            "received": 1976,
            "accepted": 1976,
            "denied": 0,
            "quarantined": 0,
            "dropped": 0,
        },
        "resources": block,
    }


# --------------------------------------------------------------------------------------------
# The severity band (v0.16.7, DECISIONS #312). Prime directive 1, at the place it is hardest to
# hold: a count that reads `0` is a claim about every alarm, and a count nothing measures is not.
# --------------------------------------------------------------------------------------------


def _stats_with_severity(**census: Any) -> dict[str, Any]:
    """A `/api/stats` payload whose `severity` block is whatever a test needs.

    The key set is the one `store/read_models.severity_census` returns, and
    `test_the_severity_fixture_matches_what_the_census_actually_produces` pins it against that
    function rather than against this literal — the same discipline `_stats_with_resources` uses.

    **`provenance.declared` follows `declared` unless a test sets it** (v0.17.1). The store computes
    both from one loop over one set of rows, so they cannot disagree there; a fixture that let them
    disagree would put the panel in a state the appliance cannot produce, and any assertion made
    against that state would be about nothing. A test that genuinely wants them apart — to prove the
    panel reads the one it should — passes `provenance` explicitly and says so.
    """
    out = _stats_with_resources()
    block: dict[str, Any] = {
        "active": 0,
        "placed": {},
        "unplaced": 0,
        "vendor_scaled": 0,
        "declared": 0,
        # v0.17.1 (#341): where each placed severity came from. A new arm added to the census must
        # fail the guard below, not appear on screen with no test having looked at it.
        "provenance": {"declared": 0, "standard": 0, "learned": 0},
    }
    block.update(census)
    if "provenance" not in census:
        block["provenance"] = {**block["provenance"], "declared": block["declared"]}
    out["severity"] = block
    out["active_alarms"] = block["active"]
    return out
