# 88. Mixins over a thin annotated base, with sibling inheritance where a mixin calls a sibling

Release: v0.7.3

- **Decision**: mixins on an annotation-only base; a mixin calling a sibling **inherits the
  sibling**. Measured: type checker clean, and all nine moved bodies hash **identically**. (v0.7.3)
- **Reason**: free functions plus delegating one-liners would rewrite all 109 bodies and make the
  method-hash parity proof impossible to state. The amendment is forced by measurement — an
  annotation-only base produced exactly four errors and only six methods cross a mixin boundary, so
  it costs **two** edges. Declaring those signatures on the base needs stub bodies, and a stub that
  silently resolves instead of the real method is a defect whose failure mode is a no-op write.
