# 425. The judge decides from day 0; the labelling floors and the formula are retired

Release: v0.27.0

- **Supersedes** #409's "an artifact that misses the bar is not written", #411's floors, #422, and
  the parts of #405 and #415 that made the formula an admin's choice.
- **Context**: v0.26.0 shipped no model, so the formula decided, and the Labelling screen told
  operators what a model needed *before it could decide* — 50 groupings marked wrong, 20 partly
  right, 30 incidents, 3 people. The maintainer: pre-trained models should compete from the first
  trap, the judge should pick the best, and the formula should be a thing of the past.
- **Decision — registered before any member of this release was trained**:
  1. **Day 0**: rank by the **mean pairwise F1 over five suites** — the four generated test splits
     (i.i.d., concurrency, held-out optical families, held-out protocol families) and the
     hand-labelled `eval/corpus` — each weighing the same; ties within 0.005 broken by fewer repair
     gestures; a member missing a suite ranks after every complete one. The first eligible member
     decides.
  2. **The fast loop's budget**: a member whose median scoring time on this appliance's benchmark
     pairs exceeds **150 µs per pair** is ineligible to be champion, and the table says so.
  3. **With site labels**: every label is out-of-sample for a pre-trained member. Per incident, the
     mean log-loss difference challenger − champion; a **95 % t-interval** on its mean. A challenger
     replaces the champion only when the **whole interval is below zero** (the best such one).
  4. **No count floor**. The t-interval is the evidence standard and it is stricter than any floor
     at small samples (12.7 standard errors wide at two incidents). Labels never gate a model; they
     only re-order the league.
  5. **A site-adapted model** (the in-product search's output, #413) joins the league and is compared
     **only on labels newer than its fit**.
  6. **An admin may pin** any member, with a reason; it is audited, and unpinning hands the choice
     back to the judge.
  7. **The formula is the fail-safe** — it runs only when no member can load, and the bell says so.
     The API refuses `additive` and `site` as modes with that reason; migration `0027` appends a
     `shipped` (league) row to any appliance whose newest setting named another mode.
- **A defect found on the way**: v0.26.0's site judge concatenated `labelled_pairs` and
  `gesture_positive_pairs` and read `verdict` and `feedback_id` off every row; gesture rows carry
  neither, so the first labelled `move` with a captured vector would have raised. `site_labels`
  now normalises the three label sources (verdicts, gestures, proposal rejections) into one shape.
