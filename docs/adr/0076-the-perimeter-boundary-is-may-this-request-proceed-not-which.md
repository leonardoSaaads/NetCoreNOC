# 76. The perimeter boundary is "may this request proceed?", not "which file is it in?"

Release: v0.7.2

- **Decision**: classify by what a helper decides, not by where it sits. A scope check 400 lines
  away is perimeter; a parameter formatter beside the perimeter is not. (v0.7.2)
- **Reason**: classifying by location would split the write-side scope check from the read-side one,
  which is precisely the mistake F34 was. It is the only criterion under which *"authorization,
  scope and the transaction boundary keep exactly one implementation"* is checkable.
