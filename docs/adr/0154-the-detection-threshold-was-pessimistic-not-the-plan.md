# 154. The detection threshold was pessimistic, not the plan optimistic — superseding #142

Release: v0.10.1

- **Supersedes #142**, which stays exactly as written: a correction to an append-only ledger is an
  addition, and a project whose entries can be edited has entries nobody can cite. (v0.10.1)
- **What the measurement shows**: the closed form gave **both** arms the base rate's variance, where
  the second arm has far smaller variance exactly in the small-`n` regime — so it was
  **pessimistic**, the opposite of #142's conclusion. At `n = 37` the correct value is 0.238, not
  0.298. #142's Monte-Carlo agreed with the error because it shared the assumption: **two methods
  that share an assumption are not two methods.**
- **Decision**: repair the implementation, leave the plan, and **replace an argument with a test** —
  a search that simulates two binomials and shares no arithmetic with the closed form. **The next
  disagreement is detected, not argued.** A *lower* threshold makes the comparison easier, so no
  verdict changes.
