# 430. A model's link is explained on the wire: names once, contributions per link

Release: v0.27.0

- **Context**: `0026` added `link.terms`, a trained model's whole explanation (basis, base value,
  threshold, `[name, value, contribution]` per term), and the engine writes it on every link a
  model decides. **No route read it.** `/api/situations/{sid}` served the three formula columns
  (`term_t`, `term_a`, `term_e`), which for a model hold only the one term whose name matches
  (`entity_affinity`) — so on the first build that packaged a model, every link the champion decided
  reached the console with terms that did not sum to its score. `tests/test_operation.py` found it,
  end to end over a real socket; nothing in-process could, because every in-process test ran on the
  formula. Principle 2 was broken on exactly the links the league now decides.
- **Decision** (`store/link_terms.py`): the detail route serves, per situation, `link_terms` — a
  table of term-name lists, each distinct list once — and, per model link, `basis`, `base`,
  `threshold`, `names` (an index into the table) and `phi` (the contributions, six decimals). The
  contract per link is principle 2 per basis: **`base + Σ phi = score`** for a model, the three
  columns for the formula. F145's measurement is why the names are not repeated per link.
- **The threshold the console measures against** is the decider's: the model's when a model decided
  every link (scores are log-odds; `score_scale: "logit"`), the formula's when none did, and *not
  reported* when they are mixed — a margin against the wrong line would be a confident wrong number.
  The console reads a model's margin in probability, so "thin / fair / wide" keep their meaning.
- **The console** names each feature (`why.js::FEATURE_LABEL`), shows the four largest
  contributions per link by magnitude with their sign (a negative term is hatched, not only
  coloured), and keeps every term in the tooltip and in the per-term means.
- **Guards**: `tests/test_link_terms.py` (unit, HTTP and DOM; the HTTP and DOM tests are red with
  the column unread or the console ignoring it), and `test_operation` now checks the contract per
  basis.
