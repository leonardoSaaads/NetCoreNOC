# 376. The scope filter for the window list moves into the query, and the total is built from the same clause

Release: v0.21.1

- **The bug is F151; the decision is where the filter lives.** `list_windows` resolved the caller's
  scope, ran an unscoped query, and dropped rows in the handler. That is the render-side filtering
  prime directive 6 forbids, and it produced exactly what the directive predicts: a second
  statement — `COUNT(*)` — that did not know what the first had hidden, printed beside the page as
  its total.
- **One WHERE clause, two statements.** `_window_filters()` is a module-level function returning
  `(clause, args)`; the list and the count both call it. Not a shared method, because a reviewer
  asking *"do these two agree?"* should be able to answer from one function's body rather than
  from two call sites' argument lists.
- **A window with no targets is in every scope.** It names no element, so no scope can withhold it.
  That reading was already in the handler's Python and is now the first half of the disjunction,
  where it is reviewable.
- **The handler's drop survives, as the `MAX_SCOPE_PARAMS` fallback only.** A scope of more than
  30 000 elements binds no id list, and truncating one would answer a different question quietly —
  `window_markers` and `severity_census` both make this same choice. The count answers the
  oversized case by projecting `(window_id, ne_id)` pairs and counting in Python, which is
  affordable here and nowhere else in this codebase: `maintenance_window` holds **declared** work,
  not traffic.
- **What was considered and rejected**: returning `total: null` for a scoped caller. It is honest
  and it makes the console's *"showing 5 of 23"* unrenderable for exactly the principals most
  likely to be reading a filtered list.
