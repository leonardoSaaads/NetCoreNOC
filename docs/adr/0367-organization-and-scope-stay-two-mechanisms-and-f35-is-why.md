# 367. Organization and scope stay two mechanisms, and F35 is why

Release: v0.21.0

- **The question II.4 raises**: the appliance already has a visibility-scope resolver. Why not fold
  organization into it?
- **Because F35's rule is that no resolver input may be writable by a scopable role**, and
  `test_f35_no_resolver_input_is_writable_by_a_scopable_role` enforces it. An organization name is
  written through `POST /api/organizations` by an admin. Admin-written is not engine-written, and
  admitting a second admin-writable axis would widen that test's surface for a feature that is
  explicitly not a security control (#366).
- **Two questions, two mechanisms.** Scope answers *"which elements may this principal see?"*;
  organization answers *"whose are they?"*. Collapsing them would make the answer to the first
  depend on an editable label, which is the whole of what F35 forbids.
