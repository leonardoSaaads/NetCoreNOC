# 378. A scope denial names the action the caller attempted

Release: v0.21.1

- **Nine handlers shared one literal**, so the audit log said `maintenance.window.update` for a
  read, a confirm, a cancel, an end and an extend (F153). The perimeter's docstring already stated
  the rule the code was breaking.
- **`maintenance.window.read` is written only as a denial**, and the catalog entry says so. A
  successful read of a window is not audited — this resource is not a sensitive read like
  `quarantine.read`, and auditing every card an operator opens would bury the denials that matter
  in a log of ordinary work.
- **The action is a parameter rather than derived from the request.** Deriving it from the method
  and path would re-implement the route table in the helper, and the one place it went wrong would
  be a path the router matched differently from the string.
