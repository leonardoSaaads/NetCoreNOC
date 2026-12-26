# 85. Sixteen modules, not fourteen: the 400-line guard outranks the planned module list

Release: v0.7.2

- **Decision**: two extra modules, leaving the perimeter at 361 lines. (v0.7.2)
- **Reason**: raising the threshold would gut the flagship artefact of the release in the release
  that installs it; a guard whose threshold moves to accommodate its author is not a guard. Headroom
  matters too — a file six lines under its limit is one where the next legitimate comment fails CI.
