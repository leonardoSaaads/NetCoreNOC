# 520. A busy provider is waited for; a run it cut short is resumed

Release: v0.31.0

- **Context**: in the CaboHOC lab the Gemini free tier refused the sixteenth call of Tier 1's first
  run with HTTP 429 and "Please retry in 36s". The appliance's pauses (2, 6, 15 s, ADR #505) gave
  up first; the run failed, nothing woke the agent again, and the case sat taken, with no title and
  no customer update, until its escalation clock.
- **Decision (waiting)**: a rate limit (429) is waited out with longer pauses than a busy server —
  15, 30 and 60 s — and the wait the provider writes in its body (Google's `RetryInfo.retryDelay`,
  or "retry in Ns") counts as a `Retry-After`, capped at 90 s. A quota spent for the day (Google
  names a `...PerDay...` quota) is not waited for: the refusal says so at once.
- **Decision (resuming)**: a run that still could not finish — its provider still busy, an SDK's
  429/529, or out of turns — is queued again for the same agent and case (trigger `resume`,
  migration 0051's `not_before`), not before the pause, while the case is live, at most three times
  an hour per case; past that the run says why and escalation or a person takes over. The resumed
  run is told its last one was cut short and to carry on from its own posts on the feed.
