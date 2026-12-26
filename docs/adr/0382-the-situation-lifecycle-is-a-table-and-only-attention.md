# 382. The situation lifecycle is a table, and only attention promotes

Release: v0.22.0

- **The defects (item 9).** Renaming a situation promoted it `new -> open`, recording a label typed
  in passing as "somebody worked this". An operator's split created its new situation as `new`,
  showing what an operator had just built as "nobody has looked".
- **`TRANSITIONS` in `store/situations.py`** names every act and its edges; `ATTENTION` is derived
  from it (every act with a `new -> open` edge) rather than listed. `rename` has no edge.
  `operator_split` creates `open`; `correlate` and `surface` create `new`.
- **`promote_situation(sid, ts, act)` refuses an act without the edge** (`ValueError`), and every
  caller names its act, so a route that forgot to promote or promoted by accident is visible in a
  one-line diff. `tests/test_transitions.py` walks every edge.
