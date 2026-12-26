# 233. The last enabled admin is an invariant of the store, refused at the route

Release: v0.15.3

- **Decision**: one predicate — *"at least one enabled admin exists"* — lives in
  `crosscutting/auth.py` beside the password policy, is answered by one query
  (`store.count_enabled_admins()`), and is enforced by every route that could falsify it: role
  change and deletion today, disabling the day a disable route exists. The console also hides the
  control, and that is an affordance, never the control itself (principle 6).
- **Reason**: the alternative — a check written inline in each route — is how the two halves of F79
  came to disagree in the first place. Putting the predicate in the store and the refusal at the
  route keeps the HTTP shape (a 400 with a sentence) where HTTP concerns already live.
- **Measured**: **there is no disable route and no `set_user_disabled` in the tree** — `disabled`
  is read by `perform_login` and `get_session` and written by nothing. The brief asked for three
  injections; two are transitions that exist. Adding a disable route to make the third injectable
  would be adding a feature to test a guard, so the guard takes the transition as a parameter and
  `test_auth_invariants` asserts by execution that no route can reach `user.disabled` at all.
