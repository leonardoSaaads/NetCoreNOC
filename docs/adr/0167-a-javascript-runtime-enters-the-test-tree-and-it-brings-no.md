# 167. A JavaScript runtime enters the test tree, and it brings no npm — superseding #99

Release: v0.12.0

- **Decision**: a hand-written DOM under `node:vm`. #99 is superseded **only** on whether a
  JavaScript runtime may exist in the *test* tree. (v0.12.0)
- **Reason**: source inspection is what #99 itself scheduled for replacement, and the cost was
  measured — an `app.js` no JavaScript engine can parse left all 1302 tests green. **Every
  off-the-shelf harness requires `npm install`**, and that is the whole argument: a harness needing
  a package manager puts a `package.json` and a `node_modules/` in a tree whose constitution forbids
  them, and makes the harness depend on a network fetch. A harness that cannot install is a harness
  that **skips**.
