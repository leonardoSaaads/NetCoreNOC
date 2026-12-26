# 392. The Timeline narrows by organization, element, trap and situation, in SQL

Release: v0.23.0

- `organization_id`, `oid` (a branch, on arc boundaries, #384) and `sid` are query parameters of
  `/api/activity/*`, ANDed onto the caller's scope in the WHERE clause (`store/narrow.py`). Nothing
  is filtered in the render.
- The filter bar shows every active filter as a chip that removes it. The element list narrows to
  the organization chosen; the trap field takes a catalogue name or any OID.
