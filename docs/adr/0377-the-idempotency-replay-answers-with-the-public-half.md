# 377. The idempotency replay answers with the public half, not a 404 and not a refusal

Release: v0.21.1

- **The key is unique across the appliance, not per caller**, and that is deliberate: a retry after
  a timeout must find the window whoever holds the token retried with. It makes
  `POST /api/maintenance-windows` the one route that can hand a caller a window they did not ask
  for by id, which is how F152 happened.
- **Three answers were possible** for a key belonging to work outside the caller's scope:
  1. **409, "this key is taken"** — refuses the retry and tells them the key exists, which is the
     oracle without the usefulness;
  2. **create a second window** — impossible; the partial unique index exists precisely to stop it,
     so this is a 500;
  3. **`200`, the public half** — the key is taken, the window exists, its timing and status are
     public to every role already (prime directive 4), and its name, owner and organization are
     not disclosed.
- **Three is chosen** because it is the only one that is both a working retry and a non-disclosure,
  and because prime directive 4 has already decided that a window's *existence* is public. The
  redaction it applies is the redaction a viewer gets from the list, which means there is one
  answer to *"what may a caller see of a window they cannot open?"* rather than two.
- **`in_scope()` is a method on `WindowAccess`, not a second copy of the check.**
  `tests/test_governance.py::test_every_indirect_scope_call_really_resolves_the_scope` reads the
  source of every method the write-perimeter guard trusts, and it now enumerates the one permitted
  level of delegation. A guard that accepted *any* helper name would be the name-matching guard it
  exists to replace.
