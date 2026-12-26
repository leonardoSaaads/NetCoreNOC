# 158. The cycle walk is bounded, and the mutation ledger found it by hanging

Release: v0.10.1

- **Decision**: bound the walk, with a direct test and a control at the bound. (v0.10.1)
- **Reason**: trusting the invariant is the reading this project's own guidance warns against — *ask
  what value of its inputs would make it false*. Here there **is** one, a single token away, in the
  module whose entire subject is merge chains the schema does not forbid. Raising instead
  contradicts the module's stated posture that a corrupt chain is a fact to report, not an error
  that stops an offline report.
