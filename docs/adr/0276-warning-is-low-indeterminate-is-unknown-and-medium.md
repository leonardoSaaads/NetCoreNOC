# 276. `warning` is LOW, `indeterminate` is UNKNOWN, and MEDIUM is not invented

Release: v0.16.2

- **Decision** (decision 4): five vocabulary ranks map to **five** rendered bands, not four.
  `critical`→CRITICAL, `major`→MAJOR, `minor`→MINOR, `warning` (rank 3)→LOW, and **rank 4**
  (`indeterminate`, `cleared`)→UNKNOWN. An alarm with no learned severity is UNKNOWN too, and the two
  are distinguished by their text, which is the element's own word or the absence of one.
- **Reason — the collapse that was wrong.** `format.js` folded ranks 3 and 4 into LOW, so an element
  that reported `indeterminate` — the vocabulary's own word for *"I do not know how serious this
  is"* — was rendered as *"low"*. That is a claim about seriousness the element never made, and it
  is the same defect the module's own docstring already names for the blank cell: *"a blank would
  read as 'no severity' rather than 'not learned yet'."* Applied consistently, it condemns the
  collapse.
- **MEDIUM is not introduced.** The maintainer's scale names one and `SEVERITY_VOCAB` has no token
  that maps to it. The two ways to produce one are to rename `minor` — inventing a word no NE emits
  and no MIB carries — or to add a band nothing can reach. A badge that can display a level the
  appliance cannot produce is worse than one that displays four.
- **What an operator sees**, stated because the question was asked that way: `warning` renders as a
  **LOW** band carrying the word *warning*; `indeterminate` renders as an **UNKNOWN** band carrying
  the word *indeterminate*, visibly the same band as a never-learned severity and visibly a different
  cell from it.
- **Measured**: on the whole labelled corpus, 0 of 2 252 alarms resolve a severity at all
  (`tools/evidence/severity_census.py`), so every band above is reachable today only through the
  console's own fixtures. That is the measurement, not an excuse: it is why v0.16.3 exists.
- **Honest limit, recorded rather than fixed**: for a `kind='int'` severity candidate the rank is the
  raw integer, so ranks above 4 exist and fall into LOW with no upper bound. Nothing in the corpus
  produces one; F99.
