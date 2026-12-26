# 215. The citation reader is widened to f-strings, and #176 is restored (F64)

Release: v0.15.1

- **Decision**: `_python_citations` filters on `FSTRING_START` / `FSTRING_MIDDLE` / `FSTRING_END` as
  well as `COMMENT` and `STRING`, and decision #176 — deleted by v0.15.0 — is restored, condensed.
  (v0.15.1)
- **Reason**: PEP 701 moved f-strings out of `tokenize.STRING` in Python 3.12, so a guard written
  before that has been silently partial ever since. #201's rule is that an entry may be removed only
  when nothing cites it; something did cite #176, in an f-string, and the instrument could not see
  it. The deletion was therefore outside the rule that authorised it, and restoring the entry is the
  repair — repointing the citation would delete the argument instead.
- **Measured**: with the filter widened, the tree yields exactly **one** citation that was invisible
  before, `#176` in `tests/test_security_ui.py`, and the resolve-guard goes red on it. Controls: the
  same citation in a plain string and in a comment was seen both before and after.
