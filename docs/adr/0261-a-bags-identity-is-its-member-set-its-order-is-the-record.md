# 261. A bag's identity is its member SET; its order is the record

Release: v0.16.1

- **Decision**: `feedback` is keyed `(situation_id, verdict, bag_key)`, where `bag_key` is a
  SHA-256 over the situation's member ids **sorted and deduplicated** at the instant of the label.
  `member_digest` — the digest over the *ordered* bag — is unchanged and keeps its own meaning.
  Registered in `PREREGISTRATION-0.16.1.md` §2 before any code was written; migration `0015`
  implements it. Widens #68's key rather than replacing it.
- **Reason**: F89 lost the second correction of one situation, and the second correction asserts
  about a bag the first one changed. Order is what the operator *saw* and belongs to the record;
  the same alarms in a different order are the same *grouping*, so a key over the ordered digest
  would let a correlator that merely re-ordered a bag manufacture a second assertion out of one
  human decision — F36's defect in this release's clothes.
- **Trade-off accepted**: the cap on one situation's influence on learned state moves from **two
  applications** to **one per verdict per distinct membership**. Still bounded and still monotone
  in operator acts — each increment needs a membership change *and* a further POST — but no longer
  a constant. A release that finds it too loose bounds memberships; it does not drop the identity.
- **Measured**: two moves out of one situation recorded `feedback +1` then `feedback +0` before;
  `+1` then `+1` after. The control — a third post with the bag unchanged — still records `+0`.
