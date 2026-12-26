# 137. `redacted_member_count` becomes `hidden_member_ids` — one read, one answer

Release: v0.9.2

- **Decision**: return the set once and derive both facts from it. (v0.9.2)
- **Reason**: two reads are two answers that can drift. A label whose two scope facts disagreed
  would be worse than one recording neither, because a reader would have no way to tell which half
  was wrong.
