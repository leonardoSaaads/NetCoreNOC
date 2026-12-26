# 548. Deleting a person takes a step-up

Release: v0.31.0

- **Context**: round 4's QA found that removing a broker asks the admin to prove who they are (ADR
  #511) while deleting a person's account — sessions gone at once, the account not recoverable —
  asked for nothing beyond a click. The owner decided (2026-12-18): deleting a person takes a
  step-up too.
- **Decision**: `DELETE /api/users/{uid}` becomes `POST /api/users/{uid}/delete` with the step-up
  in its body (`StepUpOnly`: username, password, authenticator code), as the vault's and a broker's
  removals are (`api/access/users.py`). What the appliance would refuse anyway — your own account,
  the super admin, the last enabled admin, an account that does not exist — is refused **before**
  the step-up is asked for; the last-admin guard is checked again under the lock. A refused
  step-up is in the audit log (`user.delete`, `denied`) before the 403; the deletion's row carries
  the step-up's outcome. The console's *Delete this account* asks for the three fields beside the
  act (`admin/parts/people.js`).
- **Consequences**: a service token, which cannot step up, can no longer delete an account — as it
  cannot remove a broker. `crosscutting/rbac/route_map.py`, `api/core/reference.py`. Tests:
  `tests/api/access/test_people.py` (no step-up, a wrong password, the old verb, the deletion and
  its audit rows), `tests/security/test_last_admin.py`, `test_rbac.py`, `test_audit.py`; the
  behaviour record drives the route with the walk's own step-up.
