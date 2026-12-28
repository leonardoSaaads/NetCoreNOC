# 596. A routine asked for goes on by itself

Release: v0.34.0

- **Context**: *Run a routine* held the request until the routine ended. A ping takes seconds and an OTDR scan
  minutes: the browser gave up, and what the routine found was in no place. And nobody could tell whether the case on
  the screen was the case as it is now.
- **Decision**: a run a person asks for on a case answers at once (`wait: false`) and goes on by itself. The case says
  which routine is running, who asked and for how long; each check is on the feed as it happens, and the conclusion
  is one line there: the numbers, those out of their limits first, then the routine's own words.
- **One at a time on a case**: a second one answers 409 until the first ends.
- **Refresh**, a button on the case, reads all of it again, its feed and its numbers, in place: nothing typed is lost
  and nothing folds. The page still reads itself every five seconds; the button is for whoever wants to know now.
- **A restart** ends what was running and says so on its case: *A restart interrupted the routine that was running:
  run it again.* It is not taken up again by itself, because a measurement half done is not one.
- **An agent still waits** for the answer of `noc_run_playbook`: it has nothing else to do, and its run would end.
- **Trade-off**: no push to the browser: the page asks. A case is open on a handful of screens, not on thousands.
