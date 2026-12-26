# 128. The label row's children move to `store/feedback.py`

Release: v0.9.1

- **Decision**: move the four label-child methods to the module that already holds the label row.
  (v0.9.1)
- **Reason**: **the seam is one this codebase has already cut, one layer up** — capture runs per
  activation under the batch lock, the label runs per operator verdict on the HTTP write path. The
  store layer had the same two paths in one file.
