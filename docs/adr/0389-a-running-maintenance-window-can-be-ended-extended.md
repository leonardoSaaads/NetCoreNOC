# 389. A running maintenance window can be ended, extended and shortened, never rewritten

Release: v0.22.0

- **Item 19.** A window's row expanded to nothing actionable, and editing reused a form that would
  have let an operator move the start of a window already in force.
- **`WindowDetail`**: a timeline bar, both clocks, targets with their rules, history, and the
  actions the state permits — End now (two steps), +30 min / +1 h / +2 h, Shorten for an active
  window; Edit, Confirm, Cancel for a scheduled one.
- **While active, the start, zone, patch band, targets and rules are frozen** (409, naming the
  field): changing them would make the minutes already past answer to a window that was not the
  one in force. Name, description and visibility may change. A *changed* end in the past is a 422
  ("use End now"); re-saving a window whose end has just passed is not.
