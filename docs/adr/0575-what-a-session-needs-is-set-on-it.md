# 575. What a database session needs is set on it, not asked for as it opens

Release: v0.32.0

- **Context**: the store asked for its settings in the connection's start-up packet. On k3s with Supabase's
  own PostgreSQL and session pooler (Supavisor 2.10.6) the pooler answered that packet itself: it kept the
  search path and dropped the time limits and `synchronous_commit` without a word. The leader's
  `idle_session_timeout` is the fence of #542. Without it, **a leader frozen with its node kept its lock and
  the standby never took over**: 120 s and still waiting, where a direct connection takes 60.
- **Decision**: the packet carries a name and nothing else. The settings are `SET` in the first statement, one
  round trip, after a `RESET ALL`, and again on a reader that had to be reset.
- **Measured after it**: 58 and 61 s, with the traps sent meanwhile all stored (1 677 of 1 677).
- **`RESET ALL` first**: a pooler hands over a server connection someone else used. A writer must not inherit
  a reader's `synchronous_commit = off`.
- **PgBouncer**: it refuses a connection asking for a setting it does not know. A name it takes.
- **The writer has no statement limit**: Supabase gives every role 2 minutes, meant for requests. A
  migration longer than that would be cut at the same point at each try. The readers keep their 30 s.
- **A pooler with nothing to give is a server that did not answer**: `EMAXCONNSESSION`, or `EAUTHQUERY` while
  the database restarts, arrive as `XX000`, PostgreSQL's code for a defect. While *connecting* they are
  retried like a refused connection; the engine used to log a crash and replay its traps one at a time. After
  it, `XX000` still means a defect.
- **A transaction pooler is refused at start.** It lends one server session to everyone, and the lock that
  keeps one appliance per schema belongs to the session: on Supabase's port 6543 **six clients of six held
  it**, so a leader and its standby would both have led. Two connections ask which session they
  speak to, and one answer for both is a refusal, before the lock is taken: refused after it, the client
  left the lock with the pooler, and the corrected URL found the schema in use.
- **Rejected**: `ALTER ROLE … SET`, which needs the owner and is one more thing to check; refusing poolers,
  since a direct connection to Supabase is IPv6 alone.
