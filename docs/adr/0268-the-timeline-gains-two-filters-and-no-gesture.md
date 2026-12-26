# 268. The timeline gains two filters and no gesture

Release: v0.16.1

- **Decision**: `GET /api/timeline` takes `ne_id`, `since` and `until`, all applied in SQL. The
  screen gains **no gesture at all**, and that is the registered answer rather than an omission.
- **Reason (the gesture)**: `PREREGISTRATION-0.16.0.md` §1 extends the `incumbent_linked`
  prohibition to *any signal that is not an assertion about a grouping*, naming the alarm lifecycle
  explicitly. A raise and a clear are facts about an **alarm**. A "this is wrong" control on a
  timeline mark would be exactly the prohibited signal in a new shape, and Part VII rule 5's
  *"none, and here is why"* is the honest answer.
- **Reason (the key)**: the element filter names an element by `ne_id` — the same key the scope
  predicate uses — and **not** by the rendered `device` string the marks carry. Two elements can
  share a label, so filtering on the display string would be v0.7.0's defect asked for on purpose
  (F35, DECISIONS #67). That is why a mark now carries `ne_id`: the console cannot filter by a key
  it is not given, and an NE id discloses nothing new — `/api/entities` has served it to viewers
  since v0.5.0.
- **Trade-off**: the timeline response shape changes for the first time since v0.7.1, and
  `tests/test_upgrade.py`'s "three documented changes" became four. The count left that test's
  name in the same commit, which is F92's lesson applied to a test name.
- **Measured**: with a busy neighbour and `limit=1`, a query filter returns the asked-for element's
  marks and a render filter returns **nothing** — which reads on screen as *"this element is
  quiet"*. `tests/test_timeline.py` pins both directions.
