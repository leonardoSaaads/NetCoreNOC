# 171. The UI release vendors one ESM micro-framework, and the recommendation is Preact + htm

Release: v0.12.0

- **Decision**: recommend it; **this release vendors nothing and writes no framework code.**
  (v0.12.0)
- **Reason**: a build step would require reopening the constitution, which a UI release does not get
  to do, and continuing by hand produces another 50 KB without structure. Vendoring asks for
  **nothing new** — the existing vendored asset is five times the console's size and already ships
  under a pinned digest. **htm needs no compile step**, so the source a maintainer edits is the
  source the browser runs, which is the actual content of principle 6.
