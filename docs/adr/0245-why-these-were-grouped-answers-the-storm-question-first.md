# 245. "Why these were grouped" answers the storm question first

Release: v0.15.3

- **Decision**: a summary computed from **every** link — the weakest link and its margin over the
  threshold, the strongest, the count, and which of the three named terms is carrying the grouping
  — with the per-link decomposition behind one interaction and **complete** when opened. The
  section moves to `views/parts/why.js`; `situations.js` was 356 body lines against a 400 guard.
- **Reason**: it rendered `links.slice(0, 30)`. In a four-alarm situation that is the right screen;
  in a 400-trap storm it is thirty rows chosen by insertion order, and an operator asking *"can I
  trust this grouping?"* had to answer it from a sample nobody selected. The margin is the number
  that answers it and it was not on the screen: a grouping whose weakest pair cleared by 0.01 is
  one scorer nudge from falling apart, and one that cleared by 0.3 is not. **No verdict is
  computed** — every figure is min, max or a mean over numbers the server already sent, because a
  console that scored its own groupings would be a second scorer.
- **Measured**: the completeness assertion is red under injection at **30 of 32 links** and green
  after — but only after the fixture was grown. Driven against the corpus's own **16** links it
  passed *with the thirty-row cap deliberately reinstated*, because 16 < 30 made the slice a no-op:
  a guard that could not fail for the defect it names, found by injecting the defect rather than by
  reading the test.
