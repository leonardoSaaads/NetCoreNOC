# 578. What a batch can write once, it writes once: a distant database is paid by the trip

Release: v0.32.0

- **Context**: against a real Supabase project, 4.7 ms away, the traps of a drill took minutes to be stored.
  A new alarm cost 11.75 trips to the database, one after the other. Beside the appliance a trip is 0.1 ms
  and nobody notices; across a network it is all the time there is.
- **Decision**: a situation's time, its probable cause and its links are kept while the batch runs and
  written before it commits, all situations in two statements, where their names already were (#448). Before
  a merge they are written first: it moves the links and closes what it absorbs.
- **Measured**, every trap a new alarm, none lost, traps a second before and after:

  | Round trip | Before | After |
  |---|---|---|
  | 0.14 ms | 116.5 | 148.0 |
  | 3.1 ms | 22.3 | 28.7 |
  | 7.2 ms | 8.9 | 11.3 |

  8.78 trips a new alarm now. The real project, 8.4 ms away in the second run, stored about 9 a second.
- **What remains**: five trips are one trap's own reasoning (is the alarm known, was its clear early, where
  does it belong), and each answer decides the next question. Three are the dataset's observation in its
  savepoint, which keeps a failure there from costing a trap.
- **So the distance is documented, not hidden**: the appliance goes in the database's region, and a site
  whose storms are larger keeps its database beside it ([`configure.md`](../configure.md)).
- **Rejected**: several writers at once, since the order of the traps is what correlation reads.
