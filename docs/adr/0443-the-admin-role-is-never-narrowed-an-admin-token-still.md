# 443. The admin role is never narrowed; an admin token still is

Release: v0.30.0 · supersedes #64

- **Context**, from the field: an admin unchecked capabilities on the admin role and the console
  broke. #64's recovery set (`rbac.*`, `scope.*`, `self.read`) held at the API and failed where it
  mattered: People & access needs `users.manage`, so the screen the repair lives on disappeared, and
  Settings, the Overview and live updates went with the rest. And a narrowed admin *token* kept
  `rbac.write`, so it could widen itself — narrowing it protected nothing.
- **Decision**: `rbac.FIXED_ROLES = {"admin"}`. A person with the admin role resolves to the whole
  admin ceiling whatever the stored policy says (an entry for the role or for an admin person is
  inert), and both write routes refuse to store one with the reason. A service token of the admin
  role is narrowed like any program, with no set unioned back. The console draws a fixed role's
  grid as a fact, from `fixed_roles` on `GET /api/rbac`. To give a person less, give them editor.
