# 241. `GET /api/users` says which account is the sole admin; the console never works it out

Release: v0.15.3

- **Decision**: each row carries `sole_admin`. The console reads it and renders a locked role and a
  reason; it does not filter the list for `role === "admin"`.
- **Reason**: the first version of the console change did filter, and
  `test_security_ui.py::test_no_module_re_derives_permissions_from_role_rank` refused it. **The
  guard was right and the code was wrong** — a console working out from a role something the
  appliance already knows is F28's shape, and the fact that this particular derivation was only
  cosmetic is exactly the argument that turns an absolute into a judgement call on every later
  diff. The predicate now exists once, on the server, beside the refusal that enforces it.
- **Measured**: one call site, one field, and the console module contains no comparison of a role
  to a literal. The guard stays an absolute with no carve-out.
