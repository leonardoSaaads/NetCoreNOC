# 124. A partial split asserts `marked × rest` and **nothing else**

Release: v0.9.1

- **Decision**: `marked × rest` negatives, with the remainder recordable as a separate nullable
  assertion in which `NULL` means *not asserted*. (v0.9.1)
- **Reason**: inferring more is **fabrication**. An operator pulling two alarms out of a bag has not
  said the other seven belong together, nor that the two belong to each other, and either inference
  would be invisible in the data. A fourth verdict value is refused because **a partial split *is* a
  split**.
- **The arithmetic that makes "and nothing else" checkable**: for n = 9, m = 2 — 14 asserted, 22
  unasserted, 36 total, exactly `n(n−1)/2`. A test asserts it.
