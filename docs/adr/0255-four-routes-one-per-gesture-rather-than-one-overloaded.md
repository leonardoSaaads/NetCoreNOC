# 255. Four routes, one per gesture, rather than one overloaded restructure route

Release: v0.16.0

- **Decision**: `POST /api/situations/{sid}/move`, `POST /api/situations/{sid}/merge`,
  `POST /api/situations/{sid}/split`, `POST /api/alarms/{aid}/clear`. A self-clear is not an
  operator gesture and gets no route.
- **Reason**: the alternative — one `POST …/{sid}/restructure` carrying an `operation` field —
  needs one declaration, one capability and one `ROUTE_SCOPE` entry, and that is exactly its
  defect. These four differ in **who may do them** (#256), in **what they assert**
  (`PREREGISTRATION-0.16.0.md` §2 gives each its own row), in **which objects they name** (move and
  merge name *two* situations, so the scope decision is two `situation_in_scope` calls, not one),
  and in **what they audit**. One route would give one answer to four different questions and the
  authorization table would say `situation.restructure` where four powers live.
- **Trade-off**: four route declarations, four capabilities, four audit actions and four
  behaviour-record entries instead of one. Accepted: every one of those is a line a reviewer can
  read, and the overloaded route's saving is exactly the review it avoids.
- **`/api/alarms/{aid}/clear` is not under `/api/situations`** because a zombie clear is a fact
  about an **alarm**, not about a grouping — the distinction `PREREGISTRATION-0.16.0.md` §1 turns
  into a prohibition. Putting it under a situation would put the alarm-lifecycle gesture in the
  correlation namespace, which is the misreading the plan exists to prevent, expressed as a URL.
