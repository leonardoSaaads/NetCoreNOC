# 406. A closed situation teaches nothing; a learning epoch is an hour of stream time

Release: v0.26.0

- **Decision**: `learn.py` no longer reinforces class and entity affinity from the membership of a
  closed situation, and its epochs are hours of *stream* time rather than situation closes.
- **Reason**: a closed situation's membership is the running decider's own output. Learning from
  it makes every feature a function of the incumbent's past decisions — `incumbent_linked` by
  another name — so a model trained on those features learns to agree with whatever decided
  before it (Part VI.4). Stream-only statistics are the same whatever decided, which is also what
  lets the offline replay build training pairs once and evaluate any decider against them.
- **Cost accepted**: affinity learns more slowly on a quiet appliance. Episode memory (#418) carries
  the recurrence signal instead, from co-occurrence counted in separate occasions.
