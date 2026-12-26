# 359. `Split (wrong grouping)` is renamed and not removed

Release: v0.20.0

- **The ask**: *"'Split (wrong grouping)' will likely never be used and should be removed."*
- **They are right about the word and it cannot be right about the gesture.** `split` is the name
  of the *route*; the question the operator is answering is whether the appliance got the grouping
  right. But `confirm` asserts every pair positive and `split` asserts the negatives, so a console
  that offered only the first would feed the correlator a corpus with no negative evidence in it —
  a worse defect than a badly-named button, and an invisible one.
- **What ships**: the button reads `Grouping is wrong`, beside `Confirm grouping`, which is the
  same question's two answers. The route, the payload and `PREREGISTRATION-0.16.0.md` §2's row are
  untouched.
- **The harness locates both verdicts by class** (`.verdict-confirm`, `.verdict-split`), because
  four scenarios found this button by the word `Split` and a rewording broke all four — a harness
  pinning wording it was never asserting.
