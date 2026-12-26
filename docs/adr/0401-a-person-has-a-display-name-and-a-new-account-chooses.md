# 401. A person has a display name, and a new account chooses its own password

Release: v0.25.0

- `user.display_name` (0025): what the console shows beside a face — the navbar, the People list,
  a situation's history. The username stays the sign-in, unique and unchanged; NULL shows it.
- Editable by the person (`POST /api/me/profile`, `self.read`) or by an admin
  (`POST /api/users/{uid}/profile`, `users.manage`), audited as `profile.update` / `user.update`.
- **An account an admin creates must set its own password at first sign-in.** The admin typed the
  first one and knows it; the bootstrap admin already went through the same flow. The forced change
  rides `POST /api/login` with `new_password`, as it always has.
