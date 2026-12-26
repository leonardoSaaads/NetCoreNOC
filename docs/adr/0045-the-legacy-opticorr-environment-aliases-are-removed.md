# 45. The legacy `OPTICORR_*` environment aliases are removed

Release: v0.6.0

- **Decision**: any legacy variable present raises at startup, naming its replacement. (v0.6.0)
- **Reason**: a removed knob that silently no-ops is the worst outcome — an operator still setting
  the legacy allowlist would believe traps are filtered while every source is accepted. That is a
  *security* regression dressed as a compatibility one, and extending the window twice would make
  the deprecation meaningless.
