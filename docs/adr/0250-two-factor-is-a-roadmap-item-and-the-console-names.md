# 250. Two-factor is a roadmap item, and the console names the roadmap rather than a version

Release: v0.15.3

- **Decision**: `docs/ROADMAP.md` gains 2FA as an unsequenced item; the sign-in card and the account
  screen say it is not available and that it will be **required for admins**, without naming a
  release. This **amends #238**, which named v0.17.0.
- **Reason**: #238 argued that naming a release makes a declaration a commitment rather than an
  apology, and that is right — but the release it named was `archetypes` in the table and became
  `external-cartridge` under #249, so the console would have promised a second factor in a release
  about ONNX. A version number nothing schedules is not a commitment; it is the empty placeholder
  (#219) wearing a date. The roadmap is where this project keeps unsequenced commitments, and the
  entry there carries the constraint the release will have to satisfy.
- **Measured**: the roadmap entry names F79's shape as the design constraint — a second factor an
  admin can lose is a second way to lock the appliance out of itself, so enrolment and recovery are
  one question. The console's two declarations are unchanged in every other respect.
