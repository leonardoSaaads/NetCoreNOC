# 311. The timeline's configuration lives in the URL, and the scope-bearing half stays in SQL

Release: v0.16.6

- **Decision** (decision 8): element, window, chart type, depth and combine/separate are **query
  parameters on `#/timeline`**, read on arrival and written on every change, so the configured
  screen is a permalink.
- **Why not a stored preference**: a per-user row and a migration — which is exactly the answer
  #294 gave for an operator-chosen timezone — for a value a URL already carries. Why not component
  state: v0.16.4 measured what that costs on the screen next door (F108), and a configuration
  nobody can send to a colleague during an incident is half a feature.
- **The split that matters, and it is F35/F38's**: `ne`, `win` and `depth` become `ne_id`, `since`
  and `limit` and are **applied in the query**; `chart` and `split` are presentational choices over
  the rows the server already returned, and they say so. The element filter is never applied at
  render — v0.7.0 compared a rendered `COALESCE(label, ip)` against a scope's address set, and a
  display string is never an authorization key.
- **Demonstrated red**: an injection that filters by `ne` in the render instead of the query turns
  `test_the_timeline_element_filter_is_a_query_filter` red; the control is the window filter
  applied the same way, which stays green because it is not scope-bearing.
- **Measured**: `/api/timeline` already accepted `ne_id`, `since`, `until` and `limit`; this release
  adds **no route parameter** and begins sending `until`, which was served and never used.
