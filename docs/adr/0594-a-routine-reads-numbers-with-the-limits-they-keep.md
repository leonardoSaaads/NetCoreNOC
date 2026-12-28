# 594. A routine reads numbers, with the limits they keep

Release: v0.34.0

- **Context**: what an optical engineer looks at is a number: received power, OSNR, the error rate before correction.
  A routine saved text and could compare it, but the case showed a page of command output, and *is it healthy?* was
  written again in every branch.
- **Decision**: `save` may give a value a `label`, a `unit` and its limits (`low`, `high`). Such a value is a
  **reading**: kept in rows of its own (`noc_case_reading`), shown on the case with what it was before, and tested with
  one word, `within`, which looks at every number the routine read so far, the last of each on each device.
- **The limits are the customer's.** What is healthy for a 400G channel is broken for a 100G one, and each vendor
  publishes its own: a routine says them, a template starts from values to change, and nothing else assumes one.
- **A number the equipment did not give** (`N/A` when the signal is lost) is neither inside nor outside: the branch
  goes on to its default, as a value nobody read must not say *healthy*.
- **A measurement takes its time**: `until` on a step that reads asks again (every 5 s to 5 min, for at most 30 min)
  until the answer passes a test. Only the last answer is recorded.
- **An agent is told the numbers when it wakes**, so it does not take the same measurement again. Seen in the lab: an
  agent asked for a second OTDR scan seconds after the routine's.
- **Trade-off**: the numbers are those of a case, taken when a routine runs. This is not performance monitoring:
  nothing polls a healthy channel.
