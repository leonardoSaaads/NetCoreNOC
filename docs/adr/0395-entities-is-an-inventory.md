# 395. Entities is an inventory

Release: v0.23.0

- The screen listed addresses with "1 entity" beside each. It now answers what an inventory is
  asked: the estate's counts (each one a filter), search, organization, sort, and one row per
  element with its severity mix, live situations, learned components and last trap.
- Opening an element shows its last day of active alarms, its busiest components, and links to the
  Graph and the Timeline. The identification evidence and the two admin resets are kept, behind
  one disclosure: they repair a decision, and nobody reads them to work an incident.
- `GET /api/inventory` builds the table in a fixed number of grouped reads (the old route issued one
  query per element); `GET /api/elements/{ne_id}/components` is targeted and 404s out of scope.
