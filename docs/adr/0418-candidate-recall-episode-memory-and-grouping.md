# 418. Candidate recall, episode memory and grouping

Release: v0.26.0

- **Two-stage recall** (`correlate/retrieval.py`): besides the 120-second window, bounded rings
  over the last hour recall live alarms on the same element, under the same OID parent, and on
  learned neighbours. Recall reads no situation, so training pairs are independent of any
  decider. Every ring is a fixed-size deque; the union is capped.
- **Episode memory** (`correlate/episodes.py`): co-occurrence counted in separate *occasions*
  (alarms within 300 s, occasions separated by 1 800 s), for element pairs, class pairs and
  fault-item pairs; the current occasion is excluded from its own prior. "Join an existing
  situation or start a new one" is then a question about recurrence, not only about time.
- **Grouping** (`correlate/grouping.py`): greedy online correlation clustering (Bansal, Blum &
  Chawla 2004; Keuper et al. 2015) by mean log-odds evidence — join the best situation whose mean
  clears `join_bias`; merge two situations only when accumulated cross evidence averages above
  `merge_bias` over at least `merge_min_pairs` pairs. It replaces connected components, whose
  single-linkage chaining (Jain, Murty & Flynn 1999) merged every concurrent same-vendor incident.
  The biases are part of the model document, tuned on validation streams.
- **Features** (`correlate/features.py`): fifteen relations offered, each ablated (#409); none is
  an identifier and none derives from `incumbent_linked` (a guard enforces both). They reach a
  scorer as `LinkFeatures.vector`, an appended optional field; `CONTRACT_VERSION` stays `1.0`, as
  it did when v0.18.0 appended `same_oid_root`, because the version is inside every stored
  configuration's params hash and a bump would orphan the provenance of every one (F23).
