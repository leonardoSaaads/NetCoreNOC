# 110. The training tier selects; it does not delete

Release: v0.8.1

- **Decision**: the training window is a `WHERE` clause, not a `DELETE`. (v0.8.1)
- **Reason**: a training-retention *deletion* destroys evidence to express a **modelling
  preference**. Wanting to train on the last twelve months is a statement about *selection*, and
  nothing has to die for a model to ignore a row. It also keeps the choice **revisable** for a
  corpus four later releases will disagree about how to use.
- **Supersedes, in place and dated**, the earlier claim that the maintenance loop bounds *"the sink
  and nothing else"*.
