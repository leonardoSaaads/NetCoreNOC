# 403. People & access: Users, Service tokens and Governance on one screen

Release: v0.25.0

- The three administer screens answered one question from three places. They are the tabs of
  **People & access**: People, Roles, Service tokens, Visibility. The old addresses open the
  matching tab.
- **A person's access is edited on the person.** Choosing a role checks that role's capabilities,
  grouped by category; unchecking one makes the access *custom*, stored as that person's entry in
  the capability policy. **Roles** edits each role's baseline in the same grid.
- The model is unchanged and still cannot escalate: every entry is an intersection with the role's
  compiled ceiling (#53). A capability above the ceiling is drawn locked with the role that holds
  it; one the role's baseline removed is drawn off for the whole role; an admin's recovery set is
  drawn kept.
- `POST /api/rbac/subject` writes one subject (`role:<name>`, `user:<id>`, `token:<id>`) as a new
  version of the whole policy through the one write path (`_write_policy`): versioned, audited with
  before and after, restorable from the history. `GET /api/rbac` also returns each capability's
  minimum role and the subjects the policy names, so the console never parses the document.
- The visibility scope stays a small JSON document on its own tab; "not tenant isolation" stays on
  the screen, not behind a tip.
