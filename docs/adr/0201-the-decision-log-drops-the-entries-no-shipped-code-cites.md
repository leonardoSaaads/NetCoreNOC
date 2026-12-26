# 201. The decision log drops the entries no shipped code cites, and renumbers nothing

Release: v0.15.0

- **Measured**: 196 entries; 113 cited from `src/`, 73 from `tests/`, **129 from either**, 67 from
  neither. (The build brief predicted 118/76/138/58; the difference is reported in the release notes
  and this measurement is the one acted on.)
- **Decision**: delete the 67 no code cites; condense the 129 that survive to about six lines each —
  decision, reason, release. **Renumber nothing.** Gaps in the sequence are free.
- **Reason for not renumbering**: 129 citations in shipped `src/` and `tests/` name these numbers,
  several of them in the form *"argued in #N rather than asserted"* where the argument is what the
  docstring depends on. Renumbering means editing 129 references to fix a problem that does not
  exist.
